"""A IA do Jarvis rodando 100% no PC da pessoa (0.20.0), sem chave de API.

O cerebro local usa um modelo aberto leve servido pelo Ollama no proprio
computador (``http://localhost:11434``). Nada sai do PC: conversa, memoria e
ferramentas funcionam sem chave nenhuma e ate sem internet (depois do
download do modelo). A voz ao vivo continua podendo usar o Gemini com a
chave gratis, mas nao e mais obrigatoria para o Jarvis funcionar.

Modelo recomendado: ``qwen2.5:3b`` (~1,9 GB) — leve, bom em portugues e sabe
chamar ferramentas. Reserva: ``llama3.2:3b``. PC fraco/sem Ollama recebe uma
mensagem amigavel com o caminho (instalar o Ollama ou usar a chave gratis).

Nada aqui levanta excecao para quem chama; ``transporte`` e injetavel para
testes (``httpx.MockTransport``), como em ``provedores``.
"""

from __future__ import annotations

import inspect
import json
import logging
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import httpx

logger = logging.getLogger(__name__)

BASE_OLLAMA = "http://localhost:11434"
MODELO_RECOMENDADO = "qwen2.5:3b"
MODELO_RESERVA = "llama3.2:3b"
MODELOS_CONHECIDOS = (MODELO_RECOMENDADO, MODELO_RESERVA, "qwen2.5:7b", "llama3.1:8b")
TIMEOUT_CURTO_S = 4.0
TIMEOUT_CHAT_S = 180.0  # modelo local em PC simples pode demorar
MAX_RODADAS_FERRAMENTAS = 4

MSG_SEM_OLLAMA = (
    "A IA do Jarvis ainda não está instalada neste PC, senhor. É grátis e sem chave: "
    "instale o Ollama (botão na aba IA do Jarvis) e baixe o modelo recomendado. "
    "Se o PC for fraco, dá para usar a chave grátis do Google na aba Chave do Google."
)
MSG_SEM_MODELO = (
    "O Ollama está instalado, mas o modelo da IA do Jarvis ainda não foi baixado, senhor. "
    "Na aba IA do Jarvis, clique em Baixar o modelo (uma vez só, cerca de 2 GB)."
)
MSG_FALHOU = (
    "A IA local não respondeu agora, senhor. Confira se o Ollama está aberto "
    "e tente de novo; se o PC estiver muito ocupado, ela pode demorar."
)


def _cliente(transporte: httpx.BaseTransport | None, timeout: float) -> httpx.Client:
    return httpx.Client(transport=transporte, timeout=timeout)


def estado(
    *, transporte: httpx.BaseTransport | None = None, modelo: str = MODELO_RECOMENDADO
) -> dict[str, Any]:
    """Estado da IA local: Ollama aberto? modelo baixado? pronto para usar?"""
    resultado: dict[str, Any] = {
        "ollama_aberto": False,
        "modelos": [],
        "modelo": modelo,
        "modelo_baixado": False,
        "pronto": False,
        "mensagem": MSG_SEM_OLLAMA,
    }
    try:
        with _cliente(transporte, TIMEOUT_CURTO_S) as cliente:
            resposta = cliente.get(f"{BASE_OLLAMA}/api/tags")
        if resposta.status_code != 200:
            return resultado
        dados = resposta.json()
    except Exception:  # noqa: BLE001 - sem Ollama e um estado normal
        return resultado
    modelos = []
    if isinstance(dados, dict) and isinstance(dados.get("models"), list):
        modelos = [
            str(item.get("name", ""))
            for item in dados["models"]
            if isinstance(item, dict) and item.get("name")
        ]
    resultado["ollama_aberto"] = True
    resultado["modelos"] = modelos
    resultado["modelo_baixado"] = any(
        nome == modelo or nome.startswith(modelo.split(":")[0] + ":") for nome in modelos
    )
    resultado["pronto"] = bool(resultado["modelo_baixado"])
    resultado["mensagem"] = (
        "IA do Jarvis pronta neste PC, senhor: grátis, sem chave e sem sair do computador."
        if resultado["pronto"]
        else MSG_SEM_MODELO
    )
    return resultado


def pronto(*, transporte: httpx.BaseTransport | None = None) -> bool:
    """True quando da para conversar com a IA local agora."""
    return bool(estado(transporte=transporte)["pronto"])


def baixar_modelo(
    modelo: str = MODELO_RECOMENDADO,
    *,
    transporte: httpx.BaseTransport | None = None,
    progresso: Callable[[int, str], None] | None = None,
) -> tuple[bool, str]:
    """Baixa o modelo pelo Ollama, avisando o progresso (0-100) se pedirem."""
    if modelo not in MODELOS_CONHECIDOS:
        return False, "Modelo fora da lista do Jarvis, senhor."
    try:
        with _cliente(transporte, None) as cliente:  # download pode levar minutos
            with cliente.stream(
                "POST", f"{BASE_OLLAMA}/api/pull", json={"name": modelo, "stream": True}
            ) as resposta:
                if resposta.status_code != 200:
                    return False, MSG_SEM_OLLAMA
                for linha in resposta.iter_lines():
                    if not linha.strip():
                        continue
                    try:
                        evento = json.loads(linha)
                    except ValueError:
                        continue
                    if not isinstance(evento, dict):
                        continue
                    if evento.get("error"):
                        return False, f"O download falhou, senhor: {evento['error']}"
                    total = evento.get("total") or 0
                    feito = evento.get("completed") or 0
                    if progresso is not None and isinstance(total, (int, float)) and total:
                        percentual = int(100 * float(feito) / float(total))
                        progresso(min(percentual, 100), str(evento.get("status", "")))
    except Exception as erro:  # noqa: BLE001
        logger.warning("download do modelo local falhou (%s)", type(erro).__name__)
        return False, MSG_SEM_OLLAMA
    if progresso is not None:
        progresso(100, "pronto")
    return True, "Modelo baixado, senhor! A IA do Jarvis já funciona sem chave nenhuma. 🎉"


# ---------------------------------------------------------------- ferramentas
_TIPOS_JSON = {str: "string", int: "integer", float: "number", bool: "boolean"}


def esquema_ferramentas(funcoes: Sequence[Callable[..., str]]) -> list[dict[str, Any]]:
    """Schema de ferramentas (formato Ollama/OpenAI) a partir das funcoes reais."""
    esquemas: list[dict[str, Any]] = []
    for funcao in funcoes:
        propriedades: dict[str, Any] = {}
        obrigatorios: list[str] = []
        try:
            assinatura = inspect.signature(funcao)
        except (TypeError, ValueError):
            continue
        for nome, parametro in assinatura.parameters.items():
            if nome in ("self", "cls") or parametro.kind in (
                inspect.Parameter.VAR_POSITIONAL,
                inspect.Parameter.VAR_KEYWORD,
            ):
                continue
            tipo = _TIPOS_JSON.get(parametro.annotation, "string")  # type: ignore[arg-type]
            propriedades[nome] = {"type": tipo}
            if parametro.default is inspect.Parameter.empty:
                obrigatorios.append(nome)
        descricao = (inspect.getdoc(funcao) or funcao.__name__).split("\n")[0][:300]
        esquemas.append(
            {
                "type": "function",
                "function": {
                    "name": funcao.__name__,
                    "description": descricao,
                    "parameters": {
                        "type": "object",
                        "properties": propriedades,
                        "required": obrigatorios,
                    },
                },
            }
        )
    return esquemas


def _post_chat(
    corpo: dict[str, Any], transporte: httpx.BaseTransport | None
) -> dict[str, Any] | None:
    try:
        with _cliente(transporte, TIMEOUT_CHAT_S) as cliente:
            resposta = cliente.post(f"{BASE_OLLAMA}/api/chat", json=corpo)
        if resposta.status_code != 200:
            logger.warning("ollama chat respondeu HTTP %s", resposta.status_code)
            return None
        dados = resposta.json()
        return dados if isinstance(dados, dict) else None
    except Exception as erro:  # noqa: BLE001
        logger.warning("ollama chat falhou (%s)", type(erro).__name__)
        return None


def conversar(
    mensagens: list[dict[str, Any]],
    *,
    modelo: str = MODELO_RECOMENDADO,
    ferramentas: Mapping[str, Callable[..., str]] | None = None,
    transporte: httpx.BaseTransport | None = None,
) -> str:
    """Uma conversa com a IA local, chamando ferramentas da lista fechada.

    ``mensagens`` segue o formato Ollama (system/user/assistant/tool). As
    ferramentas executadas sao as do registro (ja com trava de permissao e de
    plano); ferramenta fora da lista nunca roda. Devolve sempre um texto.
    """
    historico = list(mensagens)
    esquemas = esquema_ferramentas(list(ferramentas.values())) if ferramentas else []
    for _rodada in range(MAX_RODADAS_FERRAMENTAS + 1):
        corpo: dict[str, Any] = {"model": modelo, "messages": historico, "stream": False}
        if esquemas:
            corpo["tools"] = esquemas
        dados = _post_chat(corpo, transporte)
        if dados is None:
            return MSG_FALHOU
        mensagem = dados.get("message")
        if not isinstance(mensagem, dict):
            return MSG_FALHOU
        chamadas = mensagem.get("tool_calls")
        if not chamadas or not ferramentas:
            texto = str(mensagem.get("content") or "").strip()
            return texto or "Feito, senhor."
        historico.append(mensagem)
        for chamada in chamadas if isinstance(chamadas, list) else []:
            funcao = chamada.get("function", {}) if isinstance(chamada, dict) else {}
            nome = str(funcao.get("name", ""))
            argumentos = funcao.get("arguments") or {}
            if isinstance(argumentos, str):
                try:
                    argumentos = json.loads(argumentos)
                except ValueError:
                    argumentos = {}
            if not isinstance(argumentos, dict):
                argumentos = {}
            alvo = ferramentas.get(nome)
            if alvo is None:
                resultado = "Ferramenta fora da lista do Jarvis; nao executei."
            else:
                try:
                    resultado = str(alvo(**argumentos))
                except TypeError:
                    resultado = "Argumentos invalidos para essa ferramenta."
                except Exception:  # noqa: BLE001 - safe_tool ja protege; isto e reserva
                    logger.exception("ferramenta %s falhou na IA local", nome)
                    resultado = "Essa ferramenta falhou agora, senhor."
            historico.append({"role": "tool", "content": resultado, "tool_name": nome})
    return "Fiz o que deu, senhor. Pode repetir o pedido de outro jeito?"


def gerar_texto_local(
    prompt: str,
    *,
    modelo: str = MODELO_RECOMENDADO,
    transporte: httpx.BaseTransport | None = None,
) -> str | None:
    """Texto simples pela IA local (para resumir/roteiros sem chave)."""
    dados = _post_chat(
        {
            "model": modelo,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
        },
        transporte,
    )
    if dados is None:
        return None
    mensagem = dados.get("message")
    if not isinstance(mensagem, dict):
        return None
    texto = str(mensagem.get("content") or "").strip()
    return texto or None
