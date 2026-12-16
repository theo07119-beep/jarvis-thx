"""Comandos locais instantaneos do chat por texto: sem IA, sem internet, sem espera.

Frases simples e fechadas ("que horas sao", "pausa a musica", "otimiza meu
PC", "liga o modo foco por 25 minutos") rodam direto na ferramenta ja
registrada -- respeitando as permissoes, porque passam pelo registro -- em
vez de ir e voltar do modelo. Qualquer outra frase devolve None e a conversa
segue normal com a IA. Lista fechada de proposito: na duvida, nao intercepta.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from typing import Any

logger = logging.getLogger(__name__)


def _norm(texto: object) -> str:
    bruto = unicodedata.normalize("NFKD", str(texto or ""))
    sem = "".join(c for c in bruto if not unicodedata.combining(c))
    limpo = re.sub(r"[^a-z0-9 ]", " ", sem.lower())
    return " ".join(limpo.split())


def _chamar(registro: Any, nome: str, *args: Any, **kwargs: Any) -> str | None:
    ferramenta = registro.get(nome) if registro is not None else None
    if ferramenta is None:
        return None
    try:
        return str(ferramenta(*args, **kwargs))
    except Exception:  # noqa: BLE001 - comando local nunca derruba o chat
        logger.warning("comando local %s falhou", nome, exc_info=True)
        return None


_MIDIA = (
    (("pausa a musica", "pausar a musica", "para a musica"), "pausar"),
    (("toca a musica", "continua a musica", "volta a musica"), "tocar"),
    (("proxima musica", "proxima faixa", "pula a musica"), "proxima"),
    (("musica anterior", "faixa anterior"), "anterior"),
    (("aumenta o volume", "aumentar o volume", "mais volume"), "volume mais"),
    (("diminui o volume", "diminuir o volume", "menos volume"), "volume menos"),
    (("deixa mudo", "tira o mudo"), "mudo"),
)


def interpretar(texto: str, registro: Any) -> str | None:
    """Resposta instantanea para um comando local conhecido, ou None.

    Args:
        texto: o que a pessoa digitou no chat.
        registro: ToolRegistry (as ferramentas passam pelas permissoes).
    """
    frase = _norm(texto)
    for prefixo in ("jarvis ", "ei jarvis ", "por favor "):
        if frase.startswith(prefixo):
            frase = frase[len(prefixo):]
    if not frase:
        return None
    if frase in ("para", "para de falar", "cancela", "chega"):
        return "Parado, senhor. É só falar o que precisa."
    if frase in ("que horas sao", "que horas", "hora", "que dia e hoje", "data de hoje", "data"):
        return _chamar(registro, "current_time")
    if frase in ("como esta meu pc", "como esta o pc", "como esta meu computador",
                 "saude do pc", "saude do computador"):
        return _chamar(registro, "saude_do_pc")
    if frase in ("otimiza meu pc", "otimiza o pc", "otimiza meu computador",
                 "otimizar pc", "meu pc esta lento", "pc esta lento", "deixa o pc leve"):
        return _chamar(registro, "otimizar_pc")
    if frase in ("limpa os temporarios", "limpar temporarios", "limpa o lixo do pc"):
        return _chamar(registro, "limpar_temporarios")
    for trechos, acao in _MIDIA:
        if frase in trechos:
            return _chamar(registro, "controle_midia", acao)
    if frase in ("desliga o modo foco", "desativar modo foco", "sai do modo foco"):
        return _chamar(registro, "modo_foco", "desligar")
    foco = re.fullmatch(r"(?:liga o |ativar |liga )?modo foco(?: por (\d{1,3}) minutos)?", frase)
    if foco or frase in ("nao perturbe", "liga o nao perturbe"):
        minutos = int(foco.group(1)) if foco and foco.group(1) else 25
        return _chamar(registro, "modo_foco", "ligar", minutos)
    if frase in ("lista de compras", "o que tem na lista de compras", "minha lista de compras"):
        return _chamar(registro, "lista_de_compras", "listar")
    compra = re.fullmatch(r"(?:adiciona|anota|coloca) (.+) na lista de compras", frase)
    if compra:
        return _chamar(registro, "lista_de_compras", "adicionar", compra.group(1))
    if frase in ("cancela o desligamento", "cancelar desligamento"):
        return _chamar(registro, "energia_pc", "cancelar")
    if frase in ("desliga o pc", "desliga o computador", "desligar pc"):
        # Sem confirmado: a ferramenta so pergunta, nada desliga.
        return _chamar(registro, "energia_pc", "desligar")
    if frase in ("reinicia o pc", "reinicia o computador"):
        return _chamar(registro, "energia_pc", "reiniciar")
    return None
