"""Ferramentas gerais do Vértice: resumir, traduzir e anotar (uteis para tudo).

``resumir_texto`` e ``traduzir`` pedem ao provedor de texto escolhido
(``jarvis.provedores``; Gemini por padrao) e
devolvem o texto pronto. ``anotar`` guarda uma anotacao rapida em
``Documentos/Vértice/anotacoes.md`` (cria o arquivo se nao existir e acrescenta no final se
ja existir; nunca apaga nem sobrescreve o que ja esta la).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING

from jarvis import provedores
from jarvis.tools.security import CaminhoRecusado, PathGuard

if TYPE_CHECKING:
    from jarvis.config import Settings

logger = logging.getLogger(__name__)

ARQUIVO_ANOTACOES = "documentos/Vértice/anotacoes.md"
TEXTO_MAX_CHARS = 20_000
TEXTO_MIN_CHARS = 50
MSG_TEXTO_VAZIO = "Diga o texto, senhor."
MSG_TEXTO_CURTO = "Esse texto é curto demais para resumir. Me diga um texto maior."
MSG_TEXTO_LONGO = "Esse texto é comprido demais. Me diga um pedaço menor."
MSG_IDIOMA_VAZIO = "Para qual idioma, senhor? Por exemplo: inglês ou espanhol."
MSG_NOTA_VAZIA = "Diga a anotação, senhor."
MSG_IA_FALHOU = "Senhor, não consegui falar com a IA agora. Tente de novo em instantes."
MSG_GOOGLE_FALHOU = MSG_IA_FALHOU  # nome antigo, mantido por compatibilidade
MSG_PROTEGIDO = "Senhor, essa pasta é protegida (sistema, chaves ou pasta do Vértice)."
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
            settings: configuracoes (provedor de texto escolhido e suas chaves).
            guard: guarda de caminhos (atalhos de pasta e pastas protegidas).
            gerador: gera texto a partir de um prompt (injetavel em testes). None usa
                o provedor escolhido (``provedores.gerar_texto``).
        """
        self._gerador = gerador or (
            lambda prompt: provedores.gerar_texto(settings, prompt) or MSG_IA_FALHOU
        )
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
            return MSG_IA_FALHOU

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
            return MSG_IA_FALHOU

    def anotar(self, nota: str) -> str:
        """Salva uma anotação rápida em Documentos/Vértice/anotacoes.md (acrescenta no final).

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
        return f"Anotado em Documentos/Vértice/anotacoes.md: {texto}"
