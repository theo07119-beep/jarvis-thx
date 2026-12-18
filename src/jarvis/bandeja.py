"""Icone do Vértice na bandeja do sistema (perto do relogio).

A bandeja e o sinal de que o Vértice esta de prontidao: janela escondida, ouvindo
duas palmas (se a funcao estiver ligada). Menu do icone: "Abrir Vértice",
"Acordar com duas palmas" (liga/desliga) e "Sair de verdade".

Usa o ``pystray`` (gratis; Windows e Linux) com o icone do proprio Vértice
(``ui/jarvis.ico``). A importacao e tardia e protegida: sem pystray/Pillow ou
sem suporte a bandeja no ambiente (alguns Linux/Wayland), ``iniciar()`` devolve
False e o resto do Vértice funciona igual (sem bandeja, fechar a janela fecha
o programa, como sempre foi).
"""

from __future__ import annotations

import logging
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from jarvis.palmas import registrar_log

logger = logging.getLogger(__name__)

TITULO = "Vértice — de prontidão (duas palmas para acordar)"
TITULO_SEM_PALMAS = "Vértice"


def _imagem_icone(caminho: Path | None) -> Any:
    """Imagem do icone para a bandeja: o jarvis.ico, ou um circulo desenhado."""
    from PIL import Image, ImageDraw

    if caminho is not None and caminho.exists():
        try:
            with Image.open(caminho) as imagem:
                return imagem.convert("RGBA").resize((64, 64))
        except Exception:  # noqa: BLE001 - icone quebrado nao impede a bandeja
            logger.warning("nao consegui ler o icone %s", caminho, exc_info=True)
    imagem = Image.new("RGBA", (64, 64), (3, 6, 5, 255))
    desenho = ImageDraw.Draw(imagem)
    desenho.ellipse((8, 8, 56, 56), outline=(0, 229, 255, 255), width=5)
    desenho.ellipse((24, 24, 40, 40), fill=(0, 255, 170, 255))
    return imagem


class Bandeja:
    """Icone na bandeja com menu. Os cliques chamam as funcoes recebidas.

    As funcoes podem ser chamadas da thread da bandeja: quem recebe cuida de
    ser seguro entre threads (o ``Prontidao`` e).
    """

    def __init__(
        self,
        *,
        ao_abrir: Callable[[], None],
        ao_alternar_palmas: Callable[[bool], None],
        ao_sair: Callable[[], None],
        palmas_ligado: Callable[[], bool],
        icone: Path | None = None,
        fabrica_icone: Callable[..., Any] | None = None,
    ) -> None:
        self._ao_abrir = ao_abrir
        self._ao_alternar_palmas = ao_alternar_palmas
        self._ao_sair = ao_sair
        self._palmas_ligado = palmas_ligado
        self._icone_caminho = icone
        self._fabrica = fabrica_icone  # testes passam um pystray falso
        self._icone: Any = None
        self.motivo_falha = ""  # por que a bandeja nao subiu (tela + palmas.log)

    @property
    def ativa(self) -> bool:
        return self._icone is not None

    def iniciar(self) -> bool:
        """Mostra o icone na bandeja. False se nao deu (sem pystray/Windows).

        Confirma que o icone ficou VISIVEL de verdade: antes, qualquer falha
        aqui era engolida em silencio, o X fechava o programa e a pessoa nao
        tinha como saber o motivo. Agora o motivo fica em ``motivo_falha`` e
        no ``palmas.log``.
        """
        if self._icone is not None:
            return True
        try:
            icone = self._criar()
            icone.run_detached()
            # O pystray mostra o icone na thread dele; espera ele aparecer.
            for _ in range(40):
                if getattr(icone, "visible", True):
                    break
                time.sleep(0.05)
            if not getattr(icone, "visible", True):
                raise RuntimeError("o icone da bandeja nao apareceu")
        except Exception as erro:  # noqa: BLE001 - sem bandeja o Vértice continua normal
            self.motivo_falha = f"{type(erro).__name__}: {erro}"
            logger.warning("bandeja indisponivel neste computador", exc_info=True)
            registrar_log(f"bandeja NAO subiu: {self.motivo_falha}")
            try:
                icone.stop()  # type: ignore[possibly-undefined]
            except Exception:  # noqa: BLE001
                pass
            return False
        self._icone = icone
        self.motivo_falha = ""
        logger.info("icone na bandeja do sistema")
        registrar_log("bandeja criada e visivel")
        return True

    def parar(self) -> None:
        """Tira o icone da bandeja (ao sair de verdade)."""
        icone, self._icone = self._icone, None
        if icone is not None:
            try:
                icone.stop()
            except Exception:  # noqa: BLE001
                logger.debug("falha ao tirar o icone da bandeja", exc_info=True)

    def atualizar(self) -> None:
        """Atualiza o titulo e o marcado do menu (palmas ligado/desligado)."""
        icone = self._icone
        if icone is None:
            return
        try:
            icone.title = TITULO if self._palmas_ligado() else TITULO_SEM_PALMAS
            icone.update_menu()
        except Exception:  # noqa: BLE001
            logger.debug("falha ao atualizar a bandeja", exc_info=True)

    # ------------------------------------------------------------------ interno
    def _criar(self) -> Any:
        if self._fabrica is not None:
            return self._fabrica(self)
        if sys.platform != "win32" and not sys.platform.startswith("linux"):
            raise RuntimeError("bandeja so no Windows e no Linux")
        import pystray

        menu = pystray.Menu(
            pystray.MenuItem("Abrir Vértice", lambda *_: self._seguro(self._ao_abrir), default=True),
            pystray.MenuItem(
                "Acordar com duas palmas",
                lambda *_: self._seguro(
                    lambda: self._ao_alternar_palmas(not self._palmas_ligado())
                ),
                checked=lambda _item: self._palmas_ligado(),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Sair de verdade", lambda *_: self._seguro(self._ao_sair)),
        )
        titulo = TITULO if self._palmas_ligado() else TITULO_SEM_PALMAS
        return pystray.Icon("jarvis", _imagem_icone(self._icone_caminho), titulo, menu)

    @staticmethod
    def _seguro(acao: Callable[[], None]) -> None:
        try:
            acao()
        except Exception:  # noqa: BLE001 - clique na bandeja nunca derruba o Vértice
            logger.warning("falha numa acao da bandeja", exc_info=True)
