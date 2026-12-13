"""Controle do PC: digitar, abrir programa e digitar, atalhos, mouse e rolagem.

Tudo em lista fechada e atras da permissao "apps" (desligada por padrao):
- programas para ``abrir_e_digitar``: so os de ``PROGRAMAS`` (nada de caminho/terminal);
- atalhos de ``pressionar_teclas``: so os de ``ATALHOS`` (sem Alt+F4, Win+L etc.);
- digitar usa colagem (area de transferencia, restaurando o que estava la) para
  acentos funcionarem, com digitação tecla a tecla como reserva.

O "como" falar com o sistema mora em ``os_integration/entrada.py`` (Windows:
ctypes puro; Linux: xdotool no X11). Sem xdotool (ou no Wayland puro) as
ferramentas respondem com uma frase amigavel explicando e nao quebram nada.
"""

from __future__ import annotations

import logging
import re
import time
import unicodedata
import webbrowser
from collections.abc import Callable, Iterable
from typing import Any, Protocol

from jarvis.os_integration import entrada as entrada_windows
from jarvis.os_integration import windows
from jarvis.tools.app_tools import BROWSERS
from jarvis.tools.util_tools import Clipboard, _ClipboardLinux, _ClipboardWindows

logger = logging.getLogger(__name__)

ONLY_WINDOWS = (
    "Senhor, para controlar o teclado e o mouse no Linux instale o xdotool "
    "e use uma sessao X11 (no Wayland o sistema nao deixa)."
)
MAX_TEXTO = 5000
_ESPERA_JANELA_S = 0.25
_TENTATIVAS_JANELA = 24  # ~6 segundos esperando o programa abrir

# nome falado -> (comando para abrir ou None p/ navegador padrao, processos da
# janela, clicar no centro para garantir o cursor, apertar Ctrl+L antes de digitar)
PROGRAMAS: dict[str, tuple[str | None, tuple[str, ...], bool, bool]] = {
    "bloco de notas": ("notepad.exe", ("notepad.exe",), True, False),
    "notepad": ("notepad.exe", ("notepad.exe",), True, False),
    "wordpad": ("write.exe", ("wordpad.exe",), True, False),
    "calculadora": ("calc.exe", ("calculatorapp.exe", "calc.exe"), False, False),
    "navegador": (None, tuple(sorted(BROWSERS)), False, True),
    "chrome": ("chrome", ("chrome.exe",), False, True),
    "edge": ("msedge", ("msedge.exe",), False, True),
    "firefox": ("firefox", ("firefox.exe",), False, True),
}
# Linux: nome falado -> (candidatos de comando, processos, clicar centro, Ctrl+L)
PROGRAMAS_LINUX: dict[str, tuple[tuple[str, ...], tuple[str, ...], bool, bool]] = {
    "bloco de notas": (
        ("gedit", "gnome-text-editor", "kate", "mousepad", "xed"),
        ("gedit", "gnome-text-editor", "kate", "mousepad", "xed"),
        True,
        False,
    ),
    "notepad": (
        ("gedit", "gnome-text-editor", "kate", "mousepad", "xed"),
        ("gedit", "gnome-text-editor", "kate", "mousepad", "xed"),
        True,
        False,
    ),
    "wordpad": (("libreoffice",), ("soffice.bin", "libreoffice"), True, False),
    "calculadora": (
        ("gnome-calculator", "kcalc", "galculator"),
        ("gnome-calculator", "kcalc", "galculator"),
        False,
        False,
    ),
    "navegador": ((), ("chrome", "chromium", "firefox", "brave", "msedge"), False, True),
    "chrome": (
        ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"),
        ("chrome", "chromium"),
        False,
        True,
    ),
    "edge": (("microsoft-edge", "microsoft-edge-stable"), ("msedge",), False, True),
    "firefox": (("firefox",), ("firefox",), False, True),
}
# Programas conhecidos onde digitar nao faz sentido do jeito simples.
SEM_DIGITAR = {"paint", "explorador de arquivos", "explorador"}

# Codigos VK das teclas usadas nos atalhos.
_VK = {
    "ctrl": 0x11,
    "alt": 0x12,
    "shift": 0x10,
    "win": 0x5B,
    "enter": 0x0D,
    "esc": 0x1B,
    "tab": 0x09,
    "espaco": 0x20,
    "backspace": 0x08,
    "delete": 0x2E,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pagedown": 0x22,
    "esquerda": 0x25,
    "cima": 0x26,
    "direita": 0x27,
    "baixo": 0x28,
}
_VK.update({letra: ord(letra.upper()) for letra in "abcdefghijklmnopqrstuvwxyz"})
_VK.update({f"f{n}": 0x70 + n - 1 for n in range(1, 13)})

# Atalhos permitidos (lista fechada): teclas simples uteis + combinacoes seguras.
ATALHOS: frozenset[str] = frozenset(
    {
        "enter",
        "esc",
        "tab",
        "espaco",
        "backspace",
        "delete",
        "home",
        "end",
        "pageup",
        "pagedown",
        "esquerda",
        "cima",
        "direita",
        "baixo",
        "ctrl+a",
        "ctrl+c",
        "ctrl+v",
        "ctrl+x",
        "ctrl+z",
        "ctrl+y",
        "ctrl+s",
        "ctrl+f",
        "ctrl+n",
        "ctrl+o",
        "ctrl+p",
        "ctrl+t",
        "ctrl+w",
        "ctrl+enter",
        "shift+tab",
        "alt+tab",
        "win+d",
        "win+e",
    }
)
_ALIASES_TECLA = {
    "control": "ctrl",
    "windows": "win",
    "escape": "esc",
    "space": "espaco",
    "return": "enter",
    "del": "delete",
    "pgup": "pageup",
    "pgdn": "pagedown",
    "left": "esquerda",
    "up": "cima",
    "right": "direita",
    "down": "baixo",
}

_POSICOES: dict[str, tuple[float, float]] = {
    "centro": (0.5, 0.5),
    "canto superior esquerdo": (0.02, 0.02),
    "canto superior direito": (0.98, 0.02),
    "canto inferior esquerdo": (0.02, 0.98),
    "canto inferior direito": (0.98, 0.98),
    "topo": (0.5, 0.02),
    "baixo": (0.5, 0.98),
    "esquerda": (0.02, 0.5),
    "direita": (0.98, 0.5),
}


def _normalizar(texto: object) -> str:
    bruto = unicodedata.normalize("NFKD", str(texto or ""))
    sem_acento = "".join(c for c in bruto if not unicodedata.combining(c))
    return " ".join(sem_acento.lower().split())


def normalizar_atalho(atalho: object) -> str | None:
    """Normaliza "Control + S" -> "ctrl+s"; None se nao estiver na lista fechada."""
    partes = [p.strip() for p in _normalizar(atalho).replace(" ", "").split("+") if p.strip()]
    partes = [_ALIASES_TECLA.get(p, p) for p in partes]
    junto = "+".join(partes)
    return junto if junto in ATALHOS else None


class Entrada(Protocol):
    """Camada de teclado/mouse injetavel (testes usam um objeto falso)."""

    def pressionar_teclas(self, vks: Iterable[int]) -> bool:
        """Aperta as teclas juntas e solta."""
        ...

    def digitar_unicode(self, texto: str) -> bool:
        """Digita o texto caractere a caractere."""
        ...

    def tamanho_tela(self) -> tuple[int, int] | None:
        """(largura, altura) da tela, ou None."""
        ...

    def mover_mouse(self, x: int, y: int) -> bool:
        """Move o ponteiro para (x, y) em pixels."""
        ...

    def clicar(self, botao: str = "esquerdo", duplo: bool = False) -> bool:
        """Clica onde o ponteiro esta."""
        ...

    def rolar(self, delta: int) -> bool:
        """Rola a rodinha (positivo sobe, negativo desce)."""
        ...

    def focar_janela(self, processos: Iterable[str], clicar_centro: bool = False) -> bool:
        """Traz a janela de um dos processos para a frente."""
        ...


class _EntradaWindows:
    """Entrada de verdade: delega para ``os_integration.entrada`` (ctypes)."""

    pressionar_teclas = staticmethod(entrada_windows.pressionar_teclas)
    digitar_unicode = staticmethod(entrada_windows.digitar_unicode)
    tamanho_tela = staticmethod(entrada_windows.tamanho_tela)
    mover_mouse = staticmethod(entrada_windows.mover_mouse)
    clicar = staticmethod(entrada_windows.clicar)
    rolar = staticmethod(entrada_windows.rolar)
    focar_janela = staticmethod(entrada_windows.focar_janela)


class ControleTools:
    """Digitar, atalhos, mouse e rolagem no PC (permissao "apps", lista fechada)."""

    TOOL_NAMES: tuple[str, ...] = (
        "digitar_texto",
        "abrir_e_digitar",
        "pressionar_teclas",
        "clicar_mouse",
        "mover_mouse",
        "rolar_pagina",
    )

    def __init__(
        self,
        entrada: Entrada | None = None,
        clipboard: Clipboard | None = None,
        abrir: Callable[[Any], Any] | None = None,
        dormir: Callable[[float], None] | None = None,
        eh_windows: bool | None = None,
        eh_linux: bool | None = None,
    ) -> None:
        """Cria as ferramentas de controle.

        Args:
            entrada: camada de teclado/mouse (testes); None usa a do Windows.
            clipboard: area de transferencia (testes); None usa a do Windows.
            abrir: como abrir programa/site (testes); None usa o shell/navegador.
            dormir: espera entre tentativas (testes nao esperam de verdade).
            eh_windows: forca a plataforma (testes); None detecta.
        """
        self._entrada: Entrada = entrada if entrada is not None else _EntradaWindows()
        self._clipboard = clipboard
        self._abrir = abrir
        self._dormir = dormir if dormir is not None else time.sleep
        self._eh_windows = windows.IS_WINDOWS if eh_windows is None else eh_windows
        self._eh_linux = windows.IS_LINUX if eh_linux is None else eh_linux

    # ------------------------------------------------------------- internos
    def _clip(self) -> Clipboard | None:
        if self._clipboard is not None:
            return self._clipboard
        if self._eh_windows:
            return _ClipboardWindows()
        return _ClipboardLinux() if self._eh_linux else None

    @property
    def _suportado(self) -> bool:
        return self._eh_windows or self._eh_linux

    def _validar_texto(self, texto: object) -> str | None:
        """Texto pronto para digitar, ou None (vazio/grande demais)."""
        valor = str(texto or "")
        if not valor.strip() or len(valor) > MAX_TEXTO:
            return None
        return valor

    def _colar(self, texto: str) -> bool:
        """Cola o texto (Ctrl+V) restaurando a area de transferencia anterior."""
        clip = self._clip()
        if clip is None:
            return False
        anterior = clip.ler()
        if not clip.copiar(texto):
            return False
        ok = self._entrada.pressionar_teclas((_VK["ctrl"], _VK["v"]))
        self._dormir(0.25)  # da tempo do programa ler a area de transferencia
        if anterior != texto:
            clip.copiar(anterior)
        return ok

    def _digitar(self, texto: str) -> bool:
        """Colagem primeiro (acentos perfeitos); reserva: tecla a tecla."""
        if self._colar(texto):
            return True
        logger.info("colagem falhou; digitando tecla a tecla")
        return self._entrada.digitar_unicode(texto)

    def _abrir_programa(self, comando: str | None) -> bool:
        try:
            if self._abrir is not None:
                self._abrir(comando)
            elif comando is None:
                webbrowser.open("about:blank")
            else:
                windows.open_with_shell(comando)
        except (OSError, NotImplementedError):
            logger.warning("nao consegui abrir %s", comando, exc_info=True)
            return False
        return True

    # ---------------------------------------------------------- ferramentas
    def digitar_texto(self, texto: str) -> str:
        """Digita um texto na janela que estiver em foco, como se o senhor digitasse.

        Use quando pedirem "digita isso pra mim" com o programa ja aberto. Para
        abrir um programa e ja digitar nele, use abrir_e_digitar.

        Args:
            texto: o texto exato para digitar (com acentos, pode ter quebras de linha).
        """
        if not self._suportado:
            return ONLY_WINDOWS
        valor = self._validar_texto(texto)
        if valor is None:
            return "Senhor, me diga o texto para digitar (ate 5000 caracteres)."
        if not self._digitar(valor):
            return "Senhor, nao consegui digitar agora. Clique na janela e peca de novo."
        return "Pronto, senhor, digitei o texto na janela em foco."

    def abrir_e_digitar(self, programa: str, texto: str) -> str:
        """Abre um programa conhecido e digita um texto nele (ex.: bloco de notas).

        Programas: bloco de notas, wordpad, calculadora e navegador (chrome, edge,
        firefox). No navegador, digita na barra de endereco. Nao aperta Enter sozinho.

        Args:
            programa: nome do programa, ex.: "bloco de notas".
            texto: o texto exato para digitar nele.
        """
        if not self._suportado:
            return ONLY_WINDOWS
        nome = _normalizar(programa)
        if nome in SEM_DIGITAR:
            return (
                f"Senhor, no {programa} eu nao consigo digitar direito. "
                "Posso abrir o bloco de notas e digitar la, se quiser."
            )
        valor = self._validar_texto(texto)
        if valor is None:
            return "Senhor, me diga o texto para digitar (ate 5000 caracteres)."
        if self._eh_linux and not self._eh_windows:
            dados_linux = PROGRAMAS_LINUX.get(nome)
            if dados_linux is None:
                opcoes = "bloco de notas, wordpad, calculadora ou navegador"
                return f"Senhor, consigo abrir e digitar nestes: {opcoes}."
            candidatos, processos, clicar_centro, ctrl_l = dados_linux
            abriu = nome == "navegador" and self._abrir_programa(None)
            if not abriu:
                import shutil

                from jarvis.os_integration import linux as linux_os

                abriu = any(shutil.which(c) and linux_os.abrir_programa([c]) for c in candidatos)
            if not abriu:
                return f"Senhor, o Linux nao conseguiu abrir o {programa} (ele esta instalado?)."
        else:
            dados = PROGRAMAS.get(nome)
            if dados is None:
                opcoes = "bloco de notas, wordpad, calculadora ou navegador"
                return f"Senhor, consigo abrir e digitar nestes: {opcoes}."
            comando, processos, clicar_centro, ctrl_l = dados
            if not self._abrir_programa(comando):
                return f"Senhor, o Windows nao conseguiu abrir o {programa}."
        # Espera a janela aparecer e traz para a frente antes de digitar.
        focou = False
        for _ in range(_TENTATIVAS_JANELA):
            self._dormir(_ESPERA_JANELA_S)
            if self._entrada.focar_janela(processos, clicar_centro=clicar_centro):
                focou = True
                break
        if not focou:
            return (
                f"Senhor, abri o {programa}, mas a janela nao apareceu para eu digitar. "
                "Clique nela e peca so para digitar o texto."
            )
        self._dormir(0.3)
        if ctrl_l:
            self._entrada.pressionar_teclas((_VK["ctrl"], _VK["l"]))
            self._dormir(0.2)
        if not self._digitar(valor):
            return f"Senhor, abri o {programa}, mas nao consegui digitar o texto."
        return f"Pronto, senhor: abri o {programa} e digitei o texto."

    def pressionar_teclas(self, atalho: str) -> str:
        """Aperta uma tecla ou atalho seguro do teclado (lista fechada).

        Exemplos: "enter", "esc", "tab", "ctrl+s" (salvar), "ctrl+c", "ctrl+v",
        "ctrl+z", "alt+tab" (trocar de janela), "win+d" (mostrar a area de trabalho).

        Args:
            atalho: a tecla ou combinacao, ex.: "ctrl+s".
        """
        if not self._suportado:
            return ONLY_WINDOWS
        normalizado = normalizar_atalho(atalho)
        if normalizado is None:
            return (
                "Senhor, esse atalho eu nao aperto. Consigo coisas como enter, esc, "
                "tab, ctrl+s, ctrl+c, ctrl+v, ctrl+z, alt+tab e win+d."
            )
        vks = tuple(_VK[parte] for parte in normalizado.split("+"))
        if not self._entrada.pressionar_teclas(vks):
            return "Senhor, nao consegui apertar as teclas agora."
        return f"Pronto, senhor, apertei {normalizado}."

    def clicar_mouse(self, botao: str = "esquerdo", duplo: bool = False) -> str:
        """Clica com o mouse onde o ponteiro estiver (use mover_mouse antes, se precisar).

        Args:
            botao: "esquerdo", "direito" ou "meio".
            duplo: True para clique duplo.
        """
        if not self._suportado:
            return ONLY_WINDOWS
        nome = _normalizar(botao) or "esquerdo"
        if nome not in ("esquerdo", "direito", "meio"):
            return "Senhor, o botao pode ser esquerdo, direito ou meio."
        if not self._entrada.clicar(nome, bool(duplo)):
            return "Senhor, nao consegui clicar agora."
        tipo = "clique duplo" if duplo else "clique"
        return f"Pronto, senhor, {tipo} com o botao {nome}."

    def mover_mouse(self, posicao: str) -> str:
        """Move o ponteiro do mouse para um lugar da tela.

        Posicoes: "centro", "canto superior esquerdo", "canto superior direito",
        "canto inferior esquerdo", "canto inferior direito", "topo", "baixo",
        "esquerda", "direita", ou porcentagens como "50,50" (x,y de 0 a 100).

        Args:
            posicao: onde deixar o ponteiro.
        """
        if not self._suportado:
            return ONLY_WINDOWS
        nome = _normalizar(posicao)
        fracao = _POSICOES.get(nome)
        if fracao is None:
            achado = re.fullmatch(r"(\d{1,3})\s*,\s*(\d{1,3})", nome)
            if achado and all(0 <= int(g) <= 100 for g in achado.groups()):
                fracao = (int(achado.group(1)) / 100, int(achado.group(2)) / 100)
        if fracao is None:
            return (
                "Senhor, diga a posicao: centro, um dos cantos, topo, baixo, "
                "esquerda, direita, ou porcentagens como 50,50."
            )
        tela = self._entrada.tamanho_tela()
        if tela is None:
            return "Senhor, nao consegui descobrir o tamanho da tela."
        x = min(max(int(tela[0] * fracao[0]), 0), tela[0] - 1)
        y = min(max(int(tela[1] * fracao[1]), 0), tela[1] - 1)
        if not self._entrada.mover_mouse(x, y):
            return "Senhor, nao consegui mover o mouse agora."
        return f"Pronto, senhor, mouse em {posicao}."

    def rolar_pagina(self, direcao: str = "baixo", quantidade: int = 3) -> str:
        """Rola a pagina ou documento em foco para cima ou para baixo.

        Args:
            direcao: "baixo" ou "cima".
            quantidade: quantos cliques da rodinha (1 a 20; padrao 3).
        """
        if not self._suportado:
            return ONLY_WINDOWS
        nome = _normalizar(direcao) or "baixo"
        if nome not in ("baixo", "cima"):
            return "Senhor, a direcao pode ser cima ou baixo."
        try:
            cliques = int(quantidade)
        except (TypeError, ValueError):
            cliques = 3
        cliques = min(max(cliques, 1), 20)
        delta = 120 * cliques if nome == "cima" else -120 * cliques
        if not self._entrada.rolar(delta):
            return "Senhor, nao consegui rolar a pagina agora."
        return f"Pronto, senhor, rolei para {nome}."
