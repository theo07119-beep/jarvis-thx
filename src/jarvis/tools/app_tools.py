"""Ferramentas de aplicativos: listar, abrir e fechar apps (Windows e Linux).

Abrir: so os apps conhecidos (``APPS``/``APPS_LINUX``) ou atalhos do menu pelo
nome que aparece nele (``.lnk`` do Menu Iniciar no Windows; ``.desktop`` de
``/usr/share/applications`` e ``~/.local/share/applications`` no Linux).
Nunca um executavel por caminho, nunca shell, e nunca ferramentas de sistema
perigosas (``BLOCKED_PROGRAMS``/``BLOCKED_PROGRAMS_LINUX``), mesmo com atalho.

Fechar: nome com pelo menos 3 letras, casado por palavra inteira; fechar a forca so um
programa por vez; processos do sistema e do proprio Vértice nunca.
"""

from __future__ import annotations

import logging
import os
import re
import shlex
import shutil
import struct
import webbrowser
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

from jarvis.os_integration import linux as linux_os
from jarvis.os_integration import windows
from jarvis.tools.security import PROTECTED_PROCESSES, normalize

logger = logging.getLogger(__name__)

# nome falado -> (comando para abrir, processos que representam o app)
APPS: dict[str, tuple[str | None, tuple[str, ...]]] = {
    "calculadora": ("calc.exe", ("calculatorapp.exe", "calc.exe")),
    "bloco de notas": ("notepad.exe", ("notepad.exe",)),
    "paint": ("mspaint.exe", ("mspaint.exe",)),
    "explorador de arquivos": ("explorer.exe", ()),
    "navegador": (None, ("chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe")),
    "chrome": ("chrome", ("chrome.exe",)),
    "edge": ("msedge", ("msedge.exe",)),
    "word": ("winword", ("winword.exe",)),
    "excel": ("excel", ("excel.exe",)),
    "powerpoint": ("powerpnt", ("powerpnt.exe",)),
    "vs code": ("code", ("code.exe",)),
    "spotify": ("spotify", ("spotify.exe",)),
    "whatsapp": ("whatsapp:", ("whatsapp.exe", "whatsapp.root.exe")),
}
APP_NAMES: tuple[str, ...] = tuple(APPS)

BROWSERS: frozenset[str] = frozenset(
    {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe"}
)

# Linux: nome falado -> (candidatos de comando, processos da janela).
# O primeiro candidato instalado (shutil.which) e o que abre.
APPS_LINUX: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "calculadora": (
        ("gnome-calculator", "kcalc", "galculator", "qalculate-gtk"),
        ("gnome-calculator", "kcalc", "galculator"),
    ),
    "bloco de notas": (
        ("gedit", "gnome-text-editor", "kate", "mousepad", "xed"),
        ("gedit", "gnome-text-editor", "kate", "mousepad", "xed"),
    ),
    "paint": (("gimp", "kolourpaint", "drawing"), ("gimp", "kolourpaint", "drawing")),
    "explorador de arquivos": (
        ("nautilus", "dolphin", "thunar", "nemo", "pcmanfm"),
        ("nautilus", "dolphin", "thunar", "nemo", "pcmanfm"),
    ),
    "navegador": ((), ("chrome", "chromium", "firefox", "brave", "opera", "msedge")),
    "chrome": (
        ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"),
        ("chrome", "chromium"),
    ),
    "edge": (("microsoft-edge", "microsoft-edge-stable"), ("msedge",)),
    "firefox": (("firefox",), ("firefox",)),
    "word": (("libreoffice",), ("soffice.bin", "libreoffice")),
    "excel": (("libreoffice",), ("soffice.bin", "libreoffice")),
    "powerpoint": (("libreoffice",), ("soffice.bin", "libreoffice")),
    "vs code": (("code",), ("code",)),
    "spotify": (("spotify",), ("spotify",)),
    "whatsapp": ((), ()),  # sem app oficial: abre o WhatsApp Web no navegador
}
# Argumentos fixos por app conhecido (nunca vem da IA).
_ARGS_LINUX: dict[str, tuple[str, ...]] = {
    "word": ("--writer",),
    "excel": ("--calc",),
    "powerpoint": ("--impress",),
}
BROWSERS_LINUX: frozenset[str] = frozenset(
    {"chrome", "chromium", "firefox", "brave", "opera", "msedge"}
)
# Programas que o Vértice nunca abre no Linux (terminal, shell, privilegio...).
BLOCKED_PROGRAMS_LINUX: frozenset[str] = frozenset(
    {
        "bash",
        "sh",
        "zsh",
        "fish",
        "dash",
        "sudo",
        "su",
        "pkexec",
        "doas",
        "gnome-terminal",
        "konsole",
        "xfce4-terminal",
        "xterm",
        "tilix",
        "alacritty",
        "kitty",
        "wezterm",
        "terminator",
        "st",
        "foot",
        "python",
        "python3",
        "perl",
        "ruby",
        "node",
        "php",
        "rm",
        "dd",
        "mkfs",
        "shutdown",
        "reboot",
        "poweroff",
        "halt",
        "systemctl",
        "service",
        "mount",
        "umount",
        "chmod",
        "chown",
        "env",
        "xargs",
        "eval",
        "exec",
        "nohup",
        "setsid",
        "dbus-launch",
    }
)

# Programas que o Vértice nunca abre (nem por nome, nem por atalho do Menu Iniciar).
BLOCKED_PROGRAMS: frozenset[str] = frozenset(
    {
        "cmd",
        "powershell",
        "powershell_ise",
        "pwsh",
        "wt",
        "windowsterminal",
        "regedit",
        "regedt32",
        "mshta",
        "wscript",
        "cscript",
        "rundll32",
        "certutil",
        "bitsadmin",
        "msiexec",
        "logoff",
        "shutdown",
        "taskkill",
        "reg",
        "schtasks",
        "sc",
        "net",
        "net1",
        "diskpart",
        "format",
        "bcdedit",
        "wmic",
        "mmc",
        "control",
        "msconfig",
        "gpedit",
        "secpol",
        "compmgmt",
        "taskschd",
        "services",
        "bash",
        "wsl",
        "python",
        "pythonw",
        "py",
        "conhost",
        "runas",
    }
)
# Nomes exibidos de atalhos que abrem um terminal ou o registro (em ingles e portugues).
BLOCKED_SHORTCUT_WORDS: tuple[str, ...] = (
    "prompt de comando",
    "command prompt",
    "terminal",
    "powershell",
    "editor do registro",
    "registry editor",
    "executar",
    "prompt",
    "uninstall",
    "uninstaller",
    "desinstalar",
)
# Pastas do Menu Iniciar com ferramentas de sistema: atalhos dali nao sao abertos.
BLOCKED_START_FOLDERS: frozenset[str] = frozenset(
    {
        "administrative tools",
        "ferramentas administrativas",
        "windows tools",
        "ferramentas do windows",
        "windows powershell",
        "system tools",
        "ferramentas do sistema",
        "windows system",
        "sistema do windows",
    }
)
# Atalho do Menu Iniciar so abre se o alvo (quando da para ler) for um .exe.
_SHORTCUT_TARGETS_OK: frozenset[str] = frozenset({".exe", ""})

MIN_NAME_CHARS = 3
START_MENU_MAX_DEPTH = 4
START_MENU_MAX_FILES = 3000

ONLY_WINDOWS = "Esta acao so funciona no Windows e no Linux."
MSG_BLOQUEADO = "Senhor, esse programa eu nao abro por seguranca."
MSG_CAMINHO = "Senhor, abro apps pelo nome do menu, nao por caminho."
MSG_NOME_CURTO = "Senhor, diga o nome do aplicativo, com pelo menos 3 letras."
MSG_FORCA_VARIOS = (
    "Senhor, isso fecharia a forca mais de um programa ({nomes}). Diga qual deles, por favor."
)
MSG_VARIOS = "Senhor, achei janelas de mais de um programa: {nomes}. Qual delas devo fechar?"


def _palavras(texto: str) -> list[str]:
    return [p for p in re.split(r"[^0-9a-z+#]+", normalize(texto)) if p]


def _contem_frase(texto: str, frase: str) -> bool:
    """True se ``frase`` aparece em ``texto`` como palavras inteiras (sem acento/caixa)."""
    alvo, palavras = _palavras(frase), _palavras(texto)
    if not alvo:
        return False
    n = len(alvo)
    return any(palavras[i : i + n] == alvo for i in range(len(palavras) - n + 1))


def _stem(nome: str) -> str:
    return normalize(PureWindowsPath(nome).stem if nome.lower().endswith(".exe") else nome)


def is_blocked_name(nome: str) -> bool:
    """True se o nome pedido/exibido e de um programa perigoso (cmd, regedit, logoff...)."""
    norm = normalize(nome).removesuffix(".exe")
    bloqueados = BLOCKED_PROGRAMS | BLOCKED_PROGRAMS_LINUX
    if norm in bloqueados:
        return True
    if any(p.removesuffix(".exe") in bloqueados for p in _palavras(nome)):
        return True
    return any(_contem_frase(nome, frase) for frase in BLOCKED_SHORTCUT_WORDS)


# ------------------------------------------------------------------ atalhos .lnk
def start_menu_folders() -> list[Path]:
    """Pastas "Programas" do Menu Iniciar do usuario e de todos os usuarios."""
    pastas: list[Path] = []
    for var in ("APPDATA", "ProgramData"):
        base = os.environ.get(var)
        if base:
            pastas.append(Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
    return pastas


@dataclass(frozen=True)
class Shortcut:
    """Um atalho .lnk do Menu Iniciar."""

    name: str
    path: Path
    folder: str


def list_shortcuts(folders: list[Path] | None = None) -> list[Shortcut]:
    """Atalhos .lnk do Menu Iniciar (sem seguir links de pasta, ate 4 niveis)."""
    atalhos: list[Shortcut] = []
    for raiz in folders if folders is not None else start_menu_folders():
        if not raiz.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(raiz, followlinks=False):
            atual = Path(dirpath)
            if len(atual.relative_to(raiz).parts) >= START_MENU_MAX_DEPTH:
                dirnames[:] = []
            for nome in filenames:
                if nome.lower().endswith(".lnk"):
                    pasta = atual.relative_to(raiz).as_posix()
                    atalhos.append(Shortcut(nome[:-4], atual / nome, pasta))
            if len(atalhos) >= START_MENU_MAX_FILES:
                return atalhos
    return atalhos


def _ler_texto(dados: bytes, pos: int, unicode: bool) -> tuple[str, int]:
    (quantos,) = struct.unpack_from("<H", dados, pos)
    pos += 2
    tamanho = quantos * (2 if unicode else 1)
    bruto = dados[pos : pos + tamanho]
    texto = bruto.decode("utf-16-le" if unicode else "cp1252", errors="replace")
    return texto, pos + tamanho


def _ler_c_string(dados: bytes, pos: int, unicode: bool) -> str:
    if unicode:
        fim = pos
        while fim + 1 < len(dados) and dados[fim : fim + 2] != b"\x00\x00":
            fim += 2
        return dados[pos:fim].decode("utf-16-le", errors="replace")
    fim = dados.find(b"\x00", pos)
    return dados[pos : fim if fim >= 0 else len(dados)].decode("cp1252", errors="replace")


@dataclass(frozen=True)
class ShortcutInfo:
    """O que um .lnk executa: caminhos (local, relativo, variavel de ambiente) e argumentos."""

    paths: tuple[str, ...]
    arguments: str


def read_shortcut(lnk: Path) -> ShortcutInfo:
    """Le um atalho .lnk (formato MS-SHLLINK) sem abrir nada.

    Pega o caminho local (LinkInfo), o caminho relativo, os argumentos e o bloco de variaveis
    de ambiente (ex.: ``%windir%\\system32\\cmd.exe``). Atalhos de apps da Loja ou
    "anunciados" (MSI) nao tem esses campos: ``paths`` volta vazio.

    Raises:
        ValueError: se o arquivo nao for um atalho valido.
    """
    dados = lnk.read_bytes()[:1_000_000]
    if len(dados) < 0x4C or struct.unpack_from("<I", dados, 0)[0] != 0x4C:
        raise ValueError("nao e um atalho .lnk")
    (flags,) = struct.unpack_from("<I", dados, 0x14)
    unicode = bool(flags & 0x80)
    pos = 0x4C
    paths: list[str] = []
    arguments = ""
    if flags & 0x01:  # HasLinkTargetIDList
        (tamanho,) = struct.unpack_from("<H", dados, pos)
        pos += 2 + tamanho
    if flags & 0x02:  # HasLinkInfo
        inicio = pos
        (info_tam, cab_tam, _info_flags, _vol, base_off) = struct.unpack_from("<5I", dados, pos)
        if base_off:
            paths.append(_ler_c_string(dados, inicio + base_off, False))
        if cab_tam >= 0x24:
            (base_uni,) = struct.unpack_from("<I", dados, inicio + 0x1C)
            if base_uni:
                paths.append(_ler_c_string(dados, inicio + base_uni, True))
        pos = inicio + info_tam
    for bit in (0x04, 0x08, 0x10, 0x20, 0x40):  # nome, relativo, pasta, argumentos, icone
        if flags & bit:
            texto, pos = _ler_texto(dados, pos, unicode)
            if bit == 0x08:
                paths.append(texto)
            elif bit == 0x20:
                arguments = texto
    while pos + 8 <= len(dados):  # ExtraData
        (tamanho, assinatura) = struct.unpack_from("<II", dados, pos)
        if tamanho < 4:
            break
        if assinatura == 0xA0000001 and tamanho >= 0x314:  # EnvironmentVariableDataBlock
            paths.append(_ler_c_string(dados, pos + 8, False))
            paths.append(_ler_c_string(dados, pos + 8 + 260, True))
        pos += tamanho
    return ShortcutInfo(tuple(p.strip().strip('"') for p in paths if p.strip()), arguments)


def shortcut_is_safe(atalho: Shortcut) -> bool:
    """True se o atalho pode ser aberto (nem pasta de sistema, nem alvo perigoso)."""
    pastas = {normalize(p) for p in atalho.folder.split("/") if p and p != "."}
    if pastas & BLOCKED_START_FOLDERS:
        return False
    if is_blocked_name(atalho.name):
        return False
    try:
        info = read_shortcut(atalho.path)
    except (OSError, ValueError, struct.error):
        logger.warning("atalho ilegivel recusado: %s", atalho.path)
        return False
    for caminho in info.paths:
        nome = PureWindowsPath(caminho).name
        if _stem(nome) in BLOCKED_PROGRAMS or is_blocked_name(PureWindowsPath(nome).stem):
            return False
        if PureWindowsPath(nome).suffix.lower() not in _SHORTCUT_TARGETS_OK:
            return False
    for token in re.split(r"[\s\"',;=]+", info.arguments):
        if token and _stem(PureWindowsPath(token).name) in BLOCKED_PROGRAMS:
            return False
    return True


def find_shortcut(nome: str, atalhos: list[Shortcut]) -> Shortcut | list[Shortcut] | None:
    """Melhor atalho para ``nome``: exato > comeca com > contem (palavras inteiras).

    Returns:
        O atalho, uma lista (empate entre programas diferentes) ou None.
    """
    chave = normalize(nome)
    exatos = [a for a in atalhos if normalize(a.name) == chave]
    if exatos:
        return exatos[0]
    comeca = [a for a in atalhos if _palavras(a.name)[: len(_palavras(chave))] == _palavras(chave)]
    contem = [a for a in atalhos if _contem_frase(a.name, chave)]
    for grupo in (comeca, contem):
        if not grupo:
            continue
        nomes = {normalize(a.name) for a in grupo}
        if len(nomes) == 1:
            return grupo[0]
        return sorted(grupo, key=lambda a: (len(a.name), a.name))[:5]
    return None


# ------------------------------------------------------------------ Linux (.desktop)
def pastas_aplicativos_linux() -> list[Path]:
    """Pastas dos atalhos do menu no Linux (sistema + usuario, XDG)."""
    pastas: list[Path] = []
    dados = os.environ.get("XDG_DATA_HOME", "").strip()
    pastas.append((Path(dados) if dados else Path.home() / ".local" / "share") / "applications")
    for base in os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":"):
        if base.strip():
            pastas.append(Path(base.strip()) / "applications")
    return pastas


@dataclass(frozen=True)
class DesktopApp:
    """Um atalho .desktop do menu do Linux."""

    name: str
    path: Path
    exec_argv: tuple[str, ...]


def ler_desktop(caminho: Path) -> DesktopApp | None:
    """Le nome e Exec de um .desktop. None se nao for app visivel/executavel.

    O Exec e dividido com shlex (sem shell) e os codigos de campo (%f, %u...)
    sao removidos. Terminal=true e recusado: o Vértice nao abre terminal.
    """
    try:
        texto = caminho.read_text(encoding="utf-8", errors="ignore")[:200_000]
    except OSError:
        return None
    nome = ""
    exec_linha = ""
    na_secao = False
    for linha in texto.splitlines():
        linha = linha.strip()
        if linha.startswith("["):
            na_secao = linha == "[Desktop Entry]"
            continue
        if not na_secao or "=" not in linha:
            continue
        chave, _, valor = linha.partition("=")
        chave, valor = chave.strip(), valor.strip()
        if chave == "Name" and not nome:
            nome = valor
        elif chave == "Exec" and not exec_linha:
            exec_linha = valor
        elif chave in ("NoDisplay", "Hidden") and valor.lower() == "true":
            return None
        elif chave == "Terminal" and valor.lower() == "true":
            return None
        elif chave == "Type" and valor != "Application":
            return None
    if not nome or not exec_linha:
        return None
    try:
        argv = shlex.split(exec_linha)
    except ValueError:
        return None
    argv = tuple(a for a in argv if not re.fullmatch(r"%[fFuUdDnNickvm]", a))
    if not argv:
        return None
    return DesktopApp(name=nome, path=caminho, exec_argv=argv)


def desktop_is_safe(app: DesktopApp) -> bool:
    """True se o .desktop pode ser aberto (programa conhecido do sistema, nao perigoso)."""
    if is_blocked_name(app.name):
        return False
    programa = Path(app.exec_argv[0]).name
    if programa.lower() in BLOCKED_PROGRAMS_LINUX or is_blocked_name(programa):
        return False
    # So programa instalado no sistema (PATH ou caminho de sistema): nunca um
    # executavel solto na pasta pessoal/baixado.
    if "/" in app.exec_argv[0]:
        caminho = Path(app.exec_argv[0])
        if not any(
            caminho.is_relative_to(base)
            for base in (Path("/usr"), Path("/opt"), Path("/snap"), Path("/var/lib/flatpak"))
        ):
            return False
        return caminho.is_file()
    return shutil.which(programa) is not None


def list_desktop_apps(pastas: list[Path] | None = None) -> list[DesktopApp]:
    """Apps do menu do Linux (primeira pasta vence, como o XDG manda)."""
    vistos: set[str] = set()
    apps: list[DesktopApp] = []
    for pasta in pastas if pastas is not None else pastas_aplicativos_linux():
        if not pasta.is_dir():
            continue
        for arquivo in sorted(pasta.glob("*.desktop")):
            if arquivo.name in vistos:
                continue
            vistos.add(arquivo.name)
            app = ler_desktop(arquivo)
            if app is not None:
                apps.append(app)
            if len(apps) >= START_MENU_MAX_FILES:
                return apps
    return apps


def find_desktop_app(nome: str, apps: list[DesktopApp]) -> DesktopApp | list[DesktopApp] | None:
    """Mesma busca do Menu Iniciar: exato > comeca com > contem (palavras inteiras)."""
    chave = normalize(nome)
    exatos = [a for a in apps if normalize(a.name) == chave]
    if exatos:
        return exatos[0]
    comeca = [a for a in apps if _palavras(a.name)[: len(_palavras(chave))] == _palavras(chave)]
    contem = [a for a in apps if _contem_frase(a.name, chave)]
    for grupo in (comeca, contem):
        if not grupo:
            continue
        nomes = {normalize(a.name) for a in grupo}
        if len(nomes) == 1:
            return grupo[0]
        return sorted(grupo, key=lambda a: (len(a.name), a.name))[:5]
    return None


class AppTools:
    """Abre e fecha aplicativos pelo nome, nunca por caminho, nunca processos do sistema."""

    TOOL_NAMES: tuple[str, ...] = ("list_open_apps", "open_app", "close_app")

    def __init__(
        self,
        start_menu: list[Path] | None = None,
        pastas_linux: list[Path] | None = None,
        eh_linux: bool | None = None,
    ) -> None:
        """Cria as ferramentas de apps.

        Args:
            start_menu: pastas do Menu Iniciar (testes); None usa as do Windows.
            pastas_linux: pastas de .desktop (testes); None usa as do XDG.
            eh_linux: forca a plataforma (testes); None detecta.
        """
        self._start_menu = start_menu
        self._pastas_linux = pastas_linux
        self._eh_linux = windows.IS_LINUX if eh_linux is None else eh_linux

    @property
    def app_names(self) -> list[str]:
        """Nomes de apps conhecidos (usados no prompt do sistema)."""
        return list(APP_NAMES)

    def _windows(self) -> list[windows.Window]:
        return windows.list_windows(PROTECTED_PROCESSES)

    def list_open_apps(self) -> str:
        """Lista os aplicativos abertos na tela (processo e titulo da janela)."""
        apps = self._windows()
        if not apps:
            return "Nao encontrei janelas abertas."
        return " | ".join(f"{w.process}: {w.title[:60]}" for w in apps[:25])

    def open_app(self, nome: str) -> str:
        """Abre um aplicativo pelo nome (ex.: calculadora, chrome, word, excel, spotify) ou
        pelo nome que aparece no Menu Iniciar do Windows.

        Args:
            nome: nome do app.
        """
        texto = str(nome).strip()
        if self._eh_linux:
            return self._open_app_linux(texto)
        if not windows.IS_WINDOWS:
            return ONLY_WINDOWS
        key = normalize(texto)
        if any(sep in texto for sep in ("\\", "/", ":")):
            logger.warning("abertura por caminho recusada: %s", texto)
            return MSG_CAMINHO
        key = key.removesuffix(".exe").strip()
        if is_blocked_name(key):
            logger.warning("app bloqueado recusado: %s", texto)
            return MSG_BLOQUEADO
        if len(key.replace(" ", "")) < MIN_NAME_CHARS:
            return MSG_NOME_CURTO
        if key == "navegador":
            webbrowser.open("about:blank")
            return "Navegador aberto."
        command = APPS.get(key, (None, ()))[0]
        if command is not None:
            try:
                windows.open_with_shell(command)
                return f"{texto} aberto."
            except OSError:
                logger.info("app conhecido %s nao abriu pelo nome; tentando o Menu Iniciar", key)
        return self._abrir_atalho(texto, key)

    def _abrir_atalho(self, texto: str, key: str) -> str:
        achado = find_shortcut(key, list_shortcuts(self._start_menu))
        if achado is None:
            return f"Senhor, nao encontrei o app '{texto}' no Menu Iniciar."
        if isinstance(achado, list):
            nomes = ", ".join(a.name for a in achado)
            return f"Senhor, achei mais de um: {nomes}. Qual deles?"
        if not shortcut_is_safe(achado):
            logger.warning("atalho perigoso recusado: %s", achado.path)
            return MSG_BLOQUEADO
        try:
            windows.open_with_shell(achado.path)
        except OSError:
            return f"Senhor, o Windows nao conseguiu abrir '{achado.name}'."
        logger.info("atalho aberto: %s", achado.path)
        return f"{achado.name} aberto."

    def close_app(self, nome: str, forcar: bool = False) -> str:
        """Fecha um aplicativo aberto (pelo nome do app ou por uma palavra do titulo da janela).
        Fecha a janela do jeito normal (o app pode perguntar se quer salvar).

        Args:
            nome: ex.: "navegador", "calculadora", "firefox", ou parte do titulo da janela.
            forcar: True so se o senhor pedir para fechar a forca (perde o que nao foi salvo).
        """
        if not windows.IS_WINDOWS and not self._eh_linux:
            return ONLY_WINDOWS
        key = normalize(str(nome)).removesuffix(".exe").strip()
        if len(key.replace(" ", "")) < MIN_NAME_CHARS:
            return MSG_NOME_CURTO
        open_windows = [w for w in self._windows() if w.process.lower() not in PROTECTED_PROCESSES]
        if self._eh_linux:
            conhecido = key in APPS_LINUX
            known = {p.lower() for p in APPS_LINUX.get(key, ((), ()))[1]}
            navegadores = BROWSERS_LINUX
        else:
            conhecido = key in APPS
            known = {p.lower() for p in APPS.get(key, (None, ()))[1]}
            navegadores = BROWSERS
        targets = [w for w in open_windows if w.process.lower() in known]
        if not targets and (known & navegadores or key == "navegador"):
            targets = [w for w in open_windows if w.process.lower() in navegadores]
        if not targets:
            compact = key.replace(" ", "")
            targets = [
                w
                for w in open_windows
                if _stem(w.process).replace(" ", "") == compact or _contem_frase(w.title, key)
            ]
        if not targets:
            logger.info("close_app: '%s' nao encontrado entre %d janelas", key, len(open_windows))
            return f"Nao achei '{nome}' aberto. Abertos agora: {self.list_open_apps()}"
        processes = sorted({w.process for w in targets}, key=str.lower)
        if forcar and windows.APP_MODERNO in processes:
            forcar = False  # app moderno sem processo conhecido: so da para fechar a janela
        if forcar:
            if len({p.lower() for p in processes}) > 1:
                return MSG_FORCA_VARIOS.format(nomes=", ".join(processes))
            windows.kill_process(processes[0])
            return "Fechado a forca: " + processes[0]
        if not conhecido and len({p.lower() for p in processes}) > 1:
            return MSG_VARIOS.format(nomes=", ".join(processes))
        for w in targets:
            windows.close_window(w.hwnd)
        return "Fechei: " + " | ".join(f"{w.process} ({w.title[:40]})" for w in targets)

    def _open_app_linux(self, texto: str) -> str:
        """Abre app no Linux: conhecido, WhatsApp Web ou atalho .desktop do menu."""
        key = normalize(texto)
        if any(sep in texto for sep in ("\\", "/", ":")):
            logger.warning("abertura por caminho recusada: %s", texto)
            return MSG_CAMINHO
        key = key.removesuffix(".exe").strip()
        if is_blocked_name(key):
            logger.warning("app bloqueado recusado: %s", texto)
            return MSG_BLOQUEADO
        if len(key.replace(" ", "")) < MIN_NAME_CHARS:
            return MSG_NOME_CURTO
        if key == "navegador":
            webbrowser.open("about:blank")
            return "Navegador aberto."
        if key == "whatsapp":
            webbrowser.open("https://web.whatsapp.com")
            return "WhatsApp Web aberto no navegador."
        candidatos = APPS_LINUX.get(key, ((), ()))[0]
        for comando in candidatos:
            if shutil.which(comando) and linux_os.abrir_programa(
                [comando, *_ARGS_LINUX.get(key, ())]
            ):
                return f"{texto} aberto."
        achado = find_desktop_app(key, list_desktop_apps(self._pastas_linux))
        if achado is None:
            return f"Senhor, nao encontrei o app '{texto}' no menu de aplicativos."
        if isinstance(achado, list):
            nomes = ", ".join(a.name for a in achado)
            return f"Senhor, achei mais de um: {nomes}. Qual deles?"
        if not desktop_is_safe(achado):
            logger.warning("atalho perigoso recusado: %s", achado.path)
            return MSG_BLOQUEADO
        if not linux_os.abrir_programa(list(achado.exec_argv)):
            return f"Senhor, o Linux nao conseguiu abrir '{achado.name}'."
        logger.info("app do menu aberto: %s", achado.path)
        return f"{achado.name} aberto."
