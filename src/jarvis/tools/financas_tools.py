"""Ferramentas de financas do Vértice: gastos, ganhos, meta e dicas simples.

Tudo fica no ``financas.json`` da pasta de dados do proprio app (nada sai do
computador). As respostas sao frases curtas, prontas para falar em voz alta, em
linguagem simples. As dicas nunca prometem rendimento nem investimento: sao
habitos seguros (anotar, guardar um pouco, pensar antes de comprar).
"""

from __future__ import annotations

import logging
import unicodedata
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from jarvis import dados

if TYPE_CHECKING:
    from jarvis.config import Settings

logger = logging.getLogger(__name__)

ARQUIVO = "financas.json"
VALOR_MAXIMO = 1_000_000.0
DESCRICAO_MAX_CHARS = 120

MSG_VALOR_INVALIDO = "Senhor, o valor precisa ser maior que zero e até um milhão de reais."
MSG_DESCRICAO_VAZIA = "Diga a descrição, senhor. Por exemplo: lanche, mesada ou jogo."
MSG_SALVAR_FALHOU = "Senhor, não consegui salvar agora. Tente de novo em instantes."
MSG_SEM_LANCAMENTOS = "Ainda não tem nada anotado, senhor. Me diga um gasto ou um ganho."
DICAS_FIXAS = (
    "Três dicas simples, senhor: um, guarde um pouquinho de cada ganho, nem que seja "
    "pouco, antes de gastar. Dois, anote todo gasto, até o pequeno, para ver para onde "
    "o dinheiro vai. Três, antes de comprar algo por impulso, espere 24 horas e veja "
    "se ainda quer mesmo."
)


def _reais(valor: float) -> str:
    """Formata em reais do jeito brasileiro: R$ 1.234,56."""
    texto = f"{abs(valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{'-' if valor < 0 else ''}R$ {texto}"


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


class FinancasTools:
    """Anotar gastos e ganhos, ver o resumo, meta de economia e dicas."""

    TOOL_NAMES: tuple[str, ...] = (
        "registrar_gasto",
        "registrar_ganho",
        "resumo_financeiro",
        "definir_meta_economia",
        "dicas_financeiras",
    )

    def __init__(
        self,
        settings: Settings | None = None,
        pasta: Path | None = None,
        gerador: Callable[[str], str | None] | None = None,
        agora: Callable[[], datetime] | None = None,
    ) -> None:
        """Cria as ferramentas de financas.

        Args:
            settings: configuracoes (usadas so para gerar as dicas com IA).
            pasta: pasta de dados; None usa a pasta do usuario (testes usam temporaria).
            gerador: gera texto a partir de um prompt (injetavel em testes).
                None usa o provedor de texto do Vértice, se houver.
            agora: relogio injetavel em testes; None usa a hora real.
        """
        self._settings = settings
        self._pasta = pasta
        self._gerador = gerador
        self._agora = agora or datetime.now

    # -- arquivo ---------------------------------------------------------
    def _carregar(self) -> dict[str, Any]:
        bruto = dados.ler(ARQUIVO, {"lancamentos": [], "meta": None}, pasta=self._pasta)
        if not isinstance(bruto, dict):
            return {"lancamentos": [], "meta": None}
        lancamentos = bruto.get("lancamentos")
        meta = bruto.get("meta")
        return {
            "lancamentos": lancamentos if isinstance(lancamentos, list) else [],
            "meta": meta if isinstance(meta, dict) else None,
        }

    def _salvar(self, estado: dict[str, Any]) -> bool:
        return dados.gravar(ARQUIVO, estado, pasta=self._pasta)

    # -- registro --------------------------------------------------------
    def _registrar(self, tipo: str, valor: float, descricao: str) -> str:
        try:
            numero = float(valor)
        except (TypeError, ValueError):
            return MSG_VALOR_INVALIDO
        if not (0 < numero <= VALOR_MAXIMO):
            return MSG_VALOR_INVALIDO
        texto = " ".join(str(descricao or "").split())[:DESCRICAO_MAX_CHARS]
        if not texto:
            return MSG_DESCRICAO_VAZIA
        estado = self._carregar()
        estado["lancamentos"].append(
            {
                "tipo": tipo,
                "valor": round(numero, 2),
                "descricao": texto,
                "data": self._agora().isoformat(timespec="seconds"),
            }
        )
        if not self._salvar(estado):
            return MSG_SALVAR_FALHOU
        verbo = "Gasto anotado" if tipo == "gasto" else "Ganho anotado"
        return f"{verbo}, senhor: {_reais(numero)} em {texto}."

    def registrar_gasto(self, valor: float, descricao: str) -> str:
        """Anota um gasto (dinheiro que saiu).

        Args:
            valor: quanto gastou, em reais, ex.: 25.50.
            descricao: no que gastou, ex.: "lanche" ou "jogo".
        """
        return self._registrar("gasto", valor, descricao)

    def registrar_ganho(self, valor: float, descricao: str) -> str:
        """Anota um ganho (dinheiro que entrou).

        Args:
            valor: quanto ganhou, em reais, ex.: 50.
            descricao: de onde veio, ex.: "mesada" ou "presente".
        """
        return self._registrar("ganho", valor, descricao)

    # -- resumo ----------------------------------------------------------
    def _totais(self, lancamentos: list[Any]) -> tuple[float, float]:
        ganhos = gastos = 0.0
        for item in lancamentos:
            if not isinstance(item, dict):
                continue
            try:
                numero = float(item.get("valor", 0))
            except (TypeError, ValueError):
                continue
            if item.get("tipo") == "ganho":
                ganhos += numero
            elif item.get("tipo") == "gasto":
                gastos += numero
        return ganhos, gastos

    def _frase_meta(self, estado: dict[str, Any]) -> str:
        meta = estado.get("meta")
        if not meta:
            return ""
        try:
            alvo = float(meta.get("valor", 0))
        except (TypeError, ValueError):
            return ""
        if alvo <= 0:
            return ""
        ganhos, gastos = self._totais(estado["lancamentos"])
        guardado = max(ganhos - gastos, 0.0)
        descricao = str(meta.get("descricao") or "sua meta")
        if guardado >= alvo:
            return f" E a meta de {_reais(alvo)} para {descricao} já foi alcançada. Parabéns!"
        percentual = int(guardado / alvo * 100)
        faltam = alvo - guardado
        return (
            f" Na meta de {_reais(alvo)} para {descricao}, você já tem "
            f"{_reais(guardado)} ({percentual}%). Faltam {_reais(faltam)}."
        )

    def resumo_financeiro(self, periodo: str = "mes") -> str:
        """Mostra ganhos, gastos, saldo, maiores gastos e o progresso da meta.

        Args:
            periodo: "mes" para o mês atual (padrão) ou "tudo" para tudo que foi anotado.
        """
        estado = self._carregar()
        lancamentos = [i for i in estado["lancamentos"] if isinstance(i, dict)]
        tudo = _sem_acento(str(periodo or "mes").strip().lower()) in ("tudo", "total", "geral")
        if not tudo:
            atual = self._agora()
            filtrados = []
            for item in lancamentos:
                try:
                    quando = datetime.fromisoformat(str(item.get("data", "")))
                except ValueError:
                    continue
                if quando.year == atual.year and quando.month == atual.month:
                    filtrados.append(item)
            lancamentos = filtrados
        if not lancamentos and not estado.get("meta"):
            return MSG_SEM_LANCAMENTOS
        ganhos, gastos = self._totais(lancamentos)
        saldo = ganhos - gastos
        onde = "no total" if tudo else "neste mês"
        partes = [
            f"Senhor, {onde} você ganhou {_reais(ganhos)} e gastou {_reais(gastos)}. "
            f"Saldo: {_reais(saldo)}."
        ]
        maiores = sorted(
            (i for i in lancamentos if i.get("tipo") == "gasto"),
            key=lambda i: float(i.get("valor", 0) or 0),
            reverse=True,
        )[:3]
        if maiores:
            lista = ", ".join(
                f"{i.get('descricao', 'gasto')} ({_reais(float(i.get('valor', 0) or 0))})"
                for i in maiores
            )
            partes.append(f"Maiores gastos: {lista}.")
        frase_meta = self._frase_meta(estado)
        if frase_meta:
            partes.append(frase_meta.strip())
        return " ".join(partes)

    # -- meta ------------------------------------------------------------
    def definir_meta_economia(self, valor: float, descricao: str) -> str:
        """Define uma meta de economia (quanto quer juntar e para quê).

        Args:
            valor: quanto quer juntar, em reais, ex.: 300.
            descricao: para o que é a meta, ex.: "teclado novo".
        """
        try:
            numero = float(valor)
        except (TypeError, ValueError):
            return MSG_VALOR_INVALIDO
        if not (0 < numero <= VALOR_MAXIMO):
            return MSG_VALOR_INVALIDO
        texto = " ".join(str(descricao or "").split())[:DESCRICAO_MAX_CHARS]
        if not texto:
            return MSG_DESCRICAO_VAZIA
        estado = self._carregar()
        estado["meta"] = {
            "valor": round(numero, 2),
            "descricao": texto,
            "data": self._agora().isoformat(timespec="seconds"),
        }
        if not self._salvar(estado):
            return MSG_SALVAR_FALHOU
        return (
            f"Meta definida, senhor: juntar {_reais(numero)} para {texto}. "
            "No resumo financeiro eu mostro quanto já juntou."
        )

    # -- dicas -----------------------------------------------------------
    def dicas_financeiras(self) -> str:
        """Dá 3 dicas simples e seguras para cuidar do dinheiro (sem prometer rendimento)."""
        estado = self._carregar()
        ganhos, gastos = self._totais([i for i in estado["lancamentos"] if isinstance(i, dict)])
        prompt = (
            "Você é um assistente que fala português do Brasil com um adolescente. "
            f"Números anotados dele: ganhou {_reais(ganhos)}, gastou {_reais(gastos)}, "
            f"saldo {_reais(ganhos - gastos)}. Dê exatamente 3 dicas curtas, simples e "
            "seguras para cuidar do dinheiro (hábitos como anotar gastos e guardar um "
            "pouco de cada ganho). Nunca prometa rendimento, lucro ou investimento. "
            "Responda direto, pronto para ler em voz alta, sem listas com símbolos."
        )
        texto: str | None = None
        try:
            if self._gerador is not None:
                texto = self._gerador(prompt)
            else:
                from jarvis.provedores import gerar_texto

                texto = gerar_texto(self._settings, prompt)
        except Exception:  # noqa: BLE001 - sem IA, usa as dicas locais
            logger.warning("dicas com IA indisponíveis; usando dicas locais", exc_info=True)
            texto = None
        limpo = " ".join(str(texto).split()) if texto else ""
        return limpo or DICAS_FIXAS
