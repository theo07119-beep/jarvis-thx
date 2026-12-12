"""Ferramentas da Alexa: acionar comandos cadastrados (gatilhos do Voice Monkey).

Cada comando cadastrado na engrenagem > Conexões guarda um endereço de gatilho
que contém segredo: ele nunca aparece em resposta, log ou erro. Aqui só o nome
do comando é falado; o endereço vai direto para a requisição.
"""

from __future__ import annotations

import logging
import unicodedata
from pathlib import Path

import httpx

from jarvis import integracoes

logger = logging.getLogger(__name__)

TIMEOUT_S = 10.0
COMANDO_MAX = 120
MSG_SEM_CADASTRO = (
    "Ainda não há nenhum comando da Alexa cadastrado. Para cadastrar, abra a "
    "engrenagem, aba Conexões, e adicione o comando com o endereço de gatilho "
    "do Voice Monkey. Depois é só pedir pelo nome que o senhor deu."
)


def _normalizar(texto: object) -> str:
    """Minúsculas, sem acentos e sem espaços repetidos, para comparar nomes."""
    bruto = unicodedata.normalize("NFKD", str(texto or ""))
    sem_acento = "".join(c for c in bruto if not unicodedata.combining(c))
    return " ".join(sem_acento.lower().split())


class AlexaTools:
    """Comandos da Alexa cadastrados pelo senhor (gatilhos do Voice Monkey)."""

    TOOL_NAMES: tuple[str, ...] = ("listar_comandos_alexa", "acionar_alexa")

    def __init__(
        self, pasta: Path | None = None, transporte: httpx.BaseTransport | None = None
    ) -> None:
        """Cria as ferramentas da Alexa.

        Args:
            pasta: pasta de dados com o ``integracoes.json``; None usa a do usuário
                (os testes apontam para uma pasta temporária).
            transporte: transporte HTTP do httpx (injetável em testes).
        """
        self._pasta = pasta
        self._transporte = transporte

    def _comandos(self) -> dict[str, str]:
        return integracoes.carregar(self._pasta)["alexa_comandos"]

    def listar_comandos_alexa(self) -> str:
        """Lista os comandos da Alexa que o senhor cadastrou."""
        nomes = sorted(self._comandos())
        if not nomes:
            return MSG_SEM_CADASTRO
        return "Comandos da Alexa cadastrados: " + "; ".join(nomes) + "."

    def acionar_alexa(self, comando: str) -> str:
        """Pede para a Alexa executar um comando cadastrado (ex.: ligar a luz).

        Args:
            comando: nome do comando cadastrado, ex.: "ligar a luz do quarto".
                Pode ser parte do nome, se só um comando combinar.
        """
        comandos = self._comandos()
        if not comandos:
            return MSG_SEM_CADASTRO
        pedido = _normalizar(str(comando)[:COMANDO_MAX])
        if not pedido:
            return "Qual comando da Alexa o senhor quer? " + self.listar_comandos_alexa()
        por_norma = {_normalizar(nome): nome for nome in comandos}
        nome = por_norma.get(pedido)
        if nome is None:
            # Começo do nome vale mais: "ligar a luz" não combina com "desligar...".
            parciais = [
                original for norma, original in por_norma.items() if norma.startswith(pedido)
            ]
            if not parciais:
                parciais = [
                    original
                    for norma, original in por_norma.items()
                    if pedido in norma or norma in pedido
                ]
            if len(parciais) == 1:
                nome = parciais[0]
            elif len(parciais) > 1:
                opcoes = "; ".join(sorted(parciais))
                return f"Mais de um comando combina com isso: {opcoes}. Qual deles?"
            else:
                return (
                    f'Não achei um comando chamado "{str(comando).strip()[:60]}". '
                    + self.listar_comandos_alexa()
                )
        try:
            with httpx.Client(
                timeout=httpx.Timeout(TIMEOUT_S), transport=self._transporte
            ) as cliente:
                resposta = cliente.get(comandos[nome])
            if resposta.status_code >= 400:
                logger.warning("gatilho da Alexa recusado: HTTP %s", resposta.status_code)
                return (
                    f'O serviço da Alexa recusou o comando "{nome}". Confira se o '
                    "endereço de gatilho continua certo na engrenagem, aba Conexões."
                )
        except httpx.HTTPError:
            logger.warning("falha de rede ao acionar a Alexa", exc_info=True)
            return (
                "Não consegui falar com o serviço da Alexa agora (sem internet ou "
                "serviço fora do ar). Tente de novo em instantes."
            )
        logger.info("comando da Alexa acionado: %s", nome)
        return f"Pronto, pedi para a Alexa: {nome}."
