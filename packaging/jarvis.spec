# PyInstaller spec do Vértice (pasta "onedir", sem console) — Windows e Linux.
#
# Gerar (na raiz do projeto):  pyinstaller --noconfirm --clean packaging/jarvis.spec
# Resultado: dist/Vertice/Vertice.exe (Windows) ou dist/Vertice/Vertice (Linux),
# + dist/Vertice/_internal/. O build.ps1 (Windows) e o build-linux.sh fazem tudo.
#
# Os arquivos da interface vao para jarvis/ui/ dentro do pacote: o codigo os acha pelo
# __file__ dos modulos (sys._MEIPASS/jarvis/ui/...), igual em desenvolvimento.
# ruff: noqa: F821  (Analysis, PYZ, EXE, COLLECT e SPECPATH sao injetados pelo PyInstaller)

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

RAIZ = Path(SPECPATH).resolve().parent
SRC = RAIZ / "src"
UI = SRC / "jarvis" / "ui"
ICONE = UI / "vertice.ico"
ORB_HTML = UI / "orb.html"
VISUAIS = UI / "visuais"
AMOSTRAS = UI / "amostras"
AVISOS = SRC / "jarvis" / "avisos"  # avisos gravados (internet/ElevenLabs), tocados offline

for obrigatorio in (ORB_HTML, ICONE, VISUAIS):
    if not obrigatorio.exists():
        raise SystemExit(f"Arquivo obrigatorio nao encontrado: {obrigatorio}")

datas = [
    (str(ORB_HTML), "jarvis/ui"),
    (str(ICONE), "jarvis/ui"),
]
datas += [(str(js), "jarvis/ui/visuais") for js in sorted(VISUAIS.glob("*.js"))]
amostras = sorted(AMOSTRAS.glob("*.wav"))
if not amostras:
    print("AVISO: nenhuma amostra de voz em src/jarvis/ui/amostras (rode scripts/gerar_amostras_voz.py).")
datas += [(str(wav), "jarvis/ui/amostras") for wav in amostras]
if (AMOSTRAS / "LEIA.md").exists():
    datas.append((str(AMOSTRAS / "LEIA.md"), "jarvis/ui/amostras"))
avisos = sorted(AVISOS.glob("*.wav"))
if not avisos:
    print("AVISO: nenhum aviso gravado em src/jarvis/avisos (rode scripts/gerar_avisos_voz.py).")
datas += [(str(wav), "jarvis/avisos") for wav in avisos]

binaries = []
# FFmpeg embutido (scripts/baixar_ffmpeg.py roda antes, nos builds): criar/editar
# video funciona sem a pessoa instalar nada. Licenca GPLv3 vai junto.
FFMPEG_BIN = RAIZ / "packaging" / "ffmpeg-bin"
_ffmpeg_arquivos = sorted(p for p in FFMPEG_BIN.glob("*") if p.is_file()) if FFMPEG_BIN.exists() else []
if any(p.name.startswith("ffmpeg") and not p.name.endswith(".txt") for p in _ffmpeg_arquivos):
    datas += [(str(p), "jarvis/bin") for p in _ffmpeg_arquivos]
    print(f"FFmpeg embutido no pacote: {[p.name for p in _ffmpeg_arquivos]}")
else:
    print("AVISO: packaging/ffmpeg-bin sem FFmpeg (rode scripts/baixar_ffmpeg.py); "
          "video vai depender do FFmpeg do sistema.")
hiddenimports = collect_submodules("jarvis")

# Pacotes com dados/submodulos carregados dinamicamente. Um pacote ausente (ex.: pywebview
# no Linux, onde o build serve so para conferir o spec) nao derruba o build.
for pacote in (
    "google.genai",
    "send2trash",
    "pyaudio",
    "clr_loader",
    "pythonnet",
    "pypdf",
    "docx",
    "openpyxl",
    "pystray",  # bandeja do Windows (acordar com duas palmas)
    "PIL",  # Pillow: imagem do icone da bandeja e JPEG da camera
    "pygrabber",  # webcam via DirectShow (o Jarvis enxerga)
    "comtypes",  # COM do DirectShow usado pelo pygrabber
    "numpy",  # exigencia do pygrabber/OpenCV (quadros da camera)
    "cv2",  # webcam no Linux (OpenCV/V4L2)
):
    try:
        d, b, h = collect_all(pacote)
    except Exception as erro:  # noqa: BLE001
        print(f"AVISO: nao consegui coletar {pacote}: {erro}")
        continue
    datas += d
    binaries += b
    hiddenimports += h

hiddenimports += [
    # Bandeja (pystray escolhe o backend em tempo de execucao; sem isto o
    # PyInstaller pode deixar o backend do Windows e o six de fora, e a
    # bandeja some em silencio no programa instalado).
    "pystray._win32",
    "pystray._util.win32",
    "six",
    "PIL.IcoImagePlugin",
    "PIL.JpegImagePlugin",  # JPEG dos quadros da camera
    "pygrabber.dshow_graph",
    "comtypes.client",
    "comtypes.gen",  # wrappers COM gerados do DirectShow (qedit/quartz)
    "dotenv",
    "httpx",
    "websockets",
    "tkinter",
    "tkinter.ttk",
    "_tkinter",
]
if sys.platform == "win32":
    pass  # Windows sem WebView2/pythonnet desde a 1.0.1 (janela nativa tkinter)
elif sys.platform.startswith("linux"):
    hiddenimports += [
        "webview",  # reserva no Linux sem tkinter
        "webview.platforms.gtk",  # janela no Linux (WebKitGTK do sistema)
        "pystray._appindicator",  # bandeja no Linux (quando o ambiente suporta)
        "pystray._xorg",
        "gi",
    ]

a = Analysis(
    [str(Path(SPECPATH) / "jarvis_entry.py")],
    pathex=[str(SRC)],
    binaries=binaries,
    datas=datas,
    hiddenimports=sorted(set(hiddenimports)),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "ruff"],  # tkinter ENTRA: e a janela nativa (1.0.1, sem WebView2)
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Vertice",
    icon=str(ICONE) if sys.platform == "win32" else None,
    console=False,
    debug=False,
    strip=False,
    upx=False,  # UPX aumenta os falsos positivos de antivirus
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="Vertice",
)
