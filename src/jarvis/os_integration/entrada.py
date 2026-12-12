"""Entrada do Windows (teclado e mouse) via ctypes/SendInput, sem dependencia nova.

Tudo que depende de ``ctypes.windll`` fica dentro das funcoes: o modulo importa no
Linux/macOS (testes) e fora do Windows cada funcao devolve False/None, nunca quebra.
Quem decide O QUE pode ser digitado/clicado e ``tools/controle_tools.py`` (lista
fechada); aqui so mora o "como" falar com o Windows.
"""

from __future__ import annotations

import logging
import struct
from collections.abc import Iterable

from jarvis.os_integration import windows

logger = logging.getLogger(__name__)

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
_VK_EXTENDIDAS = frozenset(
    {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0x5B, 0x5C}
)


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
    # Unidades UTF-16: emoji fora do plano basico viram par de surrogates, como o
    # Windows espera.
    bruto = texto.encode("utf-16-le", errors="ignore")
    unidades = struct.unpack(f"<{len(bruto) // 2}H", bruto) if bruto else ()
    eventos: list[tuple[int, tuple[int, ...]]] = []
    for unidade in unidades:
        eventos.append((_INPUT_KEYBOARD, (0, unidade, _KEYEVENTF_UNICODE)))
        eventos.append(
            (_INPUT_KEYBOARD, (0, unidade, _KEYEVENTF_UNICODE | _KEYEVENTF_KEYUP))
        )
    # Em lotes, para textos longos nao virarem um SendInput gigante de uma vez.
    for inicio in range(0, len(eventos), 200):
        if not _enviar(eventos[inicio : inicio + 200]):
            return False
    return True


def tamanho_tela() -> tuple[int, int] | None:
    """(largura, altura) da tela principal em pixels; None fora do Windows."""
    if not windows.IS_WINDOWS:
        return None
    import ctypes

    user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    largura = int(user32.GetSystemMetrics(_SM_CXSCREEN))
    altura = int(user32.GetSystemMetrics(_SM_CYSCREEN))
    return (largura, altura) if largura > 0 and altura > 0 else None


def mover_mouse(x: int, y: int) -> bool:
    """Move o ponteiro para (x, y) em pixels da tela."""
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
    # mouseData e DWORD: o delta negativo vai em complemento de dois.
    return _enviar([(_INPUT_MOUSE, (0, 0, delta & 0xFFFFFFFF, _MOUSEEVENTF_WHEEL))])


def focar_janela(processos: Iterable[str], clicar_centro: bool = False) -> bool:
    """Traz para a frente a janela de um dos processos e (opcional) clica no centro dela.

    Returns:
        True se achou a janela e pediu o foco; False fora do Windows ou sem janela.
    """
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
