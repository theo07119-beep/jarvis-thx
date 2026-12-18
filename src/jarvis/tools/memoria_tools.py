"""Ferramentas de memoria do Vértice: lembrar, esquecer e o_que_voce_lembra.

A memoria guarda fatos simples (nome, cidade, gostos) no ``memoria.json`` da pasta de
dados do proprio app — a mesma das preferencias, que nenhuma outra ferramenta alcanca.
Por isso estas acoes nao pedem permissao de arquivos: elas so mexem no arquivo de
memoria do Vértice, nunca nos arquivos do usuario. A memoria so muda por estas
ferramentas de voz: nao ha gerenciamento de memoria nas configuracoes (0.18.0).
"""

from __future__ import annotations

import logging
from pathlib import Path

from jarvis import memoria

logger = logging.getLogger(__name__)


class MemoriaTools:
    """Memoria persistente: guarda fatos simples entre uma abertura e outra."""

    TOOL_NAMES: tuple[str, ...] = (
        "lembrar",
        "esquecer",
        "o_que_voce_lembra",
    )

    def __init__(self, caminho: Path | None = None) -> None:
        """Cria as ferramentas de memoria.

        Args:
            caminho: arquivo de memoria; None usa o ``memoria.json`` da pasta do usuario
                (os testes apontam para uma pasta temporaria).
        """
        self._caminho = caminho

    def lembrar(self, fato: str) -> str:
        """Guarda um fato simples sobre o senhor na memória (fica mesmo fechando o Vértice).

        Args:
            fato: o fato em uma frase curta, ex.: "O nome dele é Theo" ou "Mora em Goiânia".
        """
        _ok, mensagem = memoria.lembrar(fato, self._caminho)
        return mensagem

    def esquecer(self, o_que: str) -> str:
        """Apaga da memória o que o senhor pedir ("tudo" apaga a memória inteira).

        Args:
            o_que: o assunto a esquecer, ex.: "meu nome" ou "tudo".
        """
        _ok, mensagem = memoria.esquecer(o_que, self._caminho)
        return mensagem

    def o_que_voce_lembra(self) -> str:
        """Lista tudo o que está guardado na memória do Vértice."""
        return memoria.listar(self._caminho)
