"""Ferramentas do Modo Tradutor: ligar/desligar a traducao ao vivo por voz.

O estado vive em ``jarvis.tradutor`` (compartilhado com o botao da janela e a
sessao de voz). Ligado, o Vértice para de conversar e so traduz o que ouve,
nos dois sentidos, ate desligar no botao, com Ctrl+T ou pedindo por voz.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


class TradutorTools:
    """Ativar e desativar o Modo Tradutor."""

    TOOL_NAMES: tuple[str, ...] = (
        "ativar_tradutor",
        "desativar_tradutor",
    )

    def __init__(self, gerenciador: Any = None) -> None:
        """Cria as ferramentas.

        Args:
            gerenciador: estado do tradutor (testes); None usa o singleton
                ``jarvis.tradutor.ESTADO``, o mesmo do botao da janela.
        """
        self._gerenciador = gerenciador

    def _estado(self) -> Any:
        if self._gerenciador is not None:
            return self._gerenciador
        from jarvis import tradutor

        return tradutor.ESTADO

    def ativar_tradutor(self, de: str = "", para: str = "") -> str:
        """Liga o Modo Tradutor: ele ouve e traduz a fala na hora, nos dois sentidos.

        Args:
            de: idioma de origem (ex.: "português"). Vazio usa o salvo nas configurações.
            para: idioma de destino (ex.: "inglês"). Vazio usa o salvo nas configurações.
        """
        resultado = self._estado().alternar(True, de=de, para=para)
        return str(resultado.get("mensagem") or "Modo Tradutor ligado, senhor.")

    def desativar_tradutor(self) -> str:
        """Desliga o Modo Tradutor e volta a conversar normalmente."""
        resultado = self._estado().alternar(False)
        return str(resultado.get("mensagem") or "Modo Tradutor desligado, senhor.")
