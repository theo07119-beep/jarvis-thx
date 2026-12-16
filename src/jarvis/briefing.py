"""Briefing do dia em cartoes (painelzinho): saudacao, clima, dia e manchetes.

Monta a sequencia reaproveitando as ferramentas que ja existem
(``InternetTools.clima``/``noticias`` e ``ProdutividadeTools.plano_do_dia``,
as mesmas por tras do ``bom_dia`` falado) -- nada de rede nova nem de
polling: quem chama (botao "Resumo do dia" ou a ferramenta de voz
``bom_dia``/``rotina_bom_dia``/``plano_do_dia`` rodando) pede uma vez e a
pagina mostra um cartao por vez.

Honestidade: item sem rede, sem cidade salva ou sem permissao de internet
e PULADO (nao entra cartao fingindo); saudacao/hora e o plano do dia sao
locais e sempre entram. Nenhuma funcao levanta excecao.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from jarvis.config import Settings

logger = logging.getLogger(__name__)

_DIAS = (
    "segunda-feira",
    "terça-feira",
    "quarta-feira",
    "quinta-feira",
    "sexta-feira",
    "sábado",
    "domingo",
)
_MESES = (
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)
_TEXTO_MAX = 600
_ITEM_MAX = 200


def _cartao(
    tipo: str, titulo: str, texto: str = "", itens: list[str] | None = None
) -> dict[str, Any]:
    return {
        "tipo": tipo,
        "titulo": titulo[:80],
        "texto": " ".join(str(texto or "").split())[:_TEXTO_MAX],
        "itens": [" ".join(str(i).split())[:_ITEM_MAX] for i in (itens or []) if str(i).strip()][
            :5
        ],
    }


def _saudacao(agora: datetime, nome: str = "") -> dict[str, Any]:
    saudacao = "Bom dia" if agora.hour < 12 else "Boa tarde" if agora.hour < 18 else "Boa noite"
    quem = f", {nome}" if nome else ""
    texto = (
        f"São {agora:%H:%M} de {_DIAS[agora.weekday()]}, {agora.day} de {_MESES[agora.month - 1]}."
    )
    return _cartao("saudacao", f"{saudacao}{quem}!", texto)


def montar_cartoes(
    settings: Settings,
    *,
    agora: datetime | None = None,
    internet_liberada: bool = False,
    internet: Any | None = None,
    produtividade: Any | None = None,
    pasta: Path | None = None,
) -> list[dict[str, Any]]:
    """Cartoes do briefing na ordem saudacao -> clima -> dia -> manchetes.

    Args:
        settings: configuracoes (cidade salva e nome de quem usa).
        agora: relogio injetavel (testes); None usa a hora local.
        internet_liberada: permissao "internet" ligada; sem ela, clima e
            manchetes nem sao tentados (cartao pulado).
        internet/produtividade: ferramentas injetaveis (testes); None cria
            as de verdade.
        pasta: pasta de dados locais das ferramentas; None usa a do usuario.
    """
    momento = agora or datetime.now()
    nome = " ".join(str(getattr(settings, "user_name", "") or "").split())[:40]
    cartoes = [_saudacao(momento, nome)]

    if internet is None and internet_liberada:
        from jarvis.tools.internet_tools import InternetTools

        internet = InternetTools(settings, pasta=pasta)
    if produtividade is None:
        from jarvis.tools.produtividade_tools import ProdutividadeTools

        produtividade = ProdutividadeTools(pasta=pasta)

    # Clima: so com permissao e cidade salva; falha de rede pula o cartao.
    if internet_liberada and internet is not None:
        cidade = str(getattr(settings, "cidade", "") or "").strip()
        if cidade:
            try:
                from jarvis.tools.internet_tools import (
                    MSG_CIDADE_NAO_ACHEI,
                    MSG_CLIMA_FALHOU,
                    MSG_SEM_CIDADE,
                )

                texto = internet.clima()
                if texto and texto not in (MSG_CLIMA_FALHOU, MSG_CIDADE_NAO_ACHEI, MSG_SEM_CIDADE):
                    cartoes.append(_cartao("clima", "Clima", texto))
            except Exception:  # noqa: BLE001 - cartao que falha e pulado
                logger.warning("briefing: clima falhou", exc_info=True)

    # Compromissos do calendario embutido + tarefas (local, sempre entra).
    try:
        plano = produtividade.plano_do_dia()
    except Exception:  # noqa: BLE001 - briefing nunca trava
        logger.warning("briefing: plano do dia falhou", exc_info=True)
        plano = ""
    if plano:
        cartoes.append(_cartao("dia", "Seu dia", plano))

    # Manchetes: sem rede/permissao, pula (nada de cartao de erro fingido).
    if internet_liberada and internet is not None:
        try:
            from jarvis.tools.internet_tools import MSG_NOTICIAS_FALHOU

            texto = internet.noticias()
            if texto and texto != MSG_NOTICIAS_FALHOU:
                itens = [
                    re.sub(r"^\d+\.\s*", "", linha).strip()
                    for linha in str(texto).splitlines()[1:]
                    if linha.strip()
                ]
                if itens:
                    cartoes.append(_cartao("noticias", "Manchetes", "", itens[:3]))
        except Exception:  # noqa: BLE001 - cartao que falha e pulado
            logger.warning("briefing: noticias falharam", exc_info=True)

    return cartoes
