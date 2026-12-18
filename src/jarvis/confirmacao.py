"""Confirmação por "sim" antes de ação importante (ideia do Reel).

Ação importante não executa direto: fica pendente, o assistente pergunta
e só o "sim" da pessoa libera. "Não"/silêncio/expirou = cancela.
"""
from __future__ import annotations

import re
import time
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Callable

# Ferramentas que mexem com o mundo lá fora ou apagam/desligam coisas.
ACOES_IMPORTANTES = frozenset({
    "whatsapp_confirmar_envio", "enviar_email", "apagar_arquivo",
    "desligar_pc", "reiniciar_pc", "limpar_temporarios",
    "postar_youtube", "postar_instagram",
})


def _norm(texto: object) -> str:
    bruto = unicodedata.normalize("NFKD", str(texto or ""))
    sem = "".join(c for c in bruto if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", sem.lower()).split())


def eh_sim(texto: object) -> bool:
    return _norm(texto) in {"sim", "pode", "pode sim", "confirma", "confirmo",
                            "manda", "faz isso", "isso", "aham", "uhum"}


def eh_nao(texto: object) -> bool:
    return _norm(texto) in {"nao", "cancela", "cancelar", "para", "deixa",
                            "nao faz", "esquece"}


@dataclass
class Pendente:
    descricao: str
    executar: Callable[[], Any]
    criada_em: float = field(default_factory=time.time)
    validade_s: float = 60.0

    def expirada(self, agora: float | None = None) -> bool:
        return (agora or time.time()) - self.criada_em > self.validade_s


class Confirmacoes:
    """Uma ação pendente por vez — simples de entender e de cancelar."""

    def __init__(self) -> None:
        self._pendente: Pendente | None = None

    def pedir(self, descricao: str, executar: Callable[[], Any]) -> str:
        self._pendente = Pendente(descricao, executar)
        return f"Posso {descricao}? Fala 'sim' pra eu fazer, ou 'não' pra cancelar."

    def responder(self, texto: object) -> str | None:
        """Trata a resposta da pessoa; None = não era resposta de confirmação."""
        if self._pendente is None:
            return None
        if self._pendente.expirada():
            self._pendente = None
            return "Passou do tempo, cancelei. É só pedir de novo."
        if eh_sim(texto):
            pendente, self._pendente = self._pendente, None
            resultado = pendente.executar()
            return str(resultado) if resultado else "Feito."
        if eh_nao(texto):
            self._pendente = None
            return "Cancelado, não fiz nada."
        return None

    @property
    def aguardando(self) -> bool:
        return self._pendente is not None and not self._pendente.expirada()
