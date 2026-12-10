"""Ferramentas gerais do Jarvis: resumir, traduzir e anotar (uteis para tudo).

``resumir_texto`` e ``traduzir`` pedem ao Gemini (o mesmo cliente de texto do projeto) e
devolvem o texto pronto. ``anotar`` guarda uma anotacao rapida em
``Documentos/Jarvis/anotacoes.md`` (cria o arquivo se nao existir e acrescenta no final se
ja existir; nunca apaga nem sobrescreve o que ja esta la).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING

from google import genai
from google.genai import types

from jarvis.tools.security import CaminhoRecusado, PathGuard

if TYPE_CHECKING:
    from jarvis.config import Settings

logger = logging.getLogger(__name__)

ARQUIVO_ANOTACOES = "documentos/Jarvis/anotacoes.md"
TEXTO_MAX_CHARS = 20_000
TEXTO_MIN_CHARS = 50
MSG_TEXTO_VAZIO = "Diga o texto, senhor."
MSG_TEXTO_CURTO = "Esse texto é curto demais para resumir. Me diga um texto maior."
MSG_TEXTO_LONGO = "Esse texto é comprido demais. Me diga um pedaço menor."
MSG_IDIOMA_VAZIO = "Para qual idioma, senhor? Por exemplo: inglês ou espanhol."
MSG_NOTA_VAZIA = "Diga a anotação, senhor."
MSG_GOOGLE_FALHOU = "Senhor, não consegui falar com o Google agora. Tente de novo em instantes."
MSG_PROTEGIDO = "Senhor, essa pasta é protegida (sistema, chaves ou pasta do Jarvis)."
MSG_CAMINHO_RECUSADO = "Senhor, não consigo salvar nessa pasta."
MSG_ANOTAR_FALHOU = "Senhor, não consegui salvar a anotação. Tente de novo."

PROMPT_RESUMO = (
    "Resuma o texto abaixo em português do Brasil, em poucas frases, mantendo só as ideias "
    "principais. Responda em português do Brasil, direto e curto.\n\nTexto:\n{texto}"
)
PROMPT_TRADUCAO = (
    "Traduza o texto abaixo para {idioma}. Devolva só a tradução, sem explicações."
    "\n\nTexto:\n{texto}"
)


def _gerar_com_gemini(settings: Settings, prompt: str) -> str:
    """Uma pergunta ao Gemini (texto); erro vira mensagem simples, nunca excecao."""
    try:
        cliente = genai.Client(
            api_key=settings.api_key,
            http_options=types.HttpOptions(
                timeout=12_000,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        resposta = cliente.models.generate_content(model=settings.text_model, contents=prompt)
        texto = (resposta.text or "").strip()
        return texto or MSG_GOOGLE_FALHOU
    except Exception:  # noqa: BLE001 - a ferramenta nunca levanta (o safe_tool tambem cobre)
        logger.warning("falha ao gerar texto", exc_info=True)
        return MSG_GOOGLE_FALHOU


def _validar_texto(texto: object) -> tuple[str | None, str]:
    """Texto limpo, ou (None, mensagem) quando nao da para usar."""
    limpo = " ".join(str(texto).split())
    if not limpo:
        return None, MSG_TEXTO_VAZIO
    if len(limpo) > TEXTO_MAX_CHARS:
        return None, MSG_TEXTO_LONGO
    return limpo, ""


class GeralTools:
    """Resumir, traduzir e anotar."""

    TOOL_NAMES: tuple[str, ...] = (
        "resumir_texto",
        "traduzir",
        "anotar",
    )

    def __init__(
        self,
        settings: Settings,
        guard: PathGuard,
        gerador: Callable[[str], str] | None = None,
    ) -> None:
        """Cria as ferramentas gerais.

        Args:
            settings: configuracoes (chave e modelo de texto do Gemini).
            guard: guarda de caminhos (atalhos de pasta e pastas protegidas).
            gerador: gera texto a partir de um prompt (injetavel em testes). None usa o Gemini.
        """
        self._gerador = gerador or (lambda prompt: _gerar_com_gemini(settings, prompt))
        self._guard = guard

    def resumir_texto(self, texto: str) -> str:
        """Resume um texto qualquer (escola, artigos, textos longos).

        Args:
            texto: o texto a resumir.
        """
        limpo, erro = _validar_texto(texto)
        if limpo is None:
            return erro
        if len(limpo) < TEXTO_MIN_CHARS:
            return MSG_TEXTO_CURTO
        try:
            return self._gerador(PROMPT_RESUMO.format(texto=limpo))
        except Exception:  # noqa: BLE001 - a ferramenta nunca levanta
            logger.warning("falha ao resumir texto", exc_info=True)
            return MSG_GOOGLE_FALHOU

    def traduzir(self, texto: str, idioma: str) -> str:
        """Traduz um texto para o idioma pedido.

        Args:
            texto: o texto a traduzir.
            idioma: o idioma de destino, ex.: "inglês" ou "espanhol".
        """
        limpo, erro = _validar_texto(texto)
        if limpo is None:
            return erro
        destino = " ".join(str(idioma).split())
        if not destino:
            return MSG_IDIOMA_VAZIO
        try:
            return self._gerador(PROMPT_TRADUCAO.format(texto=limpo, idioma=destino))
        except Exception:  # noqa: BLE001 - a ferramenta nunca levanta
            logger.warning("falha ao traduzir texto", exc_info=True)
            return MSG_GOOGLE_FALHOU

    def anotar(self, nota: str) -> str:
        """Salva uma anotação rápida em Documentos/Jarvis/anotacoes.md (acrescenta no final).

        Args:
            nota: a anotação a salvar.
        """
        texto = " ".join(str(nota).split())
        if not texto:
            return MSG_NOTA_VAZIA
        try:
            alvo = self._guard.resolve(ARQUIVO_ANOTACOES)
        except CaminhoRecusado:
            return MSG_CAMINHO_RECUSADO
        if self._guard.is_protected(alvo):
            return MSG_PROTEGIDO
        try:
            alvo.parent.mkdir(parents=True, exist_ok=True)
            agora = datetime.now().strftime("%d/%m/%Y %H:%M")
            with alvo.open("a", encoding="utf-8") as handle:
                handle.write(f"\n- [{agora}] {texto}\n")
        except OSError:
            logger.warning("falha ao salvar anotação", exc_info=True)
            return MSG_ANOTAR_FALHOU
        logger.info("anotação salva: %s", alvo)
        return f"Anotado em Documentos/Jarvis/anotacoes.md: {texto}"
