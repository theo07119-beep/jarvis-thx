"""Funcoes leves (0.31.0): midia/volume, otimizar PC, modo foco, energia e compras.

Ideias gerais do que assistentes de IA costumam oferecer (controle de musica
e volume, "otimiza meu PC" num comando so, nao perturbe, desligar com
confirmacao, lista de compras) -- implementacao original, pensada para PC
fraco: nada roda em segundo plano, nada fica vigiando, cada acao e uma
chamada curta e acaba. Sem copiar identidade, texto ou codigo de ninguem.

Regras de sempre: lista fechada (provider + TOOL_NAMES + EXIGENCIAS), erro
vira frase simples. ``energia_pc`` NUNCA desliga/reinicia/suspende sem a
confirmacao explicita do senhor (``confirmado=True`` so depois do "sim"
dele) e o desligamento tem atraso cancelavel. ``otimizar_pc`` so limpa as
pastas temporarias ja conhecidas e LISTA os programas pesados: nunca fecha
nem mata processo nenhum.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
import sys
import time
import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import Any

from jarvis import dados, foco

logger = logging.getLogger(__name__)

ARQUIVO_COMPRAS = "compras.json"
COMPRAS_MAX = 200
ITEM_MAX = 80
ATRASO_MAX_S = 3600


def _norm(texto: object) -> str:
    bruto = unicodedata.normalize("NFKD", str(texto or ""))
    sem = "".join(c for c in bruto if not unicodedata.combining(c))
    return " ".join(sem.lower().replace("_", " ").split())


# --------------------------------------------------------------- midia/volume
# Acao canonica -> (tecla virtual do Windows, comando Linux, frase de pronto)
_MIDIA: dict[str, tuple[int, tuple[str, ...], str]] = {
    "pausar": (0xB3, ("playerctl", "play-pause"),
               "Pausado, senhor. É só pedir para tocar de novo."),
    "tocar": (0xB3, ("playerctl", "play-pause"), "Tocando, senhor."),
    "proxima": (0xB0, ("playerctl", "next"), "Próxima faixa, senhor."),
    "anterior": (0xB1, ("playerctl", "previous"), "Faixa anterior, senhor."),
    "volume mais": (0xAF, ("pactl", "set-sink-volume", "@DEFAULT_SINK@", "+5%"),
                    "Volume aumentado, senhor."),
    "volume menos": (0xAE, ("pactl", "set-sink-volume", "@DEFAULT_SINK@", "-5%"),
                     "Volume diminuído, senhor."),
    "mudo": (0xAD, ("pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"),
             "Pronto, senhor, alternei o mudo do computador."),
}
_ALIASES_MIDIA = {
    "pausa": "pausar", "pause": "pausar", "parar musica": "pausar", "para a musica": "pausar",
    "pausa a musica": "pausar", "pausar a musica": "pausar", "pausar musica": "pausar",
    "play": "tocar", "continuar": "tocar", "continua": "tocar", "retomar": "tocar",
    "toca a musica": "tocar", "tocar musica": "tocar", "continua a musica": "tocar",
    "proxima musica": "proxima", "proxima faixa": "proxima", "pular": "proxima", "pula": "proxima",
    "musica anterior": "anterior", "faixa anterior": "anterior", "voltar musica": "anterior",
    "aumentar volume": "volume mais", "aumenta o volume": "volume mais",
    "mais volume": "volume mais", "diminuir volume": "volume menos",
    "diminui o volume": "volume menos", "menos volume": "volume menos",
    "silenciar": "mudo", "tirar o mudo": "mudo", "desmutar": "mudo",
}
_TECLAS_LINUX = {
    "pausar": "XF86AudioPlay", "tocar": "XF86AudioPlay", "proxima": "XF86AudioNext",
    "anterior": "XF86AudioPrev", "volume mais": "XF86AudioRaiseVolume",
    "volume menos": "XF86AudioLowerVolume", "mudo": "XF86AudioMute",
}


def _midia_real(acao: str) -> bool:
    """Aperta a tecla de midia/volume do sistema (lista fechada, sem shell)."""
    vk, comando_linux, _frase = _MIDIA[acao]
    try:
        if sys.platform.startswith("win"):
            import ctypes

            ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
            ctypes.windll.user32.keybd_event(vk, 0, 2, 0)  # solta a tecla
            return True
        if sys.platform.startswith("linux"):
            for comando in (list(comando_linux), ["xdotool", "key", _TECLAS_LINUX[acao]]):
                if shutil.which(comando[0]):
                    feito = subprocess.run(  # noqa: S603 - comando fixo da lista fechada
                        comando, capture_output=True, timeout=3, check=False
                    )
                    if feito.returncode == 0:
                        return True
            return False
    except Exception:  # noqa: BLE001 - midia e acessorio, nunca quebra a ferramenta
        logger.warning("controle de midia falhou", exc_info=True)
    return False


# ------------------------------------------------------------------- energia
_ALIASES_ENERGIA = {
    "desligar": "desligar", "desliga": "desligar", "desligar pc": "desligar",
    "desligar computador": "desligar", "reiniciar": "reiniciar", "reinicia": "reiniciar",
    "suspender": "suspender", "suspende": "suspender", "dormir": "suspender",
    "cancelar": "cancelar", "cancelar desligamento": "cancelar", "cancela": "cancelar",
}


def _energia_real(acao: str, atraso_s: int) -> bool:
    """Executa desligar/reiniciar/suspender/cancelar (comandos fixos, sem shell)."""
    try:
        if sys.platform.startswith("win"):
            if acao == "suspender":
                import ctypes

                return bool(ctypes.windll.powrprof.SetSuspendState(0, 1, 0))
            exe = shutil.which("shutdown") or r"C:\Windows\System32\shutdown.exe"
            args = {
                "desligar": [exe, "/s", "/t", str(atraso_s)],
                "reiniciar": [exe, "/r", "/t", str(atraso_s)],
                "cancelar": [exe, "/a"],
            }[acao]
        elif sys.platform.startswith("linux"):
            if acao == "cancelar":
                args = ["shutdown", "-c"]
            elif atraso_s > 60 and acao in ("desligar", "reiniciar"):
                args = ["shutdown", "-h" if acao == "desligar" else "-r", f"+{atraso_s // 60}"]
            else:
                args = ["systemctl", {"desligar": "poweroff", "reiniciar": "reboot",
                                       "suspender": "suspend"}[acao]]
            if not shutil.which(args[0]):
                return False
        else:
            return False
        feito = subprocess.run(args, capture_output=True, timeout=10, check=False)  # noqa: S603
        return feito.returncode == 0
    except Exception:  # noqa: BLE001 - energia nunca quebra a ferramenta
        logger.warning("acao de energia falhou", exc_info=True)
    return False


class LevesTools:
    """Midia, otimizar, foco, energia e compras: 5 funcoes leves (0.31.0)."""

    TOOL_NAMES: tuple[str, ...] = (
        "controle_midia",
        "otimizar_pc",
        "modo_foco",
        "energia_pc",
        "lista_de_compras",
    )

    def __init__(
        self,
        pasta: Path | None = None,
        *,
        midia: Callable[[str], bool] | None = None,
        energia: Callable[[str, int], bool] | None = None,
        saude: Callable[[], str] | None = None,
        limpar: Callable[[], str] | None = None,
        pesados: Callable[[], str] | None = None,
        agora: Callable[[], float] | None = None,
    ) -> None:
        """Cria as ferramentas leves (executores injetaveis para testes).

        Args:
            pasta: pasta de dados (foco/compras); None usa a do usuario.
            midia: executa a acao de midia canonica; None usa a tecla do sistema.
            energia: executa (acao, atraso_s); None usa o comando do sistema.
            saude/limpar/pesados: as ferramentas ja existentes de saude do PC,
                limpar temporarios e programas pesados (o registro injeta).
            agora: relogio em segundos (testes); None usa o real.
        """
        self._pasta = pasta
        self._midia = midia or _midia_real
        self._energia = energia or _energia_real
        self._saude = saude
        self._limpar = limpar
        self._pesados = pesados
        self._agora = agora or time.time

    # ------------------------------------------------------------- midia
    def controle_midia(self, acao: str) -> str:
        """Controla a musica e o volume do computador, sem abrir programa nenhum.

        Args:
            acao: "pausar", "tocar", "proxima", "anterior", "volume mais",
                "volume menos" ou "mudo".
        """
        chave = _norm(acao)
        canonica = chave if chave in _MIDIA else _ALIASES_MIDIA.get(chave)
        if canonica is None:
            return (
                "Senhor, consigo pausar e tocar a música, passar ou voltar a faixa, "
                "aumentar e diminuir o volume e deixar mudo. Qual dessas?"
            )
        if self._midia(canonica):
            return _MIDIA[canonica][2]
        return "Senhor, não consegui controlar a música agora. Pode ser que nada esteja tocando."

    # ------------------------------------------------------------- otimizar
    def otimizar_pc(self) -> str:
        """Deixa o PC mais leve num comando so: limpa temporarios e confere a saude.

        Limpa so as pastas temporarias conhecidas (nunca documentos) e lista
        os programas que mais usam memoria -- sem fechar nem matar nada. Use
        quando o senhor disser que o PC esta lento ou pedir para otimizar.
        """
        if self._limpar is None or self._saude is None:
            return "Senhor, a otimização não está disponível nesta instalação."
        partes = [str(self._limpar()).strip(), str(self._saude()).strip()]
        if self._pesados is not None:
            pesados = str(self._pesados()).strip()
            if pesados and "não consegui" not in pesados:
                partes.append(pesados)
        return " ".join(p for p in partes if p)[:900]

    # ------------------------------------------------------------- foco
    def modo_foco(self, acao: str = "ligar", minutos: float = 25) -> str:
        """Liga/desliga o modo foco (nao perturbe) por alguns minutos.

        Com o foco ligado, apitos de lembrete e compromisso ficam em silencio
        e o Vértice nao puxa assunto sozinho; timer e pomodoro continuam
        apitando. Acaba sozinho quando o tempo vence.

        Args:
            acao: "ligar", "desligar" ou "status".
            minutos: por quantos minutos (padrao 25, maximo 480).
        """
        pedido = _norm(acao)
        if pedido in ("desligar", "desliga", "desativar", "sair"):
            foco.desligar(self._pasta)
            return "Modo foco desligado, senhor. Avisos liberados de novo."
        if pedido in ("status", "ver", "como esta", ""):
            faltam = foco.restante_minutos(self._pasta, self._agora())
            if faltam:
                return f"Modo foco ligado, senhor: faltam {faltam} minutos de silêncio."
            return "Modo foco desligado, senhor."
        if pedido in ("ligar", "liga", "ativar", "nao perturbe", "foco"):
            valor = foco.ligar(minutos, self._pasta, self._agora())
            return (
                f"Modo foco ligado por {valor} minutos, senhor. Lembretes ficam em "
                "silêncio e eu não puxo assunto; timer e pomodoro continuam apitando."
            )
        return "Senhor, diga 'liga o modo foco', 'desliga o modo foco' ou pergunte como ele está."

    # ------------------------------------------------------------- energia
    def energia_pc(self, acao: str, minutos: float = 1, confirmado: bool = False) -> str:
        """Desliga, reinicia ou suspende o computador -- SO depois da confirmacao.

        REGRA: na primeira chamada use confirmado=False: eu devolvo a pergunta
        e NADA acontece. So chame de novo com confirmado=True depois que o
        senhor responder "sim" claramente. "cancelar" desfaz um desligamento
        agendado e nao precisa de confirmacao.

        Args:
            acao: "desligar", "reiniciar", "suspender" ou "cancelar".
            minutos: atraso antes de desligar/reiniciar (padrao 1, da tempo de
                cancelar; suspender e na hora).
            confirmado: True somente apos o "sim" explicito do senhor.
        """
        canonica = _ALIASES_ENERGIA.get(_norm(acao))
        if canonica is None:
            return "Senhor, consigo desligar, reiniciar, suspender ou cancelar um desligamento."
        if canonica == "cancelar":
            if self._energia("cancelar", 0):
                return "Desligamento cancelado, senhor. O computador continua ligado."
            return "Senhor, não havia desligamento agendado para cancelar."
        try:
            atraso = int(float(minutos) * 60)
        except (TypeError, ValueError):
            atraso = 60
        atraso = max(0, min(atraso, ATRASO_MAX_S))
        verbo = canonica  # desligar/reiniciar/suspender ja e o verbo
        if confirmado is not True:
            quando = "agora" if canonica == "suspender" or atraso == 0 else (
                f"em {atraso // 60} minuto(s), com tempo de cancelar"
            )
            return (
                f"Senhor, só confirmando: posso {verbo} o computador {quando}? "
                "Salve o que estiver aberto e responda 'sim' para eu fazer."
            )
        if not self._energia(canonica, atraso):
            return f"Senhor, não consegui {verbo} o computador agora."
        if canonica == "suspender":
            return "Suspendendo o computador, senhor. Até já."
        if atraso == 0:
            return f"Pronto, senhor: o computador vai {verbo} agora."
        return (
            f"Pronto, senhor: o computador vai {verbo} em {atraso // 60} minuto(s). "
            "Se mudar de ideia, é só pedir para cancelar o desligamento."
        )

    # ------------------------------------------------------------- compras
    def _compras(self) -> list[dict[str, Any]]:
        bruto = dados.ler(ARQUIVO_COMPRAS, [], self._pasta)
        if not isinstance(bruto, list):
            return []
        itens: list[dict[str, Any]] = []
        for entrada in bruto[:COMPRAS_MAX]:
            if isinstance(entrada, dict) and str(entrada.get("item") or "").strip():
                itens.append({
                    "item": str(entrada["item"]).strip()[:ITEM_MAX],
                    "comprado": entrada.get("comprado") is True,
                })
        return itens

    def lista_de_compras(self, acao: str = "listar", item: str = "") -> str:
        """Lista de compras guardada no computador: adicionar, listar, marcar e tirar.

        Args:
            acao: "adicionar", "listar", "marcar" (ja comprou), "remover" ou
                "limpar" (tira os ja comprados).
            item: nome do item, ex.: "leite". Vazio so para listar/limpar.
        """
        pedido = _norm(acao)
        nome = " ".join(str(item or "").split())[:ITEM_MAX].strip()
        itens = self._compras()
        if pedido in ("adicionar", "adiciona", "anotar", "colocar", "por"):
            if not nome:
                return "O que devo colocar na lista de compras, senhor?"
            if any(_norm(i["item"]) == _norm(nome) and not i["comprado"] for i in itens):
                return f"{nome} já está na lista de compras, senhor."
            if len(itens) >= COMPRAS_MAX:
                return "Senhor, a lista de compras está cheia. Marque ou tire alguns itens."
            itens.append({"item": nome, "comprado": False})
            dados.gravar(ARQUIVO_COMPRAS, itens, self._pasta)
            return f"Anotado, senhor: {nome} entrou na lista de compras."
        if pedido in ("marcar", "comprei", "comprado", "tirar da lista"):
            for entrada in itens:
                if _norm(entrada["item"]) == _norm(nome) and not entrada["comprado"]:
                    entrada["comprado"] = True
                    dados.gravar(ARQUIVO_COMPRAS, itens, self._pasta)
                    return f"Marcado como comprado, senhor: {entrada['item']}."
            return f"Senhor, não achei {nome or 'esse item'} pendente na lista de compras."
        if pedido in ("remover", "apagar", "excluir"):
            restantes = [i for i in itens if _norm(i["item"]) != _norm(nome)]
            if len(restantes) == len(itens):
                return f"Senhor, não achei {nome or 'esse item'} na lista de compras."
            dados.gravar(ARQUIVO_COMPRAS, restantes, self._pasta)
            return f"Tirei {nome} da lista de compras, senhor."
        if pedido in ("limpar", "limpar comprados"):
            restantes = [i for i in itens if not i["comprado"]]
            dados.gravar(ARQUIVO_COMPRAS, restantes, self._pasta)
            return f"Lista arrumada, senhor: restam {len(restantes)} itens para comprar."
        pendentes = [i["item"] for i in itens if not i["comprado"]]
        if not pendentes:
            return "A lista de compras está vazia, senhor. Nada para comprar."
        return (
            f"Lista de compras, senhor ({len(pendentes)} itens): "
            + ", ".join(pendentes[:30]) + "."
        )
