"""Memoria do Jarvis: fatos simples que ele guarda entre uma abertura e outra.

O arquivo fica em ``%APPDATA%\\Jarvis\\memoria.json`` no Windows
(``~/.config/jarvis/memoria.json`` nos outros sistemas), ao lado do
``preferencias.json``. E texto puro (JSON), fica so neste computador e a pessoa pode ver e
apagar tudo na engrenagem, aba Geral, secao Memoria.

Formato: ``{"fatos": ["O nome dele e Theo", "Mora em Goiania", ...]}`` — uma lista de
frases curtas, na ordem em que foram aprendidas.

Regras:
- limites saos: no maximo ``MAX_FATOS`` fatos, cada um com ate ``FATO_MAX`` caracteres;
- fato repetido (mesmo texto, ignorando maiusculas) nao entra de novo;
- escrita atomica (arquivo temporario na mesma pasta + ``os.replace``);
- nenhuma funcao levanta excecao: erro vira log + mensagem simples para o usuario;
- arquivo corrompido vale como memoria vazia (nunca derruba o Jarvis).
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import unicodedata
from pathlib import Path

logger = logging.getLogger(__name__)

ARQUIVO = "memoria.json"
MAX_FATOS = 100
FATO_MAX = 200
ARQUIVO_MAX_BYTES = 256 * 1024  # 100 fatos curtos dao bem menos que isso

MSG_FATO_VAZIO = "Diga o que devo lembrar, senhor."
MSG_FATO_LONGO = "Isso é comprido demais para a minha memória. Diga em uma frase curta."
MSG_JA_LEMBRAVA = "Isso eu já lembrava, senhor."
MSG_MEMORIA_CHEIA = (
    "Minha memória está cheia, senhor. Peça para eu esquecer algo antigo ou apague na "
    "engrenagem, em Geral, na seção Memória."
)
MSG_SALVAR_FALHOU = "Senhor, não consegui guardar isso na memória. Tente de novo."
MSG_ESQUECER_VAZIO = "O que devo esquecer, senhor? Diga o assunto, ou peça para esquecer tudo."
MSG_NAO_ACHEI = "Não achei nada disso na minha memória, senhor."
MSG_MEMORIA_VAZIA = "Não lembro de nada ainda, senhor. Me conte algo e eu guardo."
# Palavras que significam "apaga tudo" na ferramenta esquecer.
PALAVRAS_TUDO = frozenset({"tudo", "todos", "todas", "tudo mesmo", "tudo isso"})


def caminho_memoria() -> Path:
    """Caminho do ``memoria.json`` (mesma pasta das preferencias)."""
    from jarvis.ui import preferencias

    return preferencias.caminho_preferencias().parent / ARQUIVO


def limpar_fato(fato: object) -> str:
    """Fato pronto para guardar: uma linha so, espacos normalizados, sem controles."""
    if not isinstance(fato, str):
        return ""
    texto = " ".join(fato.split())
    return "".join(
        caractere
        for caractere in texto
        if unicodedata.category(caractere) not in {"Cc", "Cf", "Cs", "Zl", "Zp"}
        or caractere == "\u200d"
    ).strip()


def _chave(fato: str) -> str:
    """Forma de comparar fatos (sem maiusculas nem pontuacao das pontas)."""
    return fato.strip().strip(".!").casefold()


def carregar(caminho: Path | None = None) -> list[str]:
    """Fatos guardados, na ordem em que foram aprendidos ([] se nao houver nada)."""
    try:
        arquivo = caminho or caminho_memoria()
        if not arquivo.exists():
            return []
        with arquivo.open("rb") as entrada:
            bruto = entrada.read(ARQUIVO_MAX_BYTES + 1)
        if len(bruto) > ARQUIVO_MAX_BYTES:
            logger.warning("arquivo de memoria grande demais; usando memoria vazia")
            return []
        dados = json.loads(bruto.decode("utf-8-sig"))  # aceita BOM (Bloco de Notas)
    except (OSError, ValueError, RuntimeError):
        logger.warning("nao consegui ler a memoria; usando memoria vazia", exc_info=True)
        return []
    fatos = dados.get("fatos") if isinstance(dados, dict) else None
    if not isinstance(fatos, list):
        return []
    limpos: list[str] = []
    vistos: set[str] = set()
    for item in fatos:
        fato = limpar_fato(item)
        if fato and len(fato) <= FATO_MAX and _chave(fato) not in vistos:
            vistos.add(_chave(fato))
            limpos.append(fato)
    return limpos[-MAX_FATOS:]


def _gravar(fatos: list[str], caminho: Path | None = None) -> bool:
    """Grava a lista inteira de forma atomica. True se gravou."""
    temporario: str | None = None
    try:
        arquivo = caminho or caminho_memoria()
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        descritor, temporario = tempfile.mkstemp(
            prefix=".memoria-", suffix=".tmp", dir=arquivo.parent
        )
        with os.fdopen(descritor, "w", encoding="utf-8") as saida:
            json.dump({"fatos": fatos}, saida, ensure_ascii=False, indent=2)
            saida.flush()
            os.fsync(saida.fileno())
        os.replace(temporario, arquivo)
        temporario = None
    except (OSError, ValueError, TypeError, RuntimeError):
        logger.warning("nao consegui gravar a memoria", exc_info=True)
        return False
    finally:
        if temporario is not None:
            try:
                os.unlink(temporario)
            except OSError:
                pass
    return True


def lembrar(fato: object, caminho: Path | None = None) -> tuple[bool, str]:
    """Guarda um fato novo. Devolve (deu_certo, mensagem para o usuario)."""
    texto = limpar_fato(fato)
    if not texto:
        return False, MSG_FATO_VAZIO
    if len(texto) > FATO_MAX:
        return False, MSG_FATO_LONGO
    fatos = carregar(caminho)
    if _chave(texto) in {_chave(f) for f in fatos}:
        return True, MSG_JA_LEMBRAVA
    if len(fatos) >= MAX_FATOS:
        return False, MSG_MEMORIA_CHEIA
    fatos.append(texto)
    if not _gravar(fatos, caminho):
        return False, MSG_SALVAR_FALHOU
    logger.info("fato guardado na memoria (%d no total)", len(fatos))
    return True, f"Guardado na memória, senhor: {texto}"


def esquecer(termo: object, caminho: Path | None = None) -> tuple[bool, str]:
    """Apaga fatos: "tudo" apaga todos; senao apaga os que contem o termo dito.

    Devolve (deu_certo, mensagem para o usuario).
    """
    texto = limpar_fato(termo)
    if not texto:
        return False, MSG_ESQUECER_VAZIO
    fatos = carregar(caminho)
    if not fatos:
        return True, MSG_MEMORIA_VAZIA
    if _chave(texto) in PALAVRAS_TUDO:
        if not _gravar([], caminho):
            return False, MSG_SALVAR_FALHOU
        logger.info("memoria apagada por completo (%d fatos)", len(fatos))
        return True, "Pronto, senhor: esqueci tudo o que eu lembrava."
    alvo = _chave(texto)
    restantes = [f for f in fatos if alvo not in _chave(f)]
    apagados = len(fatos) - len(restantes)
    if not apagados:
        return False, MSG_NAO_ACHEI
    if not _gravar(restantes, caminho):
        return False, MSG_SALVAR_FALHOU
    logger.info("esqueci %d fato(s) da memoria", apagados)
    if apagados == 1:
        return True, "Pronto, senhor: esqueci isso."
    return True, f"Pronto, senhor: esqueci {apagados} coisas da memória."


def apagar_fato_exato(fato: object, caminho: Path | None = None) -> tuple[bool, list[str]]:
    """Apaga UM fato pelo texto exato (botao da engrenagem). Devolve (ok, fatos_restantes).

    Texto vazio apaga tudo. Fato que nao existe nao e erro: devolve a lista como esta.
    """
    texto = limpar_fato(fato)
    fatos = carregar(caminho)
    if not texto:
        restantes: list[str] = []
    else:
        restantes = [f for f in fatos if _chave(f) != _chave(texto)]
    if restantes == fatos:
        return True, fatos
    if not _gravar(restantes, caminho):
        return False, fatos
    logger.info("fato apagado pela engrenagem (%d restantes)", len(restantes))
    return True, restantes


def listar(caminho: Path | None = None) -> str:
    """Frase com tudo o que ele lembra (para a ferramenta o_que_voce_lembra)."""
    fatos = carregar(caminho)
    if not fatos:
        return MSG_MEMORIA_VAZIA
    linhas = "\n".join(f"- {fato}" for fato in fatos)
    return f"É isto que eu lembro, senhor:\n{linhas}"


def fatos_para_prompt(
    caminho: Path | None = None, max_fatos: int = 30, max_chars: int = 1800
) -> list[str]:
    """Fatos mais recentes que cabem no prompt do sistema (teto de tamanho)."""
    escolhidos: list[str] = []
    total = 0
    for fato in reversed(carregar(caminho)):
        if len(escolhidos) >= max_fatos or total + len(fato) > max_chars:
            break
        escolhidos.append(fato)
        total += len(fato)
    escolhidos.reverse()
    return escolhidos
