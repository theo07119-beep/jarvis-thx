"""Testes da atualizacao automatica (sem rede real: cliente HTTP falso injetado)."""

from __future__ import annotations

import hashlib
import os
import subprocess
import time
from pathlib import Path
from typing import Any

import pytest

from jarvis import atualizacao
from jarvis.config import Settings
from jarvis.ui import preferencias
from jarvis.ui.api_config import ApiJs

VERSAO_NOVA = "0.12.0"
INSTALADOR = b"instalador falso do Jarvis"
SHA = hashlib.sha256(INSTALADOR).hexdigest()


@pytest.fixture(autouse=True)
def _windows_simulado(monkeypatch: pytest.MonkeyPatch) -> None:
    """Estes testes sao do instalador Windows; o Linux tem os seus."""
    from jarvis.os_integration import windows

    monkeypatch.setattr(windows, "IS_LINUX", False)


@pytest.fixture(autouse=True)
def _log_em_tmp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    caminho = tmp_path / "logs" / "atualizacao.log"
    monkeypatch.setattr(atualizacao, "caminho_log_atualizacao", lambda: caminho)
    return caminho


def _url(nome: str, versao: str = VERSAO_NOVA) -> str:
    return f"https://github.com/theo07119-beep/vertice/releases/download/v{versao}/{nome}"


def _release(versao: str = VERSAO_NOVA, assets: list[dict[str, Any]] | None = None) -> dict:
    nome = f"Vertice-Setup-{versao}.exe"
    return {
        "tag_name": f"v{versao}",
        "assets": assets
        if assets is not None
        else [
            {"name": nome, "browser_download_url": _url(nome, versao)},
            {
                "name": f"{nome}.sha256.txt",
                "browser_download_url": _url(f"{nome}.sha256.txt", versao),
            },
        ],
    }


class _Resposta:
    def __init__(
        self,
        status_code: int = 200,
        dados: Any = None,
        conteudo: bytes = b"",
        url: str = "",
    ) -> None:
        self.status_code = status_code
        self._dados = dados
        self.content = conteudo
        self.text = conteudo.decode("utf-8", "replace")
        self.url = url

    def json(self) -> Any:
        if isinstance(self._dados, Exception):
            raise self._dados
        return self._dados

    def __enter__(self) -> _Resposta:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def iter_bytes(self):
        yield self.content


class _ClienteFalso:
    """Imita o httpx.Client: get/stream por URL, sem rede."""

    def __init__(
        self, respostas: dict[str, _Resposta] | None = None, erro: Exception | None = None
    ):
        self.respostas = respostas or {}
        self.erro = erro
        self.chamadas: list[str] = []

    def get(self, url: str) -> _Resposta:
        self.chamadas.append(url)
        if self.erro is not None:
            raise self.erro
        return self.respostas.get(url, _Resposta(404))

    def stream(self, metodo: str, url: str) -> _Resposta:
        assert metodo == "GET"
        self.chamadas.append(url)
        if self.erro is not None:
            raise self.erro
        return self.respostas.get(url, _Resposta(404, url=url))

    def close(self) -> None:
        return None


def _atualizacao() -> atualizacao.Atualizacao:
    resultado = atualizacao.analisar_release(_release(), "0.11.0")
    assert resultado is not None
    return resultado


def _cliente_download(
    sha_texto: str | None = None, instalador: bytes = INSTALADOR
) -> _ClienteFalso:
    nome = f"Vertice-Setup-{VERSAO_NOVA}.exe"
    return _ClienteFalso(
        {
            _url(f"{nome}.sha256.txt"): _Resposta(
                conteudo=(sha_texto if sha_texto is not None else f"{SHA}  {nome}\n").encode()
            ),
            _url(nome): _Resposta(conteudo=instalador, url=_url(nome)),
        }
    )


# ------------------------------------------------------------------ versoes
@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("v0.11.0", (0, 11, 0)),
        ("0.11.0", (0, 11, 0)),
        ("1.20.3", (1, 20, 3)),
        ("v1.2", None),
        ("1.2.3.4", None),
        ("v1.2.x", None),
        ("", None),
        (None, None),
        (123, None),
    ],
)
def test_analisar_versao(texto: object, esperado: tuple[int, int, int] | None) -> None:
    assert atualizacao.analisar_versao(texto) == esperado


def test_versao_mais_nova() -> None:
    assert atualizacao.versao_mais_nova("v0.12.0", "0.11.0") is True
    assert atualizacao.versao_mais_nova("1.0.0", "0.99.9") is True
    assert atualizacao.versao_mais_nova("v0.11.0", "0.11.0") is False
    assert atualizacao.versao_mais_nova("v0.10.9", "0.11.0") is False
    assert atualizacao.versao_mais_nova("lixo", "0.11.0") is False


# ------------------------------------------------------------------ release
def test_analisar_release_ok() -> None:
    resultado = _atualizacao()
    assert resultado.versao == VERSAO_NOVA
    assert resultado.url_instalador == _url(f"Vertice-Setup-{VERSAO_NOVA}.exe")
    assert resultado.url_sha256 == _url(f"Vertice-Setup-{VERSAO_NOVA}.exe.sha256.txt")


@pytest.mark.parametrize(
    "dados",
    [
        None,
        "lixo",
        {},
        {"tag_name": "v0.11.0", "assets": []},  # igual
        {"tag_name": "v0.10.0", "assets": []},  # menor
        {"tag_name": "versao-nova", "assets": []},  # tag invalida
        _release(assets=[]),  # sem assets
        _release(assets=[{"name": "outro.exe", "browser_download_url": _url("outro.exe")}]),
    ],
)
def test_analisar_release_recusa(dados: object) -> None:
    assert atualizacao.analisar_release(dados, "0.11.0") is None


def test_analisar_release_recusa_asset_de_outro_lugar() -> None:
    nome = f"Vertice-Setup-{VERSAO_NOVA}.exe"
    for url_ruim in (
        f"https://github.com/outra-pessoa/jarvis-thx/releases/download/v{VERSAO_NOVA}/{nome}",
        f"https://exemplo.com/theo07119-beep/vertice/releases/download/v{VERSAO_NOVA}/{nome}",
        f"http://github.com/theo07119-beep/vertice/releases/download/v{VERSAO_NOVA}/{nome}",
    ):
        dados = _release(
            assets=[
                {"name": nome, "browser_download_url": url_ruim},
                {"name": f"{nome}.sha256.txt", "browser_download_url": _url(f"{nome}.sha256.txt")},
            ]
        )
        assert atualizacao.analisar_release(dados, "0.11.0") is None


# ------------------------------------------------------------------ verificar
def test_verificar_acha_versao_nova() -> None:
    cliente = _ClienteFalso({atualizacao.URL_RELEASE_MAIS_RECENTE: _Resposta(dados=_release())})
    resultado = atualizacao.verificar(cliente, versao_atual="0.11.0", instalado=True)
    assert resultado.ok is True
    assert resultado.atualizacao is not None and resultado.atualizacao.versao == VERSAO_NOVA
    assert resultado.como_dict()["disponivel"] is True
    assert cliente.chamadas == [atualizacao.URL_RELEASE_MAIS_RECENTE]


def test_verificar_sem_versao_nova() -> None:
    cliente = _ClienteFalso(
        {atualizacao.URL_RELEASE_MAIS_RECENTE: _Resposta(dados=_release("0.11.0"))}
    )
    resultado = atualizacao.verificar(cliente, versao_atual="0.11.0", instalado=True)
    assert resultado.ok is True and resultado.atualizacao is None


@pytest.mark.parametrize(
    "cliente",
    [
        _ClienteFalso({atualizacao.URL_RELEASE_MAIS_RECENTE: _Resposta(404)}),
        _ClienteFalso({atualizacao.URL_RELEASE_MAIS_RECENTE: _Resposta(500)}),
        _ClienteFalso(erro=OSError("sem internet")),
        _ClienteFalso({atualizacao.URL_RELEASE_MAIS_RECENTE: _Resposta(dados=ValueError("json"))}),
    ],
)
def test_verificar_erro_nunca_levanta(cliente: _ClienteFalso) -> None:
    resultado = atualizacao.verificar(cliente, versao_atual="0.11.0", instalado=True)
    assert resultado.atualizacao is None
    assert resultado.mensagem


def test_verificar_pelo_codigo_fonte_nao_vai_a_rede() -> None:
    cliente = _ClienteFalso()
    resultado = atualizacao.verificar(cliente, instalado=False)
    assert resultado.ok is False
    assert "programa instalado" in resultado.mensagem
    assert cliente.chamadas == []


# ------------------------------------------------------------------ baixar e instalar
def test_baixar_confere_sha_e_executa(tmp_path: Path) -> None:
    executados: list[Path] = []
    resultado = atualizacao.baixar_e_instalar(
        _atualizacao(),
        _cliente_download(),
        executar=executados.append,
        pasta_temp=tmp_path,
        instalado=True,
    )
    assert resultado.ok is True and resultado.fechar is True
    assert executados == [tmp_path / f"Vertice-Setup-{VERSAO_NOVA}.exe"]
    assert executados[0].read_bytes() == INSTALADOR


def test_baixar_sha_nao_confere_nao_executa_e_apaga(tmp_path: Path) -> None:
    executados: list[Path] = []
    resultado = atualizacao.baixar_e_instalar(
        _atualizacao(),
        _cliente_download(sha_texto="0" * 64 + "  Vertice-Setup-0.12.0.exe\n"),
        executar=executados.append,
        pasta_temp=tmp_path,
        instalado=True,
    )
    assert resultado.ok is False and resultado.fechar is False
    assert executados == []
    assert list(tmp_path.glob("*.exe")) == []


@pytest.mark.parametrize("sha_texto", ["lixo", "", "abc123"])
def test_baixar_sha_invalido_nao_executa(tmp_path: Path, sha_texto: str) -> None:
    executados: list[Path] = []
    resultado = atualizacao.baixar_e_instalar(
        _atualizacao(),
        _cliente_download(sha_texto=sha_texto),
        executar=executados.append,
        pasta_temp=tmp_path,
        instalado=True,
    )
    assert resultado.ok is False
    assert executados == []


def test_baixar_pelo_codigo_fonte_nao_baixa(tmp_path: Path) -> None:
    cliente = _cliente_download()
    resultado = atualizacao.baixar_e_instalar(
        _atualizacao(), cliente, pasta_temp=tmp_path, instalado=False
    )
    assert resultado.ok is False
    assert "programa instalado" in resultado.mensagem
    assert cliente.chamadas == []


def test_baixar_url_adulterada_recusada(tmp_path: Path) -> None:
    adulterada = atualizacao.Atualizacao(
        versao=VERSAO_NOVA,
        url_instalador="https://exemplo.com/Vertice-Setup-0.12.0.exe",
        url_sha256=_url(f"Vertice-Setup-{VERSAO_NOVA}.exe.sha256.txt"),
    )
    cliente = _cliente_download()
    resultado = atualizacao.baixar_e_instalar(
        adulterada, cliente, pasta_temp=tmp_path, instalado=True
    )
    assert resultado.ok is False
    assert cliente.chamadas == []


# ------------------------------------------------------------------ preferencia e API
def test_preferencia_atualizacao_padrao_ligada_e_desliga(tmp_path: Path) -> None:
    arquivo = tmp_path / "preferencias.json"
    sem = Settings.from_env(
        exigir_chave=False,
        env_file=tmp_path / "sem.env",
        env_usuario=tmp_path / "usuario.env",
        preferencias_arquivo=arquivo,
    )
    assert sem.atualizacao_automatica is True
    preferencias.atualizar({preferencias.CHAVE_ATUALIZACAO_AUTOMATICA: False}, arquivo)
    desligada = Settings.from_env(
        exigir_chave=False,
        env_file=tmp_path / "sem.env",
        env_usuario=tmp_path / "usuario.env",
        preferencias_arquivo=arquivo,
    )
    assert desligada.atualizacao_automatica is False


def test_api_salvar_preferencia_e_estado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    arquivo = tmp_path / "preferencias.json"
    monkeypatch.setattr(preferencias, "caminho_preferencias", lambda: arquivo)

    def carregar() -> Settings:
        return Settings.from_env(
            exigir_chave=False,
            env_file=tmp_path / "sem.env",
            env_usuario=tmp_path / "usuario.env",
            preferencias_arquivo=arquivo,
        )

    api = ApiJs(carregar_settings=carregar)
    assert api.estado_config()["atualizacao_automatica"] is True
    assert api.salvar_preferencias({"atualizacao_automatica": False})["ok"] is True
    assert api.estado_config()["atualizacao_automatica"] is False
    assert api.salvar_preferencias({"atualizacao_automatica": "sim"})["ok"] is False
    assert api.estado_config()["atualizacao_automatica"] is False


def test_api_atualizar_agora_fecha_o_app() -> None:
    fechou: list[bool] = []
    api = ApiJs(
        verificar_atualizacao_fn=lambda: atualizacao.ResultadoVerificacao(
            ok=True, mensagem="Nova versão disponível.", atualizacao=_atualizacao()
        ),
        baixar_atualizacao_fn=lambda dados: atualizacao.ResultadoInstalacao(
            ok=True, mensagem="Atualizando.", fechar=True
        ),
        fechar_app=lambda: fechou.append(True),
    )
    assert api.verificar_atualizacao()["disponivel"] is True
    resultado = api.atualizar_agora()
    assert resultado == {"ok": True, "mensagem": "Atualizando.", "fechar": True}
    assert fechou == [True]


def test_api_atualizar_agora_sem_versao_nova_nao_baixa() -> None:
    baixou: list[object] = []
    api = ApiJs(
        verificar_atualizacao_fn=lambda: atualizacao.ResultadoVerificacao(
            ok=True, mensagem=atualizacao.MSG_SEM_ATUALIZACAO
        ),
        baixar_atualizacao_fn=lambda dados: baixou.append(dados),  # type: ignore[arg-type,return-value]
    )
    resultado = api.atualizar_agora()
    assert resultado["ok"] is False
    assert baixou == []


# ------------------------------------------------------------------ ajudante e log
def test_ajudante_espera_processos_antes_do_instalador() -> None:
    conteudo = atualizacao._conteudo_ajudante((123, 456), espera_s=30)
    assert "for %%P in (123 456)" in conteudo
    assert 'tasklist /FI "PID eq %%P"' in conteudo
    assert "if %tentativas% GEQ 30 goto tempo_esgotado" in conteudo
    assert conteudo.index(":esperar") < conteudo.index(":instalar")
    assert conteudo.index("tasklist") < conteudo.index("JARVIS_INSTALADOR_ATUALIZACAO")
    assert "/VERYSILENT" in conteudo and "/SUPPRESSMSGBOXES" in conteudo
    assert '/LOG="%JARVIS_LOG_INSTALADOR%"' in conteudo


def test_ajudante_timeout_nao_trava_para_sempre() -> None:
    conteudo = atualizacao._conteudo_ajudante((123,), espera_s=2)
    assert "if %tentativas% GEQ 2 goto tempo_esgotado" in conteudo
    trecho_timeout = conteudo.split(":tempo_esgotado", 1)[1]
    assert "instalador sera iniciado mesmo assim" in trecho_timeout
    assert ":instalar" in trecho_timeout


def test_lancar_ajudante_fora_da_pasta_do_app(tmp_path: Path) -> None:
    instalador = tmp_path / "download" / "Vertice-Setup-0.12.1.exe"
    instalador.parent.mkdir()
    instalador.write_bytes(INSTALADOR)
    log = tmp_path / "dados" / "logs" / "atualizacao.log"
    chamadas: list[tuple[list[str], dict[str, Any]]] = []

    def popen_falso(comando: list[str], **opcoes: Any) -> object:
        chamadas.append((comando, opcoes))
        return object()

    script = atualizacao._lancar_ajudante(
        instalador, log, pids=(123, 456), espera_s=30, popen=popen_falso
    )
    assert script == instalador.parent / "aplicar-atualizacao.cmd"
    assert script.is_file()
    comando, opcoes = chamadas[0]
    assert comando == ["cmd.exe", "/d", "/c", str(script)]
    assert opcoes["cwd"] == str(instalador.parent)
    assert opcoes["env"]["JARVIS_INSTALADOR_ATUALIZACAO"] == str(instalador)
    assert opcoes["env"]["JARVIS_LOG_ATUALIZACAO"] == str(log)
    assert opcoes["env"]["JARVIS_LOG_INSTALADOR"] == str(log.with_name("instalador.log"))


def test_lancar_ajudante_no_windows_sem_janela_preta(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Regressao: DETACHED_PROCESS deixava o cmd sem console e os filhos do script
    # (tasklist/find) abriam uma janela preta visivel na tela do usuario.
    instalador = tmp_path / "download" / "Vertice-Setup-0.13.1.exe"
    instalador.parent.mkdir()
    instalador.write_bytes(INSTALADOR)
    chamadas: list[dict[str, Any]] = []
    monkeypatch.setattr(atualizacao.sys, "platform", "win32")
    monkeypatch.setattr(subprocess, "DETACHED_PROCESS", 0x00000008, raising=False)
    monkeypatch.setattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200, raising=False)
    monkeypatch.setattr(subprocess, "CREATE_NO_WINDOW", 0x08000000, raising=False)

    atualizacao._lancar_ajudante(
        instalador,
        tmp_path / "logs" / "atualizacao.log",
        pids=(123,),
        popen=lambda comando, **opcoes: chamadas.append(opcoes),
    )

    flags = chamadas[0]["creationflags"]
    assert flags & subprocess.CREATE_NO_WINDOW
    assert flags & subprocess.CREATE_NEW_PROCESS_GROUP
    assert not flags & subprocess.DETACHED_PROCESS


def test_log_registra_download_sha_e_ajudante(tmp_path: Path, _log_em_tmp: Path) -> None:
    resultado = atualizacao.baixar_e_instalar(
        _atualizacao(),
        _cliente_download(),
        executar=lambda caminho: None,
        pasta_temp=tmp_path / "download",
        instalado=True,
    )
    assert resultado.ok is True
    texto = _log_em_tmp.read_text(encoding="utf-8")
    assert "Tentativa de atualizacao" in texto
    assert "Download concluido" in texto
    assert "SHA-256 conferido com sucesso" in texto
    assert "Ajudante lancado" in texto


def test_log_registra_erro_de_sha(tmp_path: Path, _log_em_tmp: Path) -> None:
    resultado = atualizacao.baixar_e_instalar(
        _atualizacao(),
        _cliente_download(sha_texto="0" * 64 + "  Vertice-Setup-0.12.0.exe\n"),
        executar=lambda caminho: None,
        pasta_temp=tmp_path / "download",
        instalado=True,
    )
    assert resultado.ok is False
    assert "SHA-256 nao confere" in _log_em_tmp.read_text(encoding="utf-8")


def test_limpeza_nao_apaga_download_recente(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    recente = tmp_path / "jarvis-atualizacao-recente"
    antigo = tmp_path / "jarvis-atualizacao-antigo"
    recente.mkdir()
    antigo.mkdir()
    velho = time.time() - 7200
    os.utime(antigo, (velho, velho))
    monkeypatch.setattr(atualizacao.tempfile, "gettempdir", lambda: str(tmp_path))
    atualizacao.limpar_downloads_antigos()
    assert recente.is_dir()
    assert not antigo.exists()


def test_ui_mostra_baixando_desabilitado_sem_clique_duplo() -> None:
    orb = (Path(__file__).resolve().parents[1] / "src" / "jarvis" / "ui" / "orb.html").read_text(
        encoding="utf-8"
    )
    assert 'ocupar(btnAtualizarAgora, "Baixando atualização…")' in orb
    assert "if (atualizando) return;" in orb
    assert "btn.disabled = true;" in orb
    assert "btnAtualizacaoDepois.disabled = true;" in orb
