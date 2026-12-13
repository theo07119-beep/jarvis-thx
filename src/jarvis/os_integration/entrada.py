"""Entrada de teclado e mouse: Windows via ctypes/SendInput, Linux via xdotool.

Tudo que depende de ``ctypes.windll`` fica dentro das funcoes: o modulo importa no
Linux/macOS (testes) e fora do Windows/Linux cada funcao devolve False/None.
No Linux usa o ``xdotool`` (sessao X11; no Wayland puro ele nao alcanca as
janelas dos outros programas e as funcoes devolvem False, sem quebrar).
Quem decide O QUE pode ser digitado/clicado e ``tools/controle_tools.py`` (lista
fechada); aqui so mora o "como" falar com o sistema.
"""

from __future__ import annotations

import logging
import shutil
import struct
import subprocess
from collections.abc import Iterable

from jarvis.os_integration import windows

logger = logging.getLogger(__name__)

# --------------------------------------------------------------------- Linux
# Codigo VK (Windows) -> nome de tecla do xdotool (keysym X11).
_VK_PARA_XDOTOOL: dict[int, str] = {
    0x11: "ctrl",
    0x12: "alt",
    0x10: "shift",
    0x5B: "Super_L",
    0x5C: "Super_R",
    0x0D: "Return",
    0x1B: "Escape",
    0x09: "Tab",
    0x20: "space",
    0x08: "BackSpace",
    0x2E: "Delete",
    0x24: "Home",
    0x23: "End",
    0x21: "Prior",
    0x22: "Next",
    0x25: "Left",
    0x26: "Up",
    0x27: "Right",
    0x28: "Down",
}
_VK_PARA_XDOTOOL.update({ord(letra): letra.lower() for letra in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"})
_VK_PARA_XDOTOOL.update({0x70 + n - 1: f"F{n}" for n in range(1, 13)})


def _xdotool(*argumentos: str, entrada: str | None = None) -> bool:
    """Roda o xdotool (sem shell). False sem xdotool/X11 ou em falha."""
    if shutil.which("xdotool") is None:
        logger.info("xdotool nao encontrado: controle de teclado/mouse indisponivel")
        return False
    try:
        resultado = subprocess.run(  # noqa: S603 - xdotool com argumentos nossos
            ["xdotool", *argumentos],
            input=entrada,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        logger.warning("xdotool falhou", exc_info=True)
        return False
    return resultado.returncode == 0


def _pressionar_linux(vks: list[int]) -> bool:
    nomes = [_VK_PARA_XDOTOOL.get(vk) for vk in vks]
    if any(nome is None for nome in nomes):
        return False
    return _xdotool("key", "--", "+".join(n for n in nomes if n))


def _tamanho_tela_linux() -> tuple[int, int] | None:
    if shutil.which("xdotool") is None:
        return None
    try:
        saida = subprocess.run(  # noqa: S603
            ["xdotool", "getdisplaygeometry"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        ).stdout.split()
        largura, altura = int(saida[0]), int(saida[1])
    except (OSError, subprocess.TimeoutExpired, ValueError, IndexError):
        return None
    return (largura, altura) if largura > 0 and altura > 0 else None


# Flags da API Win32 (SendInput / ShowWindow / GetSystemMetrics).
_INPUT_MOUSE = 0
_INPUT_KEYBOARD = 1
_KEYEVENTF_EXTENDEDKEY = 0x0001
_KEYEVENTF_KEYUP = 0x0002
_KEYEVENTF_UNICODE = 0x0004
_MOUSEEVENTF_LEFTDOWN = 0x0002
_MOUSEEVENTF_LEFTUP = 0x0004
_MOUSEEVENTF_RIGHTDOWN = 0x0008
_MOUSEEVENTF_RIGHTUP = 0x0010
_MOUSEEVENTF_MIDDLEDOWN = 0x0020
_MOUSEEVENTF_MIDDLEUP = 0x0040
_MOUSEEVENTF_WHEEL = 0x0800
_SW_RESTORE = 9
_SM_CXSCREEN = 0
_SM_CYSCREEN = 1
# Teclas que precisam da flag "extended" para o Windows entender direito.
_VK_EXTENDIDAS = frozenset({0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0x5B, 0x5C})


def _enviar(eventos: list[tuple[int, tuple[int, ...]]]) -> bool:
    """Manda uma lista de eventos (tipo, campos) pelo SendInput. True se todos foram."""
    if not windows.IS_WINDOWS or not eventos:
        return False
    import ctypes
    from ctypes import wintypes

    class MouseInput(ctypes.Structure):
        _fields_ = [
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ctypes.c_size_t),
        ]

    class KeybdInput(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ctypes.c_size_t),
        ]

    class _Uniao(ctypes.Union):
        _fields_ = [("mi", MouseInput), ("ki", KeybdInput)]

    class Input(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _Uniao)]

    entradas = (Input * len(eventos))()
    for i, (tipo, campos) in enumerate(eventos):
        entradas[i].type = tipo
        if tipo == _INPUT_KEYBOARD:
            vk, scan, flags = campos
            entradas[i].u.ki = KeybdInput(vk, scan, flags, 0, 0)
        else:
            dx, dy, dados, flags = campos
            entradas[i].u.mi = MouseInput(dx, dy, dados, flags, 0, 0)
    user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    enviados = user32.SendInput(len(eventos), entradas, ctypes.sizeof(Input))
    if enviados != len(eventos):
        logger.warning("SendInput mandou %s de %s eventos", enviados, len(eventos))
        return False
    return True


def pressionar_teclas(vks: Iterable[int]) -> bool:
    """Aperta as teclas (codigos VK) juntas e solta na ordem inversa (ex.: Ctrl+V)."""
    codigos = [int(vk) for vk in vks]
    if not codigos:
        return False
    if windows.IS_LINUX:
        return _pressionar_linux(codigos)
    eventos: list[tuple[int, tuple[int, ...]]] = []
    for vk in codigos:
        flags = _KEYEVENTF_EXTENDEDKEY if vk in _VK_EXTENDIDAS else 0
        eventos.append((_INPUT_KEYBOARD, (vk, 0, flags)))
    for vk in reversed(codigos):
        flags = _KEYEVENTF_KEYUP | (_KEYEVENTF_EXTENDEDKEY if vk in _VK_EXTENDIDAS else 0)
        eventos.append((_INPUT_KEYBOARD, (vk, 0, flags)))
    return _enviar(eventos)


def digitar_unicode(texto: str) -> bool:
    """Digita o texto caractere a caractere (KEYEVENTF_UNICODE: acentos e emoji ok)."""
    if not texto:
        return False
    if windows.IS_LINUX:
        # --file - le o texto do stdin: acentos e emoji sem passar pelo shell.
        return _xdotool("type", "--delay", "12", "--file", "-", entrada=texto)
    # Unidades UTF-16: emoji fora do plano basico viram par de surrogates, como o
    # Windows espera.
    bruto = texto.encode("utf-16-le", errors="ignore")
    unidades = struct.unpack(f"<{len(bruto) // 2}H", bruto) if bruto else ()
    eventos: list[tuple[int, tuple[int, ...]]] = []
    for unidade in unidades:
        eventos.append((_INPUT_KEYBOARD, (0, unidade, _KEYEVENTF_UNICODE)))
        eventos.append((_INPUT_KEYBOARD, (0, unidade, _KEYEVENTF_UNICODE | _KEYEVENTF_KEYUP)))
    # Em lotes, para textos longos nao virarem um SendInput gigante de uma vez.
    for inicio in range(0, len(eventos), 200):
        if not _enviar(eventos[inicio : inicio + 200]):
            return False
    return True


def tamanho_tela() -> tuple[int, int] | None:
    """(largura, altura) da tela principal em pixels; None sem como medir."""
    if windows.IS_LINUX:
        return _tamanho_tela_linux()
    if not windows.IS_WINDOWS:
        return None
    import ctypes

    user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    largura = int(user32.GetSystemMetrics(_SM_CXSCREEN))
    altura = int(user32.GetSystemMetrics(_SM_CYSCREEN))
    return (largura, altura) if largura > 0 and altura > 0 else None


def mover_mouse(x: int, y: int) -> bool:
    """Move o ponteiro para (x, y) em pixels da tela."""
    if windows.IS_LINUX:
        return _xdotool("mousemove", "--", str(int(x)), str(int(y)))
    if not windows.IS_WINDOWS:
        return False
    import ctypes

    return bool(ctypes.windll.user32.SetCursorPos(int(x), int(y)))  # type: ignore[attr-defined]


_BOTOES = {
    "esquerdo": (_MOUSEEVENTF_LEFTDOWN, _MOUSEEVENTF_LEFTUP),
    "direito": (_MOUSEEVENTF_RIGHTDOWN, _MOUSEEVENTF_RIGHTUP),
    "meio": (_MOUSEEVENTF_MIDDLEDOWN, _MOUSEEVENTF_MIDDLEUP),
}


def clicar(botao: str = "esquerdo", duplo: bool = False) -> bool:
    """Clica onde o ponteiro esta (botao esquerdo/direito/meio; duplo = clique duplo)."""
    par = _BOTOES.get(botao)
    if par is None:
        return False
    if windows.IS_LINUX:
        numero = {"esquerdo": "1", "meio": "2", "direito": "3"}[botao]
        if duplo:
            return _xdotool("click", "--repeat", "2", "--delay", "120", numero)
        return _xdotool("click", numero)
    down, up = par
    eventos: list[tuple[int, tuple[int, ...]]] = [
        (_INPUT_MOUSE, (0, 0, 0, down)),
        (_INPUT_MOUSE, (0, 0, 0, up)),
    ]
    if duplo:
        eventos = eventos * 2
    return _enviar(eventos)


def rolar(delta: int) -> bool:
    """Rola a rodinha do mouse: delta positivo sobe, negativo desce (120 = 1 clique)."""
    if not delta:
        return False
    if windows.IS_LINUX:
        cliques = max(1, round(abs(delta) / 120))
        botao = "4" if delta > 0 else "5"  # rodinha do X11: 4 sobe, 5 desce
        return _xdotool("click", "--repeat", str(cliques), "--delay", "40", botao)
    # mouseData e DWORD: o delta negativo vai em complemento de dois.
    return _enviar([(_INPUT_MOUSE, (0, 0, delta & 0xFFFFFFFF, _MOUSEEVENTF_WHEEL))])


def focar_janela(processos: Iterable[str], clicar_centro: bool = False) -> bool:
    """Traz para a frente a janela de um dos processos e (opcional) clica no centro dela.

    Returns:
        True se achou a janela e pediu o foco; False fora do Windows ou sem janela.
    """
    if windows.IS_LINUX:
        # Sem wmctrl nao da para focar por processo; o programa recem-aberto
        # normalmente ja nasce em foco, entao o clique no centro e opcional.
        alvos_linux = {str(p).lower().removesuffix(".exe") for p in processos}
        janela_linux = next(
            (w for w in windows.list_windows() if w.process.lower() in alvos_linux), None
        )
        if janela_linux is None:
            return False
        if shutil.which("wmctrl") is not None:
            try:
                subprocess.run(  # noqa: S603
                    ["wmctrl", "-i", "-a", hex(janela_linux.hwnd)],
                    capture_output=True,
                    timeout=10,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired):
                logger.debug("wmctrl nao focou a janela", exc_info=True)
        return True
    if not windows.IS_WINDOWS:
        return False
    import ctypes
    from ctypes import wintypes

    alvos = {str(p).lower() for p in processos}
    janela = next((w for w in windows.list_windows() if w.process.lower() in alvos), None)
    if janela is None:
        return False
    user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    if user32.IsIconic(janela.hwnd):
        user32.ShowWindow(janela.hwnd, _SW_RESTORE)
    user32.SetForegroundWindow(janela.hwnd)
    if clicar_centro:
        rect = wintypes.RECT()
        if user32.GetWindowRect(janela.hwnd, ctypes.byref(rect)):
            mover_mouse((rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2)
            clicar("esquerdo")
    logger.info("foco pedido para %s (%s)", janela.process, janela.title[:40])
    return True
