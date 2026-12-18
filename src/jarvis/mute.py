"""Botao de mutar o microfone: estado compartilhado entre janela e sessao.

Mutado, o audio do microfone NAO vai para a sessao Gemini Live (a tarefa de
ouvir descarta os quadros em vez de enviar); o Vértice continua falando e a
camera continua como estiver. Desmutar volta a ouvir na hora, sem reiniciar
a sessao. O estado comeca aberto a cada abertura do app e sobrevive a
esconder na bandeja (o objeto vive enquanto o app viver).
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

LOG_NOME = "mute.log"
_LOG_MAX_BYTES = 64 * 1024

MSG_MUTADO = "Microfone mutado. O Vértice não está ouvindo você."
MSG_DESMUTADO = "Microfone aberto. O Vértice voltou a ouvir você."


def caminho_log() -> Path:
    """``mute.log`` na pasta de logs (``%APPDATA%\\Jarvis\\logs`` no instalado)."""
    from jarvis.config import pasta_logs

    return pasta_logs() / LOG_NOME


def registrar_log(mensagem: str, caminho: Path | None = None) -> None:
    """Anota um evento do mute em ``mute.log`` (so eventos, nunca audio)."""
    try:
        arquivo = caminho or caminho_log()
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        if arquivo.exists() and arquivo.stat().st_size > _LOG_MAX_BYTES:
            arquivo.write_text("", encoding="utf-8")
        linha = f"{datetime.now():%Y-%m-%d %H:%M:%S} {mensagem}\n"
        with arquivo.open("a", encoding="utf-8") as saida:
            saida.write(linha)
    except Exception:  # noqa: BLE001 - log nunca derruba o Vértice
        logger.debug("nao consegui gravar o mute.log", exc_info=True)


class GerenciadorMute:
    """Estado do mute para a janela (botao) e para a sessao Live (envio)."""

    def __init__(self) -> None:
        self._trava = threading.Lock()
        self._mutado = False  # comeca aberto, como sempre foi

    @property
    def mutado(self) -> bool:
        """True enquanto o microfone estiver mutado (nada vai para a sessao)."""
        with self._trava:
            return self._mutado

    def estado(self) -> dict[str, Any]:
        """Resumo para a tela."""
        return {"microfone_mutado": self.mutado}

    def alternar(self, mutado: bool) -> dict[str, Any]:
        """Botao da janela (ou Ctrl+M): muta/desmuta na hora, sem reiniciar nada."""
        with self._trava:
            mudou = mutado != self._mutado
            self._mutado = mutado
        if mudou:
            registrar_log("microfone mutado pelo botao" if mutado else "microfone aberto")
        return {
            "ok": True,
            "mensagem": MSG_MUTADO if mutado else MSG_DESMUTADO,
            **self.estado(),
        }
