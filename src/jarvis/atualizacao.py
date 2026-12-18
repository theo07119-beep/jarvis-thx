"""Atualizacao automatica do Vértice instalado, a partir das releases oficiais no GitHub.

O repositorio e fixo no codigo (``theo07119-beep/vertice``): nenhuma outra origem e
aceita. A verificacao le a release mais recente, compara a versao e so aceita os assets
da plataforma: ``Vertice-Setup-<versao>.exe`` no Windows e
``Vertice-Linux-<versao>.tar.gz`` no Linux (os nomes antigos ``Vértice-*``
tambem sao aceitos, para releases de transicao) (cada um com seu ``.sha256.txt``).
Antes de executar qualquer coisa, o SHA-256 do pacote baixado e conferido contra o
arquivo publicado; se nao bater, o download e apagado e nada roda. No Linux o
pacote e conferido por dentro tambem (so arquivos ``Vértice/...``, sem caminho
absoluto nem ``..``) e um ajudante troca os arquivos depois que o app fecha;
os dados do usuario (``~/.config/vertice``) nao sao tocados.

Isto e uma funcao interna do app (botao na aba Sobre e aviso ao abrir), nao uma
ferramenta do Vértice: nao entra na lista fechada de ferramentas nem nas permissoes.
Rodando pelo codigo-fonte, nada e baixado: a atualizacao automatica e do programa
instalado (PyInstaller, ``sys.frozen``).

Nenhuma funcao daqui levanta excecao: erro de rede, release estranha ou disco cheio
viram ``ok=False`` com uma mensagem simples para a tela.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

from jarvis import __version__

logger = logging.getLogger(__name__)

REPOSITORIO = "theo07119-beep/vertice"
URL_RELEASE_MAIS_RECENTE = f"https://api.github.com/repos/{REPOSITORIO}/releases/latest"
# Hosts de onde o download pode vir: a URL inicial e sempre github.com (conferida em
# analisar_release); o GitHub redireciona o asset para estes hosts de entrega.
_HOSTS_DOWNLOAD = frozenset(
    {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}
)
_TIMEOUT_VERIFICAR_S = 8.0
_TIMEOUT_DOWNLOAD_S = 180.0
_SHA256_MAX_BYTES = 4096
_INSTALADOR_MAX_BYTES = 512 * 1024 * 1024
_ESPERA_FECHAR_S = 30
_NOME_LOG = "atualizacao.log"
_NOME_AJUDANTE = "aplicar-atualizacao.cmd"
_VERSAO_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")

MSG_SO_INSTALADO = (
    "A atualização automática é do programa instalado. Rodando pelo código-fonte, "
    "atualize o projeto pelo GitHub."
)
MSG_SEM_ATUALIZACAO = "Você já está com a versão mais nova do Vértice."
MSG_ERRO_VERIFICAR = (
    "Não consegui verificar atualizações agora. Confira a internet e tente de novo."
)
MSG_ERRO_BAIXAR = "Não consegui baixar a atualização. Confira a internet e tente de novo."
MSG_SHA_NAO_CONFERE = (
    "O arquivo baixado não conferiu com o SHA-256 publicado, então não executei nada. "
    "Tente de novo mais tarde."
)
MSG_ERRO_INSTALAR = "Baixei a atualização, mas não consegui iniciar o instalador."


@dataclass(frozen=True)
class Atualizacao:
    """Uma versao nova pronta para baixar (URLs ja validadas contra o repositorio oficial)."""

    versao: str  # sem o "v" da tag, ex.: "0.11.0"
    url_instalador: str
    url_sha256: str
    plataforma: str = "win32"  # "win32" ou "linux"
    nome: str = ""  # nome real do asset (Vertice-* novo ou Vértice-* antigo)

    @property
    def nome_instalador(self) -> str:
        if self.nome:
            return self.nome
        if self.plataforma.startswith("linux"):
            return f"Vertice-Linux-{self.versao}.tar.gz"
        return f"Vertice-Setup-{self.versao}.exe"


@dataclass(frozen=True)
class ResultadoVerificacao:
    """Resposta de ``verificar()``: ``atualizacao`` preenchida = ha versao nova."""

    ok: bool
    mensagem: str
    atualizacao: Atualizacao | None = None

    def como_dict(self) -> dict[str, Any]:
        """Formato para a janela (sem URLs: a pagina nunca precisa delas)."""
        return {
            "ok": self.ok,
            "mensagem": self.mensagem,
            "disponivel": self.atualizacao is not None,
            "versao_nova": self.atualizacao.versao if self.atualizacao else "",
            "versao_atual": __version__,
        }


@dataclass(frozen=True)
class ResultadoInstalacao:
    """Resposta de ``baixar_e_instalar()``: ``fechar`` = instalador rodando, feche o app."""

    ok: bool
    mensagem: str
    fechar: bool = False

    def como_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "mensagem": self.mensagem, "fechar": self.fechar}


def analisar_versao(texto: object) -> tuple[int, int, int] | None:
    """``"v0.11.0"``/``"0.11.0"`` -> ``(0, 11, 0)``; qualquer outro formato -> None."""
    if not isinstance(texto, str):
        return None
    achado = _VERSAO_RE.match(texto.strip())
    if achado is None:
        return None
    return (int(achado.group(1)), int(achado.group(2)), int(achado.group(3)))


def versao_mais_nova(candidata: object, atual: object = __version__) -> bool:
    """True so se ``candidata`` for uma versao valida e maior que ``atual``."""
    nova = analisar_versao(candidata)
    corrente = analisar_versao(atual)
    return nova is not None and corrente is not None and nova > corrente


def _url_do_asset(url: object, versao: str, nome: str) -> bool:
    """True so para a URL exata do asset na release oficial (nada de outro repo/site)."""
    if not isinstance(url, str) or any(ch.isspace() or ord(ch) < 32 for ch in url):
        return False
    partes = urlsplit(url)
    esperado = f"/{REPOSITORIO}/releases/download/v{versao}/{nome}"
    return (
        partes.scheme == "https"
        and partes.hostname == "github.com"
        and partes.username is None
        and partes.port is None
        and partes.path == esperado
        and not partes.query
        and not partes.fragment
    )


def analisar_release(
    dados: object, versao_atual: str = __version__, plataforma: str | None = None
) -> Atualizacao | None:
    """Release do GitHub (JSON ja lido) -> ``Atualizacao``, ou None se nao serve.

    None cobre: formato inesperado, versao igual/menor/invalida, asset faltando, asset
    com nome diferente do padrao ou URL fora do repositorio oficial.
    """
    if not isinstance(dados, dict):
        return None
    tag = dados.get("tag_name")
    versao = analisar_versao(tag)
    if versao is None or not versao_mais_nova(tag, versao_atual):
        return None
    texto_versao = ".".join(str(parte) for parte in versao)
    if plataforma is not None:
        plat = plataforma
    else:
        from jarvis.os_integration import windows as _sistema

        plat = "linux" if _sistema.IS_LINUX else "win32"
    # Prefere o nome novo (Vertice-*); aceita o antigo (Vértice-*) p/ transicao.
    candidatos = (
        [f"Vertice-Linux-{texto_versao}.tar.gz", f"Vertice-Linux-{texto_versao}.tar.gz"]
        if plat.startswith("linux")
        else [f"Vertice-Setup-{texto_versao}.exe", f"Vértice-Setup-{texto_versao}.exe"]
    )
    assets = dados.get("assets")
    if not isinstance(assets, list):
        return None
    urls: dict[str, str] = {}
    aceitos = {n for c in candidatos for n in (c, f"{c}.sha256.txt")}
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        nome = asset.get("name")
        url = asset.get("browser_download_url")
        if nome in aceitos and _url_do_asset(url, texto_versao, nome):
            urls[nome] = url
    for nome_instalador in candidatos:
        nome_sha = f"{nome_instalador}.sha256.txt"
        if nome_instalador in urls and nome_sha in urls:
            return Atualizacao(
                versao=texto_versao,
                url_instalador=urls[nome_instalador],
                url_sha256=urls[nome_sha],
                plataforma="linux" if plat.startswith("linux") else "win32",
                nome=nome_instalador,
            )
    return None


def _instalado() -> bool:
    """True quando roda pelo programa instalado (PyInstaller define ``sys.frozen``)."""
    return bool(getattr(sys, "frozen", False))


def _cliente_padrao(timeout_s: float) -> httpx.Client:
    return httpx.Client(
        timeout=httpx.Timeout(timeout_s),
        follow_redirects=True,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"Vertice/{__version__}",
        },
    )


def verificar(
    cliente: Any = None,
    *,
    versao_atual: str = __version__,
    instalado: bool | None = None,
) -> ResultadoVerificacao:
    """Procura uma versao nova na release mais recente do repositorio oficial.

    Args:
        cliente: cliente HTTP compativel com ``httpx.Client`` (injetavel em testes);
            None cria um de verdade, com timeout curto.
        versao_atual: versao instalada, para comparar com a tag da release.
        instalado: False simula rodar pelo codigo-fonte; None detecta pelo ``sys.frozen``.

    Returns:
        ``ResultadoVerificacao``; nunca levanta excecao.
    """
    if not (instalado if instalado is not None else _instalado()):
        return ResultadoVerificacao(ok=False, mensagem=MSG_SO_INSTALADO)
    proprio = cliente is None
    http = cliente or _cliente_padrao(_TIMEOUT_VERIFICAR_S)
    try:
        resposta = http.get(URL_RELEASE_MAIS_RECENTE)
        if resposta.status_code == 404:
            return ResultadoVerificacao(ok=True, mensagem=MSG_SEM_ATUALIZACAO)
        if resposta.status_code != 200:
            logger.warning("verificar atualizacao: GitHub respondeu %s", resposta.status_code)
            return ResultadoVerificacao(ok=False, mensagem=MSG_ERRO_VERIFICAR)
        atualizacao = analisar_release(resposta.json(), versao_atual)
    except Exception:  # noqa: BLE001 - rede/JSON nunca derrubam a janela
        logger.warning("verificar atualizacao falhou", exc_info=True)
        return ResultadoVerificacao(ok=False, mensagem=MSG_ERRO_VERIFICAR)
    finally:
        if proprio:
            http.close()
    if atualizacao is None:
        return ResultadoVerificacao(ok=True, mensagem=MSG_SEM_ATUALIZACAO)
    logger.info("atualizacao disponivel: %s (atual %s)", atualizacao.versao, versao_atual)
    return ResultadoVerificacao(
        ok=True,
        mensagem=f"Nova versão {atualizacao.versao} disponível.",
        atualizacao=atualizacao,
    )


def _sha256_publicado(texto: object) -> str | None:
    """Primeiro token do arquivo .sha256.txt, se for um SHA-256 hexadecimal valido."""
    if not isinstance(texto, str):
        return None
    partes = texto.split()
    if not partes or not _SHA256_RE.match(partes[0]):
        return None
    return partes[0].lower()


def caminho_log_atualizacao() -> Path:
    """Log de diagnostico da atualizacao, ao lado dos outros logs do usuario."""
    from jarvis.armazenamento import pasta_usuario

    return pasta_usuario() / "logs" / _NOME_LOG


def _registrar_log(mensagem: str, caminho_log: Path | None = None) -> None:
    """Acrescenta uma linha ao log da atualizacao; nunca levanta excecao."""
    try:
        caminho = caminho_log or caminho_log_atualizacao()
        caminho.parent.mkdir(parents=True, exist_ok=True)
        instante = datetime.now().astimezone().isoformat(timespec="seconds")
        linha = " ".join(str(mensagem).splitlines())
        with caminho.open("a", encoding="utf-8", newline="\n") as arquivo:
            arquivo.write(f"{instante} {linha}\n")
    except Exception:  # noqa: BLE001 - diagnostico nunca pode impedir a atualizacao
        logger.debug("nao consegui gravar o log da atualizacao", exc_info=True)


def _pids_para_esperar() -> tuple[int, ...]:
    """PIDs do Vértice atual (processo Python e, no PyInstaller, o processo pai)."""
    candidatos = (os.getpid(), os.getppid())
    return tuple(dict.fromkeys(pid for pid in candidatos if isinstance(pid, int) and pid > 0))


def _conteudo_ajudante(pids: Iterable[int], espera_s: int = _ESPERA_FECHAR_S) -> str:
    """Script .cmd destacado: espera o Vértice fechar e so entao roda o instalador.

    O ajudante e o cmd.exe do Windows rodando um arquivo na pasta temporaria da
    atualizacao: ele nao segura nenhum arquivo da pasta do programa. Os caminhos do
    instalador e dos logs vao por variaveis de ambiente (nada de caminho embutido no
    script, entao espacos e acentos no nome do usuario nao quebram o comando). Se o
    Vértice nao fechar no prazo, o instalador roda mesmo assim: o instalador novo nao
    usa AppMutex e o Restart Manager (CloseApplications) fecha o app para atualizar.
    """
    lista = " ".join(str(int(pid)) for pid in pids if int(pid) > 0)
    limite = max(1, int(espera_s))
    return (
        "@echo off\r\n"
        "setlocal EnableExtensions DisableDelayedExpansion\r\n"
        "set /a tentativas=0\r\n"
        ":esperar\r\n"
        'set "rodando="\r\n'
        f"for %%P in ({lista}) do (\r\n"
        '  tasklist /FI "PID eq %%P" /NH 2>nul | find "%%P" >nul && set "rodando=1"\r\n'
        ")\r\n"
        "if not defined rodando goto instalar\r\n"
        "set /a tentativas+=1\r\n"
        f"if %tentativas% GEQ {limite} goto tempo_esgotado\r\n"
        "timeout /t 1 /nobreak >nul\r\n"
        "goto esperar\r\n"
        ":tempo_esgotado\r\n"
        '>>"%JARVIS_LOG_ATUALIZACAO%" echo %DATE% %TIME% Vértice ainda aberto apos '
        f"{limite}s; instalador sera iniciado mesmo assim.\r\n"
        ":instalar\r\n"
        '>>"%JARVIS_LOG_ATUALIZACAO%" echo %DATE% %TIME% Vértice fechado; '
        "iniciando o instalador silencioso.\r\n"
        'start /wait "" "%JARVIS_INSTALADOR_ATUALIZACAO%" /VERYSILENT '
        '/SUPPRESSMSGBOXES /NORESTART /DIR="%JARVIS_PASTA_PROGRAMA%" '
        '/LOG="%JARVIS_LOG_INSTALADOR%"\r\n'
        'set "codigo=%ERRORLEVEL%"\r\n'
        '>>"%JARVIS_LOG_ATUALIZACAO%" echo %DATE% %TIME% Instalador terminou '
        "com codigo %codigo%.\r\n"
        'if exist "%JARVIS_PASTA_PROGRAMA%\\Vertice.exe" start "" '
        '"%JARVIS_PASTA_PROGRAMA%\\Vertice.exe"\r\n'
        "endlocal\r\n"
    )


def _lancar_ajudante(
    caminho: Path,
    caminho_log: Path,
    *,
    pids: Iterable[int] | None = None,
    espera_s: int = _ESPERA_FECHAR_S,
    pasta_programa: Path | None = None,
    popen: Callable[..., Any] | None = None,
) -> Path:
    """Grava e lanca o ajudante destacado; devolve o caminho do script criado."""
    script = caminho.parent / _NOME_AJUDANTE
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text(
        _conteudo_ajudante(_pids_para_esperar() if pids is None else pids, espera_s),
        encoding="ascii",
        newline="",
    )
    caminho_log.parent.mkdir(parents=True, exist_ok=True)
    ambiente = dict(os.environ)
    ambiente["JARVIS_INSTALADOR_ATUALIZACAO"] = str(caminho)
    ambiente["JARVIS_LOG_ATUALIZACAO"] = str(caminho_log)
    ambiente["JARVIS_LOG_INSTALADOR"] = str(caminho_log.with_name("instalador.log"))
    # Mesma pasta do programa atual (C:, D:, HD/SSD, qualquer pasta): /DIR garante
    # mesmo se o registro do Inno nao tiver a pasta anterior.
    ambiente["JARVIS_PASTA_PROGRAMA"] = str(
        pasta_programa or Path(sys.executable).resolve().parent
    )
    opcoes: dict[str, Any] = {
        "close_fds": True,
        "cwd": str(caminho.parent),
        "env": ambiente,
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if sys.platform == "win32":
        # Sem DETACHED_PROCESS: com ele o cmd fica sem console e os filhos de console
        # do script (tasklist/find) abrem uma janela preta visivel. CREATE_NO_WINDOW
        # da ao ajudante um console oculto, herdado pelos filhos, entao nada aparece.
        # O novo grupo de processos separa o ajudante do Vértice; sem job objects no
        # app, fechar o Vértice nao mata o ajudante junto.
        opcoes["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    (popen or subprocess.Popen)(  # noqa: S603 - script nosso, instalador conferido por SHA
        ["cmd.exe", "/d", "/c", str(script)], **opcoes
    )
    return script


def _pacote_linux_seguro(caminho: Path) -> bool:
    """True se o .tar.gz so tem arquivos ``Vértice/...`` (sem absoluto, ``..`` ou link)."""
    try:
        with tarfile.open(caminho, "r:gz") as pacote:
            membros = pacote.getmembers()
    except (OSError, tarfile.TarError):
        return False
    if not membros or len(membros) > 5000:
        return False
    raizes = set()
    for membro in membros:
        nome = membro.name.removeprefix("./")
        if nome.startswith(("/", "\\")) or ".." in Path(nome).parts:
            return False
        raiz = nome.split("/", 1)[0]
        if raiz not in ("Vertice", "Vértice"):  # Vértice: pacote antigo, só p/ transição
            return False
        raizes.add(raiz)
        if membro.issym() or membro.islnk() or membro.isdev():
            return False
    return len(raizes) == 1 and any(
        m.name.removeprefix("./") in ("Vertice/Vertice", "Vértice/Jarvis") for m in membros
    )


def _conteudo_ajudante_linux(pids: Iterable[int], espera_s: int = _ESPERA_FECHAR_S) -> str:
    """Script sh destacado: espera o Vértice fechar, troca os arquivos e reabre.

    Caminhos vao por variaveis de ambiente (sem embutir no script). So copia
    por cima da pasta do programa; os dados em ~/.config/vertice nao sao tocados.
    """
    lista = " ".join(str(int(pid)) for pid in pids if int(pid) > 0)
    limite = max(1, int(espera_s))
    return (
        "#!/bin/sh\n"
        "tentativas=0\n"
        "while [ $tentativas -lt " + str(limite) + " ]; do\n"
        "  rodando=\n"
        f"  for pid in {lista}; do\n"
        '    if kill -0 "$pid" 2>/dev/null; then rodando=1; fi\n'
        "  done\n"
        '  [ -z "$rodando" ] && break\n'
        "  tentativas=$((tentativas + 1))\n"
        "  sleep 1\n"
        "done\n"
        "extraido=$(mktemp -d)\n"
        'tar -xzf "$JARVIS_PACOTE_ATUALIZACAO" -C "$extraido" || exit 1\n'
        'mkdir -p "$JARVIS_PASTA_PROGRAMA"\n'
        'pasta="$extraido/Vertice"; exe=Vertice\n'
        'if [ ! -d "$pasta" ]; then pasta="$extraido/Jarvis"; exe=Vértice; fi\n'
        'cp -a "$pasta/." "$JARVIS_PASTA_PROGRAMA/" || exit 1\n'
        'chmod +x "$JARVIS_PASTA_PROGRAMA/$exe"\n'
        'rm -rf "$extraido"\n'
        'echo "$(date) Vértice atualizado e reabrindo." >> "$JARVIS_LOG_ATUALIZACAO"\n'
        'nohup "$JARVIS_PASTA_PROGRAMA/$exe" >/dev/null 2>&1 &\n'
    )


def _lancar_ajudante_linux(
    caminho: Path,
    caminho_log: Path,
    *,
    pids: Iterable[int] | None = None,
    espera_s: int = _ESPERA_FECHAR_S,
    pasta_programa: Path | None = None,
    popen: Callable[..., Any] | None = None,
) -> Path:
    """Grava e lanca o ajudante sh destacado; devolve o caminho do script."""
    if not _pacote_linux_seguro(caminho):
        raise ValueError("pacote Linux com conteudo inesperado; nada foi instalado")
    script = caminho.parent / "aplicar-atualizacao.sh"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text(
        _conteudo_ajudante_linux(_pids_para_esperar() if pids is None else pids, espera_s),
        encoding="utf-8",
        newline="\n",
    )
    script.chmod(0o755)
    caminho_log.parent.mkdir(parents=True, exist_ok=True)
    ambiente = dict(os.environ)
    ambiente["JARVIS_PACOTE_ATUALIZACAO"] = str(caminho)
    ambiente["JARVIS_LOG_ATUALIZACAO"] = str(caminho_log)
    ambiente["JARVIS_PASTA_PROGRAMA"] = str(pasta_programa or Path(sys.executable).resolve().parent)
    (popen or subprocess.Popen)(  # noqa: S603 - script nosso, pacote conferido por SHA
        ["/bin/sh", str(script)],
        close_fds=True,
        cwd=str(caminho.parent),
        env=ambiente,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return script


def _executar_instalador(
    caminho: Path,
    caminho_log: Path | None = None,
    *,
    pids: Iterable[int] | None = None,
) -> None:
    """Atualiza sem corrida: ajudante espera o Vértice fechar e roda o instalador.

    Antes o instalador silencioso comecava com o Vértice ainda aberto; com o AppMutex
    antigo ele desistia sem instalar e nada reabria. Agora quem espera e um ajudante
    destacado fora da pasta do programa, e o instalador novo tambem nao aborta com o
    app aberto (sem AppMutex, com CloseApplications).
    """
    if sys.platform == "win32":
        _lancar_ajudante(caminho, caminho_log or caminho_log_atualizacao(), pids=pids)
        return
    if sys.platform.startswith("linux"):
        _lancar_ajudante_linux(caminho, caminho_log or caminho_log_atualizacao(), pids=pids)
        return
    raise NotImplementedError("atualizacao automatica so no Windows e no Linux")


def baixar_e_instalar(
    atualizacao: Atualizacao,
    cliente: Any = None,
    *,
    executar: Callable[[Path], None] | None = None,
    pasta_temp: Path | None = None,
    instalado: bool | None = None,
    caminho_log: Path | None = None,
    pids_espera: Iterable[int] | None = None,
) -> ResultadoInstalacao:
    """Baixa o instalador, confere o SHA-256 publicado e so entao executa em silencio.

    Args:
        atualizacao: dados vindos de ``verificar()`` (URLs ja validadas).
        cliente: cliente HTTP compativel com ``httpx.Client`` (injetavel em testes).
        executar: como rodar o instalador (injetavel em testes); None usa o Inno Setup
            silencioso. So e chamado depois que o SHA-256 confere.
        pasta_temp: onde baixar; None cria uma pasta temporaria nova.
        instalado: False simula rodar pelo codigo-fonte; None detecta pelo ``sys.frozen``.
        caminho_log: log de diagnostico; None usa ``logs/atualizacao.log`` do usuario.
        pids_espera: processos que o ajudante espera sumirem antes do instalador;
            None usa o processo atual e o pai (bootloader do PyInstaller).

    Returns:
        ``ResultadoInstalacao``; com ``fechar=True`` o ajudante ja esta esperando o app
        fechar para rodar o instalador. Nunca levanta excecao.
    """
    log = caminho_log or caminho_log_atualizacao()
    _registrar_log(
        f"Tentativa de atualizacao: versao atual {__version__} -> {atualizacao.versao}.", log
    )
    if not (instalado if instalado is not None else _instalado()):
        _registrar_log("Cancelada: rodando pelo codigo-fonte, nao pelo programa instalado.", log)
        return ResultadoInstalacao(ok=False, mensagem=MSG_SO_INSTALADO)
    # Defesa em profundidade: mesmo recebendo o objeto pronto, as URLs precisam ser as
    # exatas do repositorio oficial para esta versao.
    if not _url_do_asset(
        atualizacao.url_instalador, atualizacao.versao, atualizacao.nome_instalador
    ) or not _url_do_asset(
        atualizacao.url_sha256, atualizacao.versao, f"{atualizacao.nome_instalador}.sha256.txt"
    ):
        logger.warning("atualizacao com URL fora do repositorio oficial recusada")
        _registrar_log("Erro: URL fora do repositorio oficial; nada foi baixado.", log)
        return ResultadoInstalacao(ok=False, mensagem=MSG_ERRO_BAIXAR)

    pasta = pasta_temp or Path(tempfile.mkdtemp(prefix="vertice-atualizacao-"))
    destino = pasta / atualizacao.nome_instalador
    proprio = cliente is None
    http = cliente or _cliente_padrao(_TIMEOUT_DOWNLOAD_S)
    try:
        resposta_sha = http.get(atualizacao.url_sha256)
        if resposta_sha.status_code != 200 or len(resposta_sha.content) > _SHA256_MAX_BYTES:
            _registrar_log(
                f"Erro ao baixar o SHA-256 publicado (HTTP {resposta_sha.status_code}).", log
            )
            return ResultadoInstalacao(ok=False, mensagem=MSG_ERRO_BAIXAR)
        esperado = _sha256_publicado(resposta_sha.text)
        if esperado is None:
            _registrar_log("Erro: SHA-256 publicado invalido; nada foi executado.", log)
            return ResultadoInstalacao(ok=False, mensagem=MSG_ERRO_BAIXAR)

        resumo = hashlib.sha256()
        total = 0
        pasta.mkdir(parents=True, exist_ok=True)
        with http.stream("GET", atualizacao.url_instalador) as resposta:
            if resposta.status_code != 200:
                _registrar_log(f"Erro ao baixar o instalador (HTTP {resposta.status_code}).", log)
                return ResultadoInstalacao(ok=False, mensagem=MSG_ERRO_BAIXAR)
            host_final = urlsplit(str(resposta.url)).hostname
            if host_final not in _HOSTS_DOWNLOAD:
                logger.warning("download redirecionado para host inesperado: %s", host_final)
                _registrar_log(
                    f"Erro: download redirecionado para host inesperado ({host_final}).", log
                )
                return ResultadoInstalacao(ok=False, mensagem=MSG_ERRO_BAIXAR)
            with destino.open("wb") as arquivo:
                for pedaco in resposta.iter_bytes():
                    total += len(pedaco)
                    if total > _INSTALADOR_MAX_BYTES:
                        raise ValueError("instalador maior que o limite")
                    resumo.update(pedaco)
                    arquivo.write(pedaco)
        _registrar_log(f"Download concluido: {destino.name} ({total} bytes).", log)
        if total == 0 or not hmac.compare_digest(resumo.hexdigest(), esperado):
            logger.warning("SHA-256 do instalador nao confere; nada foi executado")
            _registrar_log("Erro: SHA-256 nao confere; instalador apagado e nada executado.", log)
            destino.unlink(missing_ok=True)
            return ResultadoInstalacao(ok=False, mensagem=MSG_SHA_NAO_CONFERE)
        _registrar_log("SHA-256 conferido com sucesso.", log)
    except Exception as exc:  # noqa: BLE001 - rede/disco nunca derrubam a janela
        logger.warning("baixar atualizacao falhou", exc_info=True)
        _registrar_log(f"Erro ao baixar a atualizacao: {type(exc).__name__}: {exc}", log)
        destino.unlink(missing_ok=True)
        return ResultadoInstalacao(ok=False, mensagem=MSG_ERRO_BAIXAR)
    finally:
        if proprio:
            http.close()

    try:
        if executar is not None:
            executar(destino)
        else:
            _executar_instalador(destino, log, pids=pids_espera)
    except Exception as exc:  # noqa: BLE001 - instalador que nao abre vira mensagem simples
        logger.warning("nao consegui iniciar o instalador da atualizacao", exc_info=True)
        _registrar_log(f"Erro ao lancar o ajudante/instalador: {type(exc).__name__}: {exc}", log)
        destino.unlink(missing_ok=True)
        return ResultadoInstalacao(ok=False, mensagem=MSG_ERRO_INSTALAR)
    _registrar_log(
        "Ajudante lancado: ele espera o Vértice fechar (ate "
        f"{_ESPERA_FECHAR_S}s) e entao roda o instalador silencioso.",
        log,
    )
    logger.info("ajudante da atualizacao %s lancado (SHA-256 conferido)", atualizacao.versao)
    return ResultadoInstalacao(
        ok=True,
        mensagem=(
            f"Baixei a versão {atualizacao.versao} e conferi o arquivo. "
            "O Vértice vai fechar para atualizar e reabre sozinho."
        ),
        fechar=True,
    )


def limpar_downloads_antigos() -> None:
    """Apaga pastas temporarias de atualizacoes anteriores (o instalador ja rodou).

    Chamado ao abrir o app; qualquer erro e ignorado (pasta em uso fica para a proxima).
    Pastas recentes ficam: se a pessoa reabrir o Vértice enquanto o ajudante ainda espera
    para instalar, a limpeza nao pode apagar o instalador no meio do caminho.
    """
    try:
        base = Path(tempfile.gettempdir())
        limite = time.time() - 3600
        for pasta in base.glob("jarvis-atualizacao-*"):
            if pasta.is_dir() and pasta.stat().st_mtime < limite:
                shutil.rmtree(pasta, ignore_errors=True)
    except Exception:  # noqa: BLE001 - limpeza nunca derruba a abertura
        logger.debug("limpeza de downloads antigos falhou", exc_info=True)
