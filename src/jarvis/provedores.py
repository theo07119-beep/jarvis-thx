"""Provedores de IA de TEXTO do Jarvis (a voz continua sendo o Gemini Live).

As ferramentas de texto (resumir, traduzir, roteiros, ideias...) podem usar o
provedor escolhido em ``Settings.provedor_texto`` com a chave do proprio usuario:
Gemini, Groq e OpenRouter (gratis), Ollama (local, sem chave) ou OpenAI e
Anthropic (pagos). ``Settings.modelo_texto`` vazio usa o modelo padrao do
provedor.

Regra de reserva (fallback): ``gerar_texto`` tenta o provedor escolhido; se ele
falhar e nao for o Gemini, tenta o Gemini UMA vez (e gratis e a chave ja existe
para a voz). Nunca cai silenciosamente para outro provedor PAGO. Se tudo
falhar, devolve ``None`` e quem chama decide a mensagem para o usuario.

Seguranca: chave e prompt NUNCA vao para o log (so o nome do provedor e o
status/classe do erro).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import httpx
from google import genai
from google.genai import types

from jarvis import armazenamento

if TYPE_CHECKING:
    from jarvis.config import Settings

logger = logging.getLogger(__name__)

TIMEOUT_S = 20.0
GEMINI_TIMEOUT_MS = 12_000

# Catalogo ordenado (a ordem e a que a janela mostra): id -> dados do provedor.
# modelo_padrao "" (Gemini) significa "usa Settings.text_model".
PROVEDORES: dict[str, dict[str, Any]] = {
    "gemini": {
        "nome": "Google Gemini",
        "tipo": "gratis",
        "modelo_padrao": "",
        "descricao": "O padrão do Jarvis. Grátis e já usa a sua chave do Google.",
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
        "nome": "IA do Jarvis (no seu PC)",
        "tipo": "local",
        "modelo_padrao": "qwen2.5:3b",
        "descricao": "A IA própria do Jarvis: roda no seu computador, grátis, sem chave "
        "e sem internet. Configure na aba IA do Jarvis.",
        "onde_pegar": "Aba IA do Jarvis: instalar o Ollama e baixar o modelo recomendado",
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
    """Modelo a usar: o escolhido (so vale p/ o provedor atual) ou o padrao."""
    escolhido = settings.modelo_texto.strip() if provedor == settings.provedor_texto else ""
    if escolhido:
        return escolhido
    padrao = str(PROVEDORES[provedor]["modelo_padrao"])
    return padrao or settings.text_model


def _gerar_gemini(settings: Settings, prompt: str, modelo: str = "") -> str | None:
    """Uma pergunta ao Gemini (comportamento atual); erro/sem chave = None."""
    if not settings.api_key.strip():
        return None
    try:
        cliente = genai.Client(
            api_key=settings.api_key,
            http_options=types.HttpOptions(
                timeout=GEMINI_TIMEOUT_MS,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        resposta = cliente.models.generate_content(
            model=modelo or settings.text_model, contents=prompt
        )
        return (resposta.text or "").strip() or None
    except Exception as erro:  # noqa: BLE001 - provedor nunca levanta; quem chama decide
        logger.warning("provedor gemini falhou (%s)", type(erro).__name__)
        return None


def _post_json(
    provedor: str,
    url: str,
    headers: dict[str, str],
    corpo: dict[str, Any],
    transporte: httpx.BaseTransport | None,
) -> dict[str, Any] | None:
    """POST JSON; qualquer erro (rede, HTTP, JSON invalido) vira None."""
    try:
        with httpx.Client(transport=transporte, timeout=TIMEOUT_S) as cliente:
            resposta = cliente.post(url, headers=headers, json=corpo)
        if resposta.status_code != 200:
            logger.warning("provedor %s respondeu HTTP %s", provedor, resposta.status_code)
            return None
        dados = resposta.json()
        return dados if isinstance(dados, dict) else None
    except Exception as erro:  # noqa: BLE001 - sem logar chave/prompt/corpo
        logger.warning("provedor %s falhou (%s)", provedor, type(erro).__name__)
        return None


def _gerar_compativel_openai(
    settings: Settings, provedor: str, prompt: str, transporte: httpx.BaseTransport | None
) -> str | None:
    """Groq/OpenRouter/OpenAI/Ollama: POST {base}/chat/completions."""
    chave = _chave(settings, provedor).strip()
    if PROVEDORES[provedor]["precisa_chave"] and not chave:
        return None
    headers = {"Authorization": f"Bearer {chave or 'ollama'}"}  # Ollama ignora a chave
    dados = _post_json(
        provedor,
        f"{_BASES_OPENAI[provedor]}/chat/completions",
        headers,
        {
            "model": _modelo(settings, provedor),
            "messages": [{"role": "user", "content": prompt}],
        },
        transporte,
    )
    if dados is None:
        return None
    try:
        texto = dados["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        logger.warning("provedor %s devolveu resposta inesperada", provedor)
        return None
    return texto.strip() or None if isinstance(texto, str) else None


def _gerar_anthropic(
    settings: Settings, prompt: str, transporte: httpx.BaseTransport | None
) -> str | None:
    """Claude: POST /v1/messages; a resposta vem em content[].text."""
    chave = settings.anthropic_api_key.strip()
    if not chave:
        return None
    dados = _post_json(
        "anthropic",
        _ANTHROPIC_URL,
        {"x-api-key": chave, "anthropic-version": "2023-06-01"},
        {
            "model": _modelo(settings, "anthropic"),
            "max_tokens": 1024,
            "messages": [{"role": "user", "content": prompt}],
        },
        transporte,
    )
    if dados is None:
        return None
    blocos = dados.get("content")
    if not isinstance(blocos, list):
        logger.warning("provedor anthropic devolveu resposta inesperada")
        return None
    texto = "".join(
        str(bloco.get("text", ""))
        for bloco in blocos
        if isinstance(bloco, dict) and bloco.get("type") == "text"
    ).strip()
    return texto or None


def _gerar_um(
    settings: Settings,
    provedor: str,
    prompt: str,
    transporte: httpx.BaseTransport | None,
) -> str | None:
    """Gera com UM provedor, sem reserva (usado no teste e na tentativa principal)."""
    if provedor == "gemini":
        return _gerar_gemini(settings, prompt, _modelo(settings, "gemini"))
    if provedor in _BASES_OPENAI:
        return _gerar_compativel_openai(settings, provedor, prompt, transporte)
    if provedor == "anthropic":
        return _gerar_anthropic(settings, prompt, transporte)
    return None


def gerar_texto(
    settings: Settings, prompt: str, *, transporte: httpx.BaseTransport | None = None
) -> str | None:
    """Gera texto com o provedor escolhido em ``settings.provedor_texto``.

    Se o escolhido falhar e nao for o Gemini, tenta o Gemini uma vez (gratis);
    nunca cai para outro provedor pago. Tudo falhando (ou sem chave/modelo
    invalido), devolve None. ``transporte`` e injetavel para testes
    (``httpx.MockTransport``); o Gemini usa o cliente do Google, nao o httpx.
    """
    provedor = settings.provedor_texto if settings.provedor_texto in PROVEDORES else "gemini"
    texto = _gerar_um(settings, provedor, prompt, transporte)
    if texto is None and provedor != "ollama":
        # Reserva sem chave: a IA do Jarvis local, se ja estiver instalada.
        try:
            from jarvis import ia_local

            if ia_local.pronto(transporte=transporte):
                logger.info("provedor %s falhou; usando a IA local do Jarvis", provedor)
                texto = ia_local.gerar_texto_local(prompt, transporte=transporte)
        except Exception:  # noqa: BLE001 - reserva nunca quebra a principal
            logger.debug("IA local indisponivel como reserva", exc_info=True)
    if texto is None and provedor != "gemini":
        logger.info("provedor %s falhou; tentando o Gemini (gratis)", provedor)
        texto = _gerar_gemini(settings, prompt)  # modelo_texto e do outro provedor
    return texto


def testar_provedor(
    settings: Settings, provedor: str, *, transporte: httpx.BaseTransport | None = None
) -> tuple[bool, str]:
    """Testa UM provedor com uma geracao curtinha (sem reserva p/ o Gemini)."""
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
    """Catalogo seguro para a janela: nunca inclui a chave, so o final dela."""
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
            }
        )
    return catalogo
