"""Ferramentas de aparelhos: câmeras, microfones, alto-falantes e rede local.

Lista o que o computador enxerga (câmeras via pygrabber, áudio via pyaudio —
imports tardios e protegidos: fora do Windows ou sem as bibliotecas, diz o que
conseguiu ver) e mexe nos aparelhos cadastrados na engrenagem > Conexões:
ligar um PC pelo Wake-on-LAN e abrir a página de um aparelho da rede.
"""

from __future__ import annotations

import logging
import socket
import unicodedata
import webbrowser
from collections.abc import Callable
from pathlib import Path
from typing import Any

from jarvis import integracoes

logger = logging.getLogger(__name__)

NOME_MAX = 60
MSG_SEM_APARELHOS = (
    "Nenhum aparelho cadastrado ainda. Cadastre na engrenagem, aba Conexões: "
    "o nome do aparelho e o MAC (para ligar o PC) ou o endereço dele na rede "
    "(para abrir a página dele)."
)


def _normalizar(texto: object) -> str:
    bruto = unicodedata.normalize("NFKD", str(texto or ""))
    sem_acento = "".join(c for c in bruto if not unicodedata.combining(c))
    return " ".join(sem_acento.lower().split())


def _cameras_padrao() -> list[str]:
    import sys

    if sys.platform.startswith("linux"):
        from jarvis.camera import listar_cameras_linux

        return listar_cameras_linux()
    from pygrabber.dshow_graph import FilterGraph

    return [str(nome) for nome in FilterGraph().get_input_devices() or []]


def _audio_padrao() -> tuple[list[str], list[str]]:
    import pyaudio

    audio = pyaudio.PyAudio()
    try:
        microfones: list[str] = []
        alto_falantes: list[str] = []
        for indice in range(audio.get_device_count()):
            info = audio.get_device_info_by_index(indice)
            nome = str(info.get("name") or "").strip()
            if not nome:
                continue
            if int(info.get("maxInputChannels") or 0) > 0 and nome not in microfones:
                microfones.append(nome)
            if int(info.get("maxOutputChannels") or 0) > 0 and nome not in alto_falantes:
                alto_falantes.append(nome)
        return microfones, alto_falantes
    finally:
        audio.terminate()


def _enviar_udp_padrao(pacote: bytes) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as soquete:
        soquete.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        soquete.sendto(pacote, ("255.255.255.255", 9))


def pacote_wake_on_lan(mac: str) -> bytes | None:
    """Pacote mágico do Wake-on-LAN (102 bytes) ou None se o MAC for inválido."""
    limpo = integracoes.mac_valido(mac)
    if limpo is None:
        return None
    endereco = bytes.fromhex(limpo.replace(":", ""))
    return b"\xff" * 6 + endereco * 16


class AparelhosTools:
    """Aparelhos do computador e da rede local cadastrados pelo senhor."""

    TOOL_NAMES: tuple[str, ...] = (
        "listar_aparelhos",
        "ligar_pc",
        "abrir_aparelho",
    )

    def __init__(
        self,
        settings: Any = None,
        pasta: Path | None = None,
        abrir: Callable[[str], object] | None = None,
        enviar_udp: Callable[[bytes], object] | None = None,
        listar_audio: Callable[[], tuple[list[str], list[str]]] | None = None,
        listar_cameras: Callable[[], list[str]] | None = None,
    ) -> None:
        """Cria as ferramentas de aparelhos.

        Args:
            settings: configurações do Vértice (usa ``camera_indice``); pode ser None.
            pasta: pasta de dados com o ``integracoes.json``; None usa a do usuário.
            abrir: abre uma URL no navegador (injetável em testes).
            enviar_udp: envia o pacote Wake-on-LAN (injetável em testes).
            listar_audio: devolve (microfones, alto-falantes); injetável em testes.
            listar_cameras: devolve os nomes das câmeras; injetável em testes.
        """
        self._settings = settings
        self._pasta = pasta
        self._abrir = abrir or webbrowser.open
        self._enviar_udp = enviar_udp or _enviar_udp_padrao
        self._listar_audio = listar_audio or _audio_padrao
        self._listar_cameras = listar_cameras or _cameras_padrao

    def _aparelhos(self) -> dict[str, dict[str, str]]:
        return integracoes.carregar(self._pasta)["aparelhos"]

    def _achar(self, nome: str) -> tuple[str | None, str | None]:
        """(nome cadastrado, mensagem de erro) — aceita parte única do nome."""
        aparelhos = self._aparelhos()
        if not aparelhos:
            return None, MSG_SEM_APARELHOS
        pedido = _normalizar(str(nome)[:NOME_MAX])
        por_norma = {_normalizar(cadastrado): cadastrado for cadastrado in aparelhos}
        if pedido in por_norma:
            return por_norma[pedido], None
        parciais = [
            original
            for norma, original in por_norma.items()
            if pedido and (pedido in norma or norma in pedido)
        ]
        if len(parciais) == 1:
            return parciais[0], None
        if len(parciais) > 1:
            return None, (
                "Mais de um aparelho combina com isso: "
                + "; ".join(sorted(parciais))
                + ". Qual deles?"
            )
        return None, (
            f'Não achei um aparelho chamado "{str(nome).strip()[:NOME_MAX]}". '
            "Cadastrados: " + "; ".join(sorted(aparelhos)) + "."
        )

    def listar_aparelhos(self) -> str:
        """Lista câmeras, microfones, alto-falantes e aparelhos cadastrados."""
        partes: list[str] = []
        try:
            cameras = [str(nome) for nome in self._listar_cameras() or []]
        except Exception:  # noqa: BLE001 - sem pygrabber/Windows: segue sem câmeras
            logger.warning("não consegui listar as câmeras", exc_info=True)
            cameras = []
            partes.append("Câmeras: não consegui ver neste computador")
        if cameras:
            indice = getattr(self._settings, "camera_indice", None)
            rotulos = [
                f"{nome} (selecionada)" if posicao == indice else nome
                for posicao, nome in enumerate(cameras)
            ]
            partes.append("Câmeras: " + "; ".join(rotulos))
        elif not partes:
            partes.append("Câmeras: nenhuma encontrada")
        try:
            microfones, alto_falantes = self._listar_audio()
        except Exception:  # noqa: BLE001 - sem pyaudio: segue sem áudio
            logger.warning("não consegui listar o áudio", exc_info=True)
            microfones, alto_falantes = [], []
            partes.append("Microfones e alto-falantes: não consegui ver neste computador")
        if microfones:
            partes.append("Microfones: " + "; ".join(str(n) for n in microfones))
        if alto_falantes:
            partes.append("Alto-falantes: " + "; ".join(str(n) for n in alto_falantes))
        cadastrados = self._aparelhos()
        if cadastrados:
            descricoes = []
            for nome in sorted(cadastrados):
                info = cadastrados[nome]
                extras = [
                    rotulo
                    for rotulo, valor in (
                        ("liga pelo Wake-on-LAN", info.get("mac")),
                        ("tem página na rede", info.get("url")),
                    )
                    if valor
                ]
                descricoes.append(nome + (f" ({', '.join(extras)})" if extras else ""))
            partes.append("Aparelhos cadastrados: " + "; ".join(descricoes))
        else:
            partes.append("Aparelhos cadastrados: nenhum (cadastre na engrenagem, aba Conexões)")
        return ". ".join(partes) + "."

    def ligar_pc(self, nome: str) -> str:
        """Liga um PC cadastrado pelo Wake-on-LAN (sinal pela rede local).

        Args:
            nome: nome do aparelho cadastrado, ex.: "pc do quarto".
        """
        achado, erro = self._achar(nome)
        if achado is None:
            return erro or MSG_SEM_APARELHOS
        pacote = pacote_wake_on_lan(self._aparelhos()[achado].get("mac", ""))
        if pacote is None:
            return (
                f'O aparelho "{achado}" não tem um MAC válido cadastrado. '
                "Confira o MAC dele na engrenagem, aba Conexões."
            )
        try:
            self._enviar_udp(pacote)
        except Exception:  # noqa: BLE001 - rede local indisponível
            logger.warning("falha ao enviar o Wake-on-LAN", exc_info=True)
            return (
                "Não consegui mandar o sinal de ligar pela rede. Confira se "
                "este computador está na mesma rede do aparelho."
            )
        logger.info("Wake-on-LAN enviado para: %s", achado)
        return (
            f'Mandei o sinal para ligar o "{achado}". Ele só acorda se o '
            "Wake-on-LAN estiver ligado na BIOS e na placa de rede dele, e "
            "se estiver ligado na tomada e no cabo de rede."
        )

    def abrir_aparelho(self, nome: str) -> str:
        """Abre no navegador a página de um aparelho cadastrado da rede.

        Args:
            nome: nome do aparelho cadastrado, ex.: "roteador".
        """
        achado, erro = self._achar(nome)
        if achado is None:
            return erro or MSG_SEM_APARELHOS
        url = self._aparelhos()[achado].get("url", "")
        if not url:
            return (
                f'O aparelho "{achado}" não tem endereço cadastrado. '
                "Adicione o endereço dele na engrenagem, aba Conexões."
            )
        try:
            self._abrir(url)
        except Exception:  # noqa: BLE001 - navegador indisponível
            logger.warning("falha ao abrir a página do aparelho", exc_info=True)
            return f'Não consegui abrir a página do "{achado}" no navegador.'
        logger.info("página do aparelho aberta: %s", achado)
        return f'Abri a página do aparelho "{achado}" no navegador.'
