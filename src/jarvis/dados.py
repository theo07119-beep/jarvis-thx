"""Dados locais do Vértice (financas, lembretes, integracoes) em JSON na pasta do usuario.

Mesma pasta das chaves e preferencias (``%APPDATA%\\Jarvis`` no Windows): nada
disso sai do computador. Escrita atomica (temporario + ``os.replace``); leitura
tolerante (arquivo ausente/corrompido = padrao). Nenhuma funcao levanta excecao
para quem chama: erro vira log + valor seguro.
"""

from __future__ import annotations

import json
import logging
import os
import re
import tempfile
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

ARQUIVO_MAX_BYTES = 1024 * 1024
_NOME_SEGURO = re.compile(r"^[a-z0-9_-]{1,40}\.json$")


def pasta_dados() -> Path:
    """Pasta de dados do usuario (a mesma do ``.env`` e das preferencias)."""
    from jarvis.armazenamento import pasta_usuario

    return pasta_usuario()


def caminho(nome: str, pasta: Path | None = None) -> Path | None:
    """Caminho de um arquivo de dados; None se o nome nao for um ``*.json`` simples."""
    if not isinstance(nome, str) or not _NOME_SEGURO.match(nome):
        return None
    return (pasta or pasta_dados()) / nome


def ler(nome: str, padrao: Any, pasta: Path | None = None) -> Any:
    """Le o JSON guardado; ausente, corrompido ou grande demais devolve ``padrao``."""
    arquivo = caminho(nome, pasta)
    if arquivo is None:
        return padrao
    try:
        if not arquivo.exists():
            return padrao
        with arquivo.open("rb") as entrada:
            bruto = entrada.read(ARQUIVO_MAX_BYTES + 1)
        if len(bruto) > ARQUIVO_MAX_BYTES:
            logger.warning("arquivo de dados grande demais: %s", nome)
            return padrao
        return json.loads(bruto.decode("utf-8-sig"))
    except (OSError, ValueError, RuntimeError):
        logger.warning("nao consegui ler os dados %s; usando o padrao", nome, exc_info=True)
        return padrao


def gravar(nome: str, dados: Any, pasta: Path | None = None) -> bool:
    """Grava ``dados`` como JSON (atomico). True se salvou."""
    arquivo = caminho(nome, pasta)
    if arquivo is None:
        return False
    temporario: str | None = None
    try:
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        descritor, temporario = tempfile.mkstemp(
            prefix=".dados-", suffix=".tmp", dir=arquivo.parent
        )
        with os.fdopen(descritor, "w", encoding="utf-8") as saida:
            json.dump(dados, saida, ensure_ascii=False, indent=2)
            saida.flush()
            os.fsync(saida.fileno())
        os.replace(temporario, arquivo)
        temporario = None
    except (OSError, ValueError, TypeError, RuntimeError):
        logger.warning("nao consegui gravar os dados %s", nome, exc_info=True)
        return False
    finally:
        if temporario is not None:
            try:
                os.unlink(temporario)
            except OSError:
                pass
    return True
