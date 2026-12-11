"""Prontidao: bandeja do Windows + acordar com duas palmas.

Coordena janela, assistente de voz, escuta de palmas e icone da bandeja:

- com "Acordar com duas palmas" LIGADO, fechar a janela (X) esconde o Jarvis na
  bandeja: o assistente de voz PARA (nada e enviado ao Google escondido) e so a
  escuta local de palmas fica ouvindo. Duas palmas (ou "Abrir Jarvis" no menu da
  bandeja) mostram a janela e iniciam a sessao de voz, sem clicar em nada;
- com a funcao DESLIGADA, fechar a janela fecha o programa, como sempre;
- "Sair de verdade" na bandeja encerra tudo;
- aberto com ``--bandeja`` (inicializacao com o Windows), ja comeca escondido.

Tudo aqui e seguro entre threads: os cliques da bandeja e o aviso das palmas
chegam de outras threads. As pecas (janela, controlador, escuta, bandeja) sao
injetaveis para os testes usarem falsas, sem Windows nem microfone de verdade.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from jarvis import palmas as modulo_palmas
from jarvis.ui import preferencias

if TYPE_CHECKING:
    from jarvis.config import Settings

logger = logging.getLogger(__name__)


class Janela(Protocol):
    """O que a prontidao precisa da janela do orb."""

    @property
    def oculta(self) -> bool: ...

    def esconder(self) -> None: ...

    def mostrar(self) -> None: ...

    def fechar(self) -> None: ...


class ControladorVoz(Protocol):
    """O que a prontidao precisa do controlador do assistente."""

    def iniciar(self) -> bool: ...

    def parar(self, espera_s: float = ...) -> bool: ...


class Escuta(Protocol):
    """O que a prontidao precisa da escuta de palmas."""

    @property
    def ativo(self) -> bool: ...

    def iniciar(self) -> bool: ...

    def parar(self) -> bool: ...


class IconeBandeja(Protocol):
    """O que a prontidao precisa do icone da bandeja."""

    @property
    def ativa(self) -> bool: ...

    def iniciar(self) -> bool: ...

    def parar(self) -> None: ...

    def atualizar(self) -> None: ...


class Prontidao:
    """Estado de prontidao do Jarvis (bandeja + palmas)."""

    def __init__(
        self,
        *,
        janela: Janela,
        controlador: ControladorVoz,
        carregar_settings: Callable[[], Settings],
        icone_caminho: Path | None = None,
        fabrica_escuta: Callable[[Callable[[], None], str], Escuta] | None = None,
        fabrica_bandeja: Callable[..., IconeBandeja] | None = None,
        salvar_palmas: Callable[[bool], bool] | None = None,
    ) -> None:
        self._janela = janela
        self._controlador = controlador
        self._carregar = carregar_settings
        self._icone_caminho = icone_caminho
        self._fabrica_escuta = fabrica_escuta or (
            lambda ao_acordar, sensibilidade: modulo_palmas.EscutaPalmas(
                ao_acordar, sensibilidade=sensibilidade
            )
        )
        self._fabrica_bandeja = fabrica_bandeja
        self._salvar_palmas = salvar_palmas or (
            lambda ligado: preferencias.atualizar({preferencias.CHAVE_PALMAS: ligado})
        )
        self._trava = threading.RLock()
        self._escuta: Escuta | None = None
        self._bandeja: IconeBandeja | None = None
        self._saindo = False
        self._comecou = False

    # ------------------------------------------------------------- estado
    def palmas_ligado(self) -> bool:
        """A preferencia atual (lida na hora: menu da bandeja e engrenagem concordam)."""
        try:
            return bool(self._carregar().palmas)
        except Exception:  # noqa: BLE001 - sem configuracao legivel, desligado
            logger.debug("nao consegui ler a preferencia de palmas", exc_info=True)
            return False

    def _sensibilidade(self) -> str:
        try:
            valor = self._carregar().palmas_sensibilidade
        except Exception:  # noqa: BLE001
            return modulo_palmas.SENSIBILIDADE_PADRAO
        return (
            valor
            if modulo_palmas.sensibilidade_valida(valor)
            else (modulo_palmas.SENSIBILIDADE_PADRAO)
        )

    # ------------------------------------------------------------- ciclo de vida
    def comecar(self, *, escondido: bool) -> None:
        """Arranque do modo orb: visivel inicia a voz; escondido fica de prontidao."""
        with self._trava:
            self._comecou = True
            if escondido:
                self._garantir_bandeja()
                if self._bandeja is None or not self._bandeja.ativa:
                    # Sem bandeja nao ha como voltar: melhor abrir a janela.
                    logger.warning("sem bandeja: abrindo a janela em vez de esconder")
                    self._janela.mostrar()
                    self._controlador.iniciar()
                    return
                self._janela.esconder()
                self._iniciar_escuta()
                logger.info("Jarvis escondido na bandeja, de prontidao")
                return
            if self.palmas_ligado():
                self._garantir_bandeja()
            self._controlador.iniciar()

    def parar_tudo(self) -> None:
        """Encerra escuta e bandeja (a janela ja fechou ou vai fechar)."""
        with self._trava:
            self._parar_escuta()
            if self._bandeja is not None:
                self._bandeja.parar()
                self._bandeja = None

    # ------------------------------------------------------------- janela
    def ao_fechar_janela(self) -> bool:
        """Clique no X: True fecha o programa; False esconde na bandeja.

        So esconde com as palmas ligadas E com bandeja de verdade (sem icone, a
        pessoa ficaria sem jeito de voltar). Escondido, o assistente para: nada
        de microfone para o Google sem a janela aberta.
        """
        with self._trava:
            if self._saindo or not self.palmas_ligado():
                return True
            self._garantir_bandeja()
            if self._bandeja is None or not self._bandeja.ativa:
                return True
            self._janela.esconder()
            self._controlador.parar()
            self._iniciar_escuta()
            logger.info("janela escondida na bandeja; duas palmas para acordar")
            return False

    def abrir(self) -> None:
        """Mostra a janela e inicia a voz (menu da bandeja, palmas, outro clique no icone)."""
        with self._trava:
            if self._saindo:
                return
            self._parar_escuta()
            self._janela.mostrar()
            self._controlador.iniciar()

    def sair(self) -> None:
        """Sair de verdade: para tudo e fecha a janela (o programa encerra)."""
        with self._trava:
            self._saindo = True
            self.parar_tudo()
            self._controlador.parar()
            self._janela.fechar()

    # ------------------------------------------------------------- palmas
    def alternar_palmas(self, ligado: bool) -> None:
        """Liga/desliga pelo menu da bandeja (salva a preferencia e aplica na hora)."""
        with self._trava:
            if not self._salvar_palmas(ligado):
                logger.warning("nao consegui salvar a preferencia de palmas")
            self._aplicar_palmas(ligado)

    def config_mudou(self) -> None:
        """A engrenagem salvou preferencias: aplica palmas/sensibilidade na hora."""
        with self._trava:
            if not self._comecou or self._saindo:
                return
            self._aplicar_palmas(self.palmas_ligado(), reiniciar_escuta=True)

    def _aplicar_palmas(self, ligado: bool, *, reiniciar_escuta: bool = False) -> None:
        if ligado:
            self._garantir_bandeja()
            if self._janela.oculta:
                if reiniciar_escuta:
                    self._parar_escuta()  # sensibilidade nova vale ja
                self._iniciar_escuta()
        else:
            self._parar_escuta()
            if self._janela.oculta:
                # Sem palmas nao faz sentido ficar escondido: volta para a tela.
                self._janela.mostrar()
                self._controlador.iniciar()
            if self._bandeja is not None:
                self._bandeja.parar()
                self._bandeja = None
        if self._bandeja is not None:
            self._bandeja.atualizar()

    # ------------------------------------------------------------- pecas
    def _garantir_bandeja(self) -> None:
        if self._bandeja is not None and self._bandeja.ativa:
            self._bandeja.atualizar()
            return
        bandeja = self._criar_bandeja()
        if bandeja.iniciar():
            self._bandeja = bandeja
        else:
            self._bandeja = None

    def _criar_bandeja(self) -> IconeBandeja:
        if self._fabrica_bandeja is not None:
            return self._fabrica_bandeja(
                ao_abrir=self.abrir,
                ao_alternar_palmas=self.alternar_palmas,
                ao_sair=self.sair,
                palmas_ligado=self.palmas_ligado,
            )
        from jarvis.bandeja import Bandeja

        return Bandeja(
            ao_abrir=self.abrir,
            ao_alternar_palmas=self.alternar_palmas,
            ao_sair=self.sair,
            palmas_ligado=self.palmas_ligado,
            icone=self._icone_caminho,
        )

    def _iniciar_escuta(self) -> None:
        if not self.palmas_ligado():
            return
        if self._escuta is not None and self._escuta.ativo:
            return
        escuta = self._fabrica_escuta(self.abrir, self._sensibilidade())
        if escuta.iniciar():
            self._escuta = escuta
        else:
            self._escuta = None
            logger.warning("escuta de palmas nao comecou (microfone?)")

    def _parar_escuta(self) -> None:
        escuta, self._escuta = self._escuta, None
        if escuta is not None:
            escuta.parar()
