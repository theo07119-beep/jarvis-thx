"""Provedores de IA de TEXTO do Vértice (a voz continua sendo o Gemini Live).

As ferramentas de texto (resumir, traduzir, roteiros, ideias...) podem usar
varias IAs com a chave do proprio usuario: Gemini, Groq e OpenRouter (gratis),
Ollama (local, sem chave) ou OpenAI e Anthropic (pagos). ``Settings.modelo_texto``
vazio usa o modelo padrao do provedor principal.

Ordem e reserva (fallback), em ``Settings.provedores_texto``:

- Com ordem configurada (ex.: ``("groq", "gemini", "ollama")``, salva na aba
  API de configuracao ou em ``JARVIS_PROVEDORES_TEXTO=groq,gemini,ollama``), ``gerar_texto``
  tenta NA ORDEM da lista: se uma falhar ou bater no limite (HTTP 429), cai
  para a proxima. Provedor pago so entra se a pessoa puser ele na lista --
  e a lista dela, com a chave dela; nada de chave no codigo.
- Sem ordem configurada, vale o comportamento antigo: o provedor escolhido
  em ``Settings.provedor_texto`` e, se ele falhar e nao for o Gemini, o Gemini
  UMA vez (gratis, a chave ja existe para a voz). Nunca cai silenciosamente
  para outro provedor pago.
- Provedor sem chave e pulado sem tocar a rede. O tempo total e limitado
  (``ORCAMENTO_TOTAL_S``, repartido entre as tentativas) para a cadeia nunca
  travar o Vértice num PC fraco. Se tudo falhar, devolve ``None``.
- ``gerar_texto_detalhado`` devolve tambem QUEM respondeu e um aviso honesto
  ("o Groq falhou (limite de uso); respondi com o Gemini") para quem chama
  poder contar para a pessoa. ``gerar_texto`` e o atalho que devolve so o texto.

Seguranca: chave e prompt NUNCA vao para o log nem para o aviso (so o nome do
provedor e a categoria do erro: limite, chave recusada, sem conexao...).
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import httpx
from google import genai
from google.genai import types

from jarvis import armazenamento

if TYPE_CHECKING:
    from jarvis.config import Settings

logger = logging.getLogger(__name__)

TIMEOUT_S = 20.0  # teto de UMA tentativa
GEMINI_TIMEOUT_MS = 12_000
# Teto do tempo TOTAL da cadeia de reserva, repartido entre as tentativas que
# faltam: com 3 IAs na lista, uma travada nao come o tempo das outras nem
# estoura o limite da ferramenta (20 s). Falha rapida (limite/chave) devolve
# o tempo para as proximas.
ORCAMENTO_TOTAL_S = 18.0

# Catalogo ordenado (a ordem e a que a janela mostra): id -> dados do provedor.
# modelo_padrao "" (Gemini) significa "usa Settings.text_model".
PROVEDORES: dict[str, dict[str, Any]] = {
    "gemini": {
        "nome": "Google Gemini",
        "tipo": "gratis",
        "modelo_padrao": "",
        "descricao": "O padrão do Vértice. Grátis e já usa a sua chave do Google.",
        "onde_pegar": "Google AI Studio (aistudio.google.com/apikey)",
        "precisa_chave": True,
    },
    "groq": {
        "nome": "Groq",
        "tipo": "gratis",
        "modelo_padrao": "openai/gpt-oss-120b",
        "descricao": "Grátis e muito rápido, com modelos abertos fortes.",
        "onde_pegar": "Console da Groq (console.groq.com/keys)",
        "precisa_chave": True,
    },
    "openrouter": {
        "nome": "OpenRouter",
        "tipo": "gratis",
        "modelo_padrao": "openrouter/free",
        "descricao": "Grátis: usa um modelo gratuito disponível no momento.",
        "onde_pegar": "OpenRouter (openrouter.ai/keys)",
        "precisa_chave": True,
    },
    "ollama": {
        "nome": "Ollama (no seu PC)",
        "tipo": "local",
        "modelo_padrao": "llama3.1:8b",
        "descricao": "Roda no seu computador, sem chave e sem internet. Precisa do Ollama aberto.",
        "onde_pegar": "Instale o Ollama (ollama.com) e baixe um modelo (ollama pull llama3.1:8b)",
        "precisa_chave": False,
    },
    "openai": {
        "nome": "OpenAI (ChatGPT)",
        "tipo": "pago",
        "modelo_padrao": "gpt-5-mini",
        "descricao": "Pago por uso, com a sua chave da OpenAI.",
        "onde_pegar": "Plataforma da OpenAI (platform.openai.com/api-keys)",
        "precisa_chave": True,
    },
    "anthropic": {
        "nome": "Anthropic (Claude)",
        "tipo": "pago",
        "modelo_padrao": "claude-sonnet-4-5",
        "descricao": "Pago por uso, com a sua chave da Anthropic.",
        "onde_pegar": "Console da Anthropic (console.anthropic.com)",
        "precisa_chave": True,
    },
}

# Bases compativeis com a API da OpenAI (POST {base}/chat/completions).
_BASES_OPENAI: dict[str, str] = {
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "openai": "https://api.openai.com/v1",
    "ollama": "http://localhost:11434/v1",
}
_ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"

# Apelidos que a pessoa pode escrever na ordem (JARVIS_PROVEDORES_TEXTO).
_APELIDOS: dict[str, str] = {
    "google": "gemini",
    "chatgpt": "openai",
    "claude": "anthropic",
    "local": "ollama",
}

# Categoria da falha -> frase curta e honesta para o aviso (sem detalhe tecnico).
_MOTIVOS: dict[str, str] = {
    "sem_chave": "sem chave configurada",
    "limite": "limite de uso atingido",
    "chave_recusada": "chave recusada",
    "tempo": "não respondeu a tempo",
    "conexao": "sem conexão",
    "resposta": "resposta vazia ou inesperada",
    "erro": "erro ao responder",
}


@dataclass(frozen=True)
class ResultadoTexto:
    """Resultado de ``gerar_texto_detalhado``: texto, quem respondeu e o aviso.

    ``falhas`` lista ``(provedor, motivo)`` de quem foi tentado/pulado antes,
    na ordem. ``aviso`` e "" quando a primeira IA respondeu; quando houve
    reserva (ou tudo falhou), e a frase pronta para contar para a pessoa.
    """

    texto: str | None
    provedor: str = ""
    falhas: tuple[tuple[str, str], ...] = ()
    aviso: str = ""


def nome_de(provedor: str) -> str:
    """Nome bonito do provedor ("Google Gemini"); desconhecido volta como veio."""
    dados = PROVEDORES.get(provedor)
    return str(dados["nome"]) if dados else provedor


def normalizar_ordem(valor: object) -> tuple[str, ...]:
    """Ordem de reserva valida a partir de lista ou texto ("groq, gemini").

    So ids do catalogo (apelidos valem: claude, chatgpt, google, local), sem
    repetir, na ordem escrita. Qualquer outra coisa vira ``()`` (sem ordem
    configurada). Nunca levanta.
    """
    if isinstance(valor, str):
        partes: list[object] = re.split(r"[,;\s]+", valor)
    elif isinstance(valor, (list, tuple)):
        partes = list(valor)
    else:
        return ()
    ordem: list[str] = []
    for parte in partes:
        if not isinstance(parte, str):
            continue
        provedor = _APELIDOS.get(parte.strip().lower(), parte.strip().lower())
        if provedor in PROVEDORES and provedor not in ordem:
            ordem.append(provedor)
    return tuple(ordem)


def ordem_configurada(settings: Settings) -> tuple[str, ...]:
    """A ordem que ``gerar_texto`` vai tentar, do primeiro ao ultimo.

    Com ``settings.provedores_texto`` configurado, e exatamente aquela lista
    (a pessoa escolheu, inclusive pagos). Sem lista, o comportamento antigo:
    provedor escolhido e, se nao for o Gemini, o Gemini de reserva.
    """
    explicita = normalizar_ordem(getattr(settings, "provedores_texto", ()))
    if explicita:
        return explicita
    escolhido = getattr(settings, "provedor_texto", "gemini")
    primario = escolhido if escolhido in PROVEDORES else "gemini"
    return (primario,) if primario == "gemini" else (primario, "gemini")


def _chave(settings: Settings, provedor: str) -> str:
    """A chave guardada para o provedor ("" se nao tem / nao precisa)."""
    return {
        "gemini": settings.api_key,
        "groq": settings.groq_api_key,
        "openrouter": settings.openrouter_api_key,
        "openai": settings.openai_api_key,
        "anthropic": settings.anthropic_api_key,
    }.get(provedor, "")


def chave_configurada(settings: Settings, provedor: str) -> bool:
    """True quando da para usar o provedor (Ollama nao precisa de chave)."""
    dados = PROVEDORES.get(provedor)
    if dados is None:
        return False
    if not dados["precisa_chave"]:
        return True
    return bool(_chave(settings, provedor).strip())


def _modelo(settings: Settings, provedor: str) -> str:
    """Modelo a usar: o escolhido (so vale p/ o provedor principal) ou o padrao."""
    escolhido = settings.modelo_texto.strip() if provedor == settings.provedor_texto else ""
    if escolhido:
        return escolhido
    padrao = str(PROVEDORES[provedor]["modelo_padrao"])
    return padrao or settings.text_model


def _motivo_http(status: int) -> str:
    if status == 429:
        return "limite"
    if status in (401, 403):
        return "chave_recusada"
    return "erro"


def _tentar_gemini(
    settings: Settings, prompt: str, modelo: str = "", timeout_s: float | None = None
) -> tuple[str | None, str]:
    """Uma pergunta ao Gemini; devolve (texto, motivo) -- motivo "" se deu certo."""
    if not settings.api_key.strip():
        return None, "sem_chave"
    # O cliente do Google pede timeout de pelo menos 10 s; abaixo disso ele
    # recusa na hora. O teto continua o de sempre (12 s).
    timeout_ms = GEMINI_TIMEOUT_MS
    if timeout_s is not None:
        timeout_ms = max(10_000, min(GEMINI_TIMEOUT_MS, int(timeout_s * 1000)))
    try:
        cliente = genai.Client(
            api_key=settings.api_key,
            http_options=types.HttpOptions(
                timeout=timeout_ms,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        resposta = cliente.models.generate_content(
            model=modelo or settings.text_model, contents=prompt
        )
        texto = (resposta.text or "").strip()
        return (texto, "") if texto else (None, "resposta")
    except Exception as erro:  # noqa: BLE001 - provedor nunca levanta; quem chama decide
        status = getattr(erro, "code", None) or getattr(erro, "status_code", None)
        motivo = _motivo_http(status) if isinstance(status, int) else "erro"
        logger.warning("provedor gemini falhou (%s)", type(erro).__name__)
        return None, motivo


def _post_json(
    provedor: str,
    url: str,
    headers: dict[str, str],
    corpo: dict[str, Any],
    transporte: httpx.BaseTransport | None,
    timeout_s: float,
) -> tuple[dict[str, Any] | None, str]:
    """POST JSON; devolve (dados, motivo) -- qualquer erro vira (None, motivo)."""
    try:
        with httpx.Client(transport=transporte, timeout=timeout_s) as cliente:
            resposta = cliente.post(url, headers=headers, json=corpo)
        if resposta.status_code != 200:
            logger.warning("provedor %s respondeu HTTP %s", provedor, resposta.status_code)
            return None, _motivo_http(resposta.status_code)
        dados = resposta.json()
        if not isinstance(dados, dict):
            return None, "resposta"
        return dados, ""
    except httpx.TimeoutException:
        logger.warning("provedor %s nao respondeu a tempo", provedor)
        return None, "tempo"
    except httpx.TransportError as erro:
        logger.warning("provedor %s sem conexao (%s)", provedor, type(erro).__name__)
        return None, "conexao"
    except Exception as erro:  # noqa: BLE001 - sem logar chave/prompt/corpo
        logger.warning("provedor %s falhou (%s)", provedor, type(erro).__name__)
        return None, "erro"


def _tentar_compativel_openai(
    settings: Settings,
    provedor: str,
    prompt: str,
    transporte: httpx.BaseTransport | None,
    timeout_s: float,
) -> tuple[str | None, str]:
    """Groq/OpenRouter/OpenAI/Ollama: POST {base}/chat/completions."""
    chave = _chave(settings, provedor).strip()
    if PROVEDORES[provedor]["precisa_chave"] and not chave:
        return None, "sem_chave"
    headers = {"Authorization": f"Bearer {chave or 'ollama'}"}  # Ollama ignora a chave
    dados, motivo = _post_json(
        provedor,
        f"{_BASES_OPENAI[provedor]}/chat/completions",
        headers,
        {
            "model": _modelo(settings, provedor),
            "messages": [{"role": "user", "content": prompt}],
        },
        transporte,
        timeout_s,
    )
    if dados is None:
        return None, motivo
    try:
        texto = dados["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        logger.warning("provedor %s devolveu resposta inesperada", provedor)
        return None, "resposta"
    if not isinstance(texto, str) or not texto.strip():
        return None, "resposta"
    return texto.strip(), ""


def _tentar_anthropic(
    settings: Settings,
    prompt: str,
    transporte: httpx.BaseTransport | None,
    timeout_s: float,
) -> tuple[str | None, str]:
    """Claude: POST /v1/messages; a resposta vem em content[].text."""
    chave = settings.anthropic_api_key.strip()
    if not chave:
        return None, "sem_chave"
    dados, motivo = _post_json(
        "anthropic",
        _ANTHROPIC_URL,
        {"x-api-key": chave, "anthropic-version": "2023-06-01"},
        {
            "model": _modelo(settings, "anthropic"),
            "max_tokens": 1024,
            "messages": [{"role": "user", "content": prompt}],
        },
        transporte,
        timeout_s,
    )
    if dados is None:
        return None, motivo
    blocos = dados.get("content")
    if not isinstance(blocos, list):
        logger.warning("provedor anthropic devolveu resposta inesperada")
        return None, "resposta"
    texto = "".join(
        str(bloco.get("text", ""))
        for bloco in blocos
        if isinstance(bloco, dict) and bloco.get("type") == "text"
    ).strip()
    return (texto, "") if texto else (None, "resposta")


def _tentar_um(
    settings: Settings,
    provedor: str,
    prompt: str,
    transporte: httpx.BaseTransport | None,
    timeout_s: float = TIMEOUT_S,
) -> tuple[str | None, str]:
    """Tenta UM provedor, sem reserva; devolve (texto, motivo). Nunca levanta."""
    try:
        if provedor == "gemini":
            return _tentar_gemini(settings, prompt, _modelo(settings, "gemini"), timeout_s)
        if provedor in _BASES_OPENAI:
            return _tentar_compativel_openai(settings, provedor, prompt, transporte, timeout_s)
        if provedor == "anthropic":
            return _tentar_anthropic(settings, prompt, transporte, timeout_s)
    except Exception:  # noqa: BLE001 - cinto e suspensorio: cadeia nunca quebra
        logger.warning("provedor %s falhou de um jeito inesperado", provedor, exc_info=True)
        return None, "erro"
    return None, "erro"


def _gerar_um(
    settings: Settings,
    provedor: str,
    prompt: str,
    transporte: httpx.BaseTransport | None,
) -> str | None:
    """Gera com UM provedor, sem reserva (usado no teste de conexao)."""
    return _tentar_um(settings, provedor, prompt, transporte)[0]


def _aviso_reserva(falhas: list[tuple[str, str]], quem_respondeu: str) -> str:
    """Frase honesta da troca de IA (so falhas de quem foi tentado de verdade)."""
    tentadas = [(p, m) for p, m in falhas if m != "sem_chave"]
    if not tentadas:
        return ""
    partes = "; ".join(
        f"o {nome_de(p)} falhou ({_MOTIVOS.get(m, _MOTIVOS['erro'])})" for p, m in tentadas
    )
    return f"Aviso, senhor: {partes}; respondi com o {nome_de(quem_respondeu)}."


def _aviso_tudo_falhou(falhas: list[tuple[str, str]]) -> str:
    partes = ", ".join(
        f"{nome_de(p)} ({_MOTIVOS.get(m, _MOTIVOS['erro'])})" for p, m in falhas
    )
    return (
        f"Nenhuma IA de texto respondeu, senhor: {partes}. "
        "Confira as chaves e a ordem das IAs configuradas."
    )


def gerar_texto_detalhado(
    settings: Settings,
    prompt: str,
    *,
    transporte: httpx.BaseTransport | None = None,
    relogio: Callable[[], float] = time.monotonic,
) -> ResultadoTexto:
    """Gera texto tentando as IAs na ordem configurada, com aviso honesto.

    Ver a docstring do modulo para a regra da ordem. ``transporte`` e
    injetavel para testes (``httpx.MockTransport``); o Gemini usa o cliente
    do Google, nao o httpx. ``relogio`` controla o orcamento de tempo total.
    Nunca levanta: tudo falhando, ``texto`` e None e ``aviso`` explica.
    """
    ordem = ordem_configurada(settings)
    falhas: list[tuple[str, str]] = []
    tentaveis: list[str] = []
    for provedor in ordem:
        if chave_configurada(settings, provedor):
            tentaveis.append(provedor)
        else:
            falhas.append((provedor, "sem_chave"))  # pulado sem tocar a rede
    if not tentaveis:
        return ResultadoTexto(None, "", tuple(falhas), _aviso_tudo_falhou(falhas))

    prazo = relogio() + ORCAMENTO_TOTAL_S
    for indice, provedor in enumerate(tentaveis):
        restante = prazo - relogio()
        if restante <= 0.2:
            falhas.extend((p, "tempo") for p in tentaveis[indice:])
            break
        # Reparte o tempo que falta entre as tentativas que faltam.
        timeout_s = max(0.5, min(TIMEOUT_S, restante / (len(tentaveis) - indice)))
        texto, motivo = _tentar_um(settings, provedor, prompt, transporte, timeout_s)
        if texto is not None:
            aviso = _aviso_reserva(falhas, provedor)
            if aviso:
                logger.info(
                    "reserva de IA: %s falhou, %s respondeu",
                    ", ".join(p for p, m in falhas if m != "sem_chave"),
                    provedor,
                )
            return ResultadoTexto(texto, provedor, tuple(falhas), aviso)
        falhas.append((provedor, motivo or "erro"))
    return ResultadoTexto(None, "", tuple(falhas), _aviso_tudo_falhou(falhas))


def gerar_texto(
    settings: Settings, prompt: str, *, transporte: httpx.BaseTransport | None = None
) -> str | None:
    """Gera texto com as IAs na ordem configurada (ver ``gerar_texto_detalhado``).

    Devolve so o texto, ou None se nenhuma IA respondeu (quem chama decide a
    mensagem). Quem quer contar a troca de IA para a pessoa usa a versao
    detalhada, que traz o aviso pronto.
    """
    return gerar_texto_detalhado(settings, prompt, transporte=transporte).texto


def testar_provedor(
    settings: Settings, provedor: str, *, transporte: httpx.BaseTransport | None = None
) -> tuple[bool, str]:
    """Testa UM provedor com uma geracao curtinha (sem reserva)."""
    dados = PROVEDORES.get(provedor)
    if dados is None:
        return False, "Provedor desconhecido, senhor."
    nome = str(dados["nome"])
    if not chave_configurada(settings, provedor):
        return False, f"Falta a chave do {nome}, senhor. Cole a chave e tente de novo."
    if _gerar_um(settings, provedor, "Diga só: ok", transporte) is None:
        if provedor == "ollama":
            return False, (
                "Não consegui falar com o Ollama, senhor. Confira se ele está "
                "aberto e se o modelo já foi baixado."
            )
        return False, (
            f"Não consegui falar com o {nome}, senhor. Confira a chave, o modelo e a internet."
        )
    return True, f"{nome} funcionando, senhor!"


def catalogo_para_janela(settings: Settings) -> list[dict[str, Any]]:
    """Catalogo seguro para a janela: nunca inclui a chave, so o final dela.

    Cada item traz ``ordem_posicao`` (1 = primeira da reserva, None = fora da
    ordem atual) para a tela mostrar/montar a lista sem adivinhar nada.
    """
    ordem = ordem_configurada(settings)
    catalogo: list[dict[str, Any]] = []
    for provedor, dados in PROVEDORES.items():
        catalogo.append(
            {
                "id": provedor,
                "nome": dados["nome"],
                "tipo": dados["tipo"],
                "descricao": dados["descricao"],
                "onde_pegar": dados["onde_pegar"],
                # Gemini: mostra o modelo de texto atual em vez de "".
                "modelo_padrao": dados["modelo_padrao"] or settings.text_model,
                "precisa_chave": dados["precisa_chave"],
                "configurado": chave_configurada(settings, provedor),
                "chave_final": armazenamento.final_da_chave(_chave(settings, provedor)),
                "ordem_posicao": ordem.index(provedor) + 1 if provedor in ordem else None,
            }
        )
    return catalogo
