"""Modo foco / nao perturbe: estado local leve, com hora para acabar sozinho.

Um JSON pequeno na pasta de dados (``foco.json``: ``{"ate": <epoch>}``). Quem
consulta (apitos de lembrete, puxar assunto) le o arquivo na hora -- sem
thread, sem polling, sem gastar RAM parado. Arquivo ausente/corrompido ou
prazo vencido = foco desligado. Nada aqui levanta excecao para quem chama.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path

from jarvis import dados

logger = logging.getLogger(__name__)

ARQUIVO = "foco.json"
MINUTOS_MAX = 8 * 60


def _ate(pasta: Path | None) -> float:
    bruto = dados.ler(ARQUIVO, {}, pasta)
    if isinstance(bruto, dict):
        try:
            return float(bruto.get("ate") or 0)
        except (TypeError, ValueError):
            return 0.0
    return 0.0


def ativo(pasta: Path | None = None, agora: float | None = None) -> bool:
    """True se o modo foco esta ligado e ainda nao venceu."""
    try:
        return _ate(pasta) > (time.time() if agora is None else agora)
    except Exception:  # noqa: BLE001 - consultar o foco nunca derruba nada
        logger.debug("nao consegui ler o modo foco", exc_info=True)
        return False


def restante_minutos(pasta: Path | None = None, agora: float | None = None) -> int:
    """Minutos que faltam para o foco acabar (0 = desligado)."""
    faltam = _ate(pasta) - (time.time() if agora is None else agora)
    return max(0, int(faltam // 60) + (1 if faltam % 60 else 0)) if faltam > 0 else 0


def ligar(minutos: float, pasta: Path | None = None, agora: float | None = None) -> int:
    """Liga o foco por ``minutos`` (1 a 480); devolve os minutos valendo."""
    try:
        valor = int(float(minutos))
    except (TypeError, ValueError):
        valor = 25
    valor = max(1, min(valor, MINUTOS_MAX))
    base = time.time() if agora is None else agora
    dados.gravar(ARQUIVO, {"ate": base + valor * 60}, pasta)
    return valor


def desligar(pasta: Path | None = None) -> None:
    """Desliga o foco na hora."""
    dados.gravar(ARQUIVO, {"ate": 0}, pasta)
