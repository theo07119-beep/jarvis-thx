"""Modo Tradutor: estado compartilhado entre janela e sessao, no estilo do mute.

Ligado, a sessao Live traduz o que a pessoa fala de um idioma para outro
(``de`` -> ``para``) em vez de conversar normalmente; desligado, volta a
conversa comum na hora, sem reiniciar a sessao. O ligado/desligado comeca
desligado a cada abertura do app; os idiomas escolhidos ficam salvos nas
preferencias (``tradutor_de``/``tradutor_para``) para a proxima vez.
"""

from __future__ import annotations

import logging
import threading
import unicodedata
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

LOG_NOME = "tradutor.log"
_LOG_MAX_BYTES = 64 * 1024

IDIOMA_PADRAO_DE = "português"
IDIOMA_PADRAO_PARA = "inglês"
IDIOMA_MAX = 40  # nome de idioma e curto ("português brasileiro" cabe folgado)

MSG_DESLIGADO = "Modo Tradutor desligado. Voltei a conversar normalmente."
MSG_IDIOMA_INVALIDO = "Idioma inválido: use um nome curto, sem quebra de linha."


def _msg_ligado(de: str, para: str) -> str:
    return f"Modo Tradutor ligado: vou traduzir de {de} para {para}."


def caminho_log() -> Path:
    """``tradutor.log`` na pasta de logs (``%APPDATA%\\Jarvis\\logs`` no instalado)."""
    from jarvis.config import pasta_logs

    return pasta_logs() / LOG_NOME


def registrar_log(mensagem: str, caminho: Path | None = None) -> None:
    """Anota um evento do tradutor em ``tradutor.log`` (so eventos, nunca o que foi dito)."""
    try:
        arquivo = caminho or caminho_log()
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        if arquivo.exists() and arquivo.stat().st_size > _LOG_MAX_BYTES:
            arquivo.write_text("", encoding="utf-8")
        linha = f"{datetime.now():%Y-%m-%d %H:%M:%S} {mensagem}\n"
        with arquivo.open("a", encoding="utf-8") as saida:
            saida.write(linha)
    except Exception:  # noqa: BLE001 - log nunca derruba o Vértice
        logger.debug("nao consegui gravar o tradutor.log", exc_info=True)


def idioma_valido(idioma: object) -> bool:
    """Diz se ``idioma`` serve: texto curto, sem quebra de linha nem controle."""
    if not isinstance(idioma, str):
        return False
    limpo = idioma.strip()
    if not limpo or len(limpo) > IDIOMA_MAX:
        return False
    return not any(
        unicodedata.category(caractere) in {"Cc", "Cf", "Cs", "Zl", "Zp"} for caractere in limpo
    )


def _limpar(idioma: object, padrao: str) -> str:
    """Idioma limpo se valido; senao o padrao (preferencia quebrada nao quebra nada)."""
    return idioma.strip() if idioma_valido(idioma) else padrao  # type: ignore[union-attr]


class GerenciadorTradutor:
    """Estado do Modo Tradutor para a janela (botao) e para a sessao Live."""

    def __init__(
        self,
        *,
        salvar: Callable[[dict[str, str]], bool] | None = None,
        carregar: Callable[[], dict[str, Any]] | None = None,
    ) -> None:
        self._salvar = salvar or _salvar_padrao
        self._trava = threading.Lock()
        self._ativo = False  # comeca desligado, como o mute comeca aberto
        self._de = IDIOMA_PADRAO_DE
        self._para = IDIOMA_PADRAO_PARA
        try:
            dados = carregar() if carregar else _carregar_padrao()
            self._de = _limpar(dados.get("de"), IDIOMA_PADRAO_DE)
            self._para = _limpar(dados.get("para"), IDIOMA_PADRAO_PARA)
        except Exception:  # noqa: BLE001 - sem preferencia legivel, valem os padroes
            logger.debug("nao consegui ler os idiomas do tradutor", exc_info=True)

    @property
    def ativo(self) -> bool:
        """True enquanto o Modo Tradutor estiver ligado."""
        with self._trava:
            return self._ativo

    @property
    def de(self) -> str:
        """Idioma de origem atual (o que a pessoa fala)."""
        with self._trava:
            return self._de

    @property
    def para(self) -> str:
        """Idioma de destino atual (para o qual o Vértice traduz)."""
        with self._trava:
            return self._para

    def estado(self) -> dict[str, Any]:
        """Resumo para a tela."""
        with self._trava:
            return {
                "tradutor_ativo": self._ativo,
                "tradutor_de": self._de,
                "tradutor_para": self._para,
            }

    def alternar(self, ativo: bool, de: str = "", para: str = "") -> dict[str, Any]:
        """Botao da janela: liga/desliga na hora e guarda os idiomas escolhidos.

        ``de``/``para`` vazios mantem os idiomas atuais; idioma invalido
        (longo demais ou com quebra de linha) recusa sem mudar nada.
        """
        if not isinstance(ativo, bool):
            return {"ok": False, "mensagem": MSG_IDIOMA_INVALIDO, **self.estado()}
        novo_de = de.strip() if isinstance(de, str) else de
        novo_para = para.strip() if isinstance(para, str) else para
        for idioma in (novo_de, novo_para):
            if idioma and not idioma_valido(idioma):
                return {"ok": False, "mensagem": MSG_IDIOMA_INVALIDO, **self.estado()}
        with self._trava:
            mudou = ativo != self._ativo
            idiomas_mudaram = bool(
                (novo_de and novo_de != self._de) or (novo_para and novo_para != self._para)
            )
            self._ativo = ativo
            if novo_de:
                self._de = novo_de  # type: ignore[assignment]
            if novo_para:
                self._para = novo_para  # type: ignore[assignment]
            de_atual, para_atual = self._de, self._para
        if idiomas_mudaram:
            self._persistir(de_atual, para_atual)
        if mudou or idiomas_mudaram:
            registrar_log(
                f"tradutor ligado: {de_atual} -> {para_atual}"
                if ativo
                else f"tradutor desligado ({de_atual} -> {para_atual})"
            )
        return {
            "ok": True,
            "mensagem": _msg_ligado(de_atual, para_atual) if ativo else MSG_DESLIGADO,
            **self.estado(),
        }

    def _persistir(self, de: str, para: str) -> None:
        try:
            if not self._salvar({"de": de, "para": para}):
                logger.warning("nao consegui salvar os idiomas do tradutor")
        except Exception:  # noqa: BLE001 - salvar nunca derruba o botao
            logger.warning("falha ao salvar os idiomas do tradutor", exc_info=True)


def _salvar_padrao(idiomas: dict[str, str]) -> bool:
    from jarvis.ui import preferencias

    return preferencias.atualizar(
        {
            preferencias.CHAVE_TRADUTOR_DE: idiomas["de"],
            preferencias.CHAVE_TRADUTOR_PARA: idiomas["para"],
        }
    )


def _carregar_padrao() -> dict[str, Any]:
    from jarvis.ui import preferencias

    dados = preferencias.carregar()
    return {
        "de": dados.get(preferencias.CHAVE_TRADUTOR_DE),
        "para": dados.get(preferencias.CHAVE_TRADUTOR_PARA),
    }


# Estado unico do app (janela e sessao olham para o mesmo objeto).
ESTADO = GerenciadorTradutor()


def alternar(ativo: bool, de: str = "", para: str = "") -> dict[str, Any]:
    """Liga/desliga o Modo Tradutor do app (atalho para ``ESTADO.alternar``)."""
    return ESTADO.alternar(ativo, de, para)


def estado() -> dict[str, Any]:
    """Resumo do Modo Tradutor do app (atalho para ``ESTADO.estado``)."""
    return ESTADO.estado()
