"""0.24.0: as funções de comércio saíram; sobrou o contador de downloads.

A aba Comércios e o método ``comercio_estado`` não existem mais. O indicador
honesto de downloads do instalador (contagem pública do GitHub, com cache e
falha silenciosa) continua, agora como texto simples na aba Sobre, servido
pelo método ``downloads_estado``.
"""

from __future__ import annotations

import importlib.util
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from jarvis import downloads
from jarvis.ui.api_config import METODOS_PUBLICOS, ApiJs, estado_config
from jarvis.ui.orb_window import ABAS_CONFIG, ORB_HTML

AGORA = datetime(2026, 12, 13, 12, 0)
RAIZ = Path(__file__).resolve().parents[1]


def test_comercio_nao_existe_mais() -> None:
    assert not (RAIZ / "src/jarvis/comercio.py").exists()
    assert not (RAIZ / "src/jarvis/tools/comercio_tools.py").exists()
    assert importlib.util.find_spec("jarvis.comercio") is None
    # Interface: sem aba/painel/método antigos, em nenhum arquivo da UI.
    html = ORB_HTML.read_text(encoding="utf-8")
    for termo in ("comercio", "comércio", "Comércios", "comercios"):
        assert termo not in html
    assert "comercios" not in ABAS_CONFIG
    assert "comercio_estado" not in METODOS_PUBLICOS
    assert "downloads_estado" in METODOS_PUBLICOS
    assert not hasattr(ApiJs, "comercio_estado")


def test_contador_de_downloads_fica_na_aba_sobre() -> None:
    html = ORB_HTML.read_text(encoding="utf-8")
    sobre = html.split('id="cfg-painel-sobre"')[1].split("</section>")[0]
    assert 'id="cfg-downloads"' in sobre
    assert '"Downloads do Jarvis: "' in html
    assert 'api("downloads_estado")' in html
    assert 'if (id === "sobre") atualizarDownloads();' in html


def test_estado_config_traz_downloads_sem_comercio() -> None:
    from jarvis.config import Settings

    estado = estado_config(Settings.from_env(exigir_chave=False), prefs={})
    assert "comercio" not in estado
    assert estado["downloads"] == {"downloads": None}  # sem cache, sem rede


def _releases() -> list[dict[str, Any]]:
    return [
        {
            "tag_name": "v0.24.0",
            "assets": [
                {"name": "Vertice-Setup-0.24.0.exe", "download_count": 40},
                {"name": "Vertice-Setup-0.24.0.exe.sha256.txt", "download_count": 40},
            ],
        },
        {
            "tag_name": "v0.23.0",
            "assets": [{"name": "Vertice-Setup-0.23.0.exe", "download_count": 2}],
        },
    ]


def _cliente(resposta: httpx.Response | Exception) -> httpx.Client:
    def responder(request: httpx.Request) -> httpx.Response:
        assert "api.github.com/repos/theo07119-beep/vertice/releases" in str(request.url)
        if isinstance(resposta, Exception):
            raise resposta
        return resposta

    return httpx.Client(transport=httpx.MockTransport(responder))


def test_downloads_soma_instaladores_e_usa_cache(tmp_path: Path) -> None:
    cliente = _cliente(httpx.Response(200, json=_releases()))
    total = downloads.downloads_instalador(pasta=tmp_path, cliente=cliente, agora=AGORA)
    assert total == 42  # só os .exe, sem o .sha256.txt
    cache = json.loads((tmp_path / "downloads_cache.json").read_text(encoding="utf-8"))
    assert cache["downloads"] == 42
    # Cache fresco: nem chama a API (cliente que explode não é usado).
    explosivo = _cliente(httpx.ConnectError("sem internet"))
    assert (
        downloads.downloads_instalador(
            pasta=tmp_path, cliente=explosivo, agora=AGORA + timedelta(hours=1)
        )
        == 42
    )
    # estado_para_tela sem rede usa só o cache.
    assert downloads.estado_para_tela(pasta=tmp_path) == {"downloads": 42}


def test_downloads_falha_silenciosa_sem_internet(tmp_path: Path) -> None:
    sem_rede = _cliente(httpx.ConnectError("sem internet"))
    # Sem cache e sem internet: None (a tela esconde), sem exceção nem número inventado.
    assert downloads.downloads_instalador(pasta=tmp_path, cliente=sem_rede, agora=AGORA) is None
    assert downloads.estado_para_tela(pasta=tmp_path, cliente=sem_rede, buscar_rede=True) == {
        "downloads": None
    }
    # API fora do ar também não quebra.
    fora = _cliente(httpx.Response(503, json={"message": "indisponível"}))
    assert downloads.downloads_instalador(pasta=tmp_path, cliente=fora, agora=AGORA) is None
    # Formato estranho também não.
    estranho = _cliente(httpx.Response(200, json={"nada": True}))
    assert downloads.downloads_instalador(pasta=tmp_path, cliente=estranho, agora=AGORA) is None


def test_downloads_cache_velho_e_renovado(tmp_path: Path) -> None:
    (tmp_path / "downloads_cache.json").write_text(
        json.dumps({"downloads": 7, "atualizado_em": (AGORA - timedelta(days=2)).isoformat()}),
        encoding="utf-8",
    )
    cliente = _cliente(httpx.Response(200, json=_releases()))
    assert downloads.downloads_instalador(pasta=tmp_path, cliente=cliente, agora=AGORA) == 42
    # Se a renovação falhar, vale o último número conhecido do cache.
    (tmp_path / "downloads_cache.json").write_text(
        json.dumps({"downloads": 7, "atualizado_em": (AGORA - timedelta(days=2)).isoformat()}),
        encoding="utf-8",
    )
    sem_rede = _cliente(httpx.ConnectError("sem internet"))
    assert downloads.downloads_instalador(pasta=tmp_path, cliente=sem_rede, agora=AGORA) == 7


def test_somar_downloads_rejeita_formato_ruim() -> None:
    assert downloads.somar_downloads(None) is None
    assert downloads.somar_downloads([]) is None
    assert (
        downloads.somar_downloads([{"assets": [{"name": "outro.zip", "download_count": 9}]}])
        is None
    )
    assert (
        downloads.somar_downloads(
            [{"assets": [{"name": "Vertice-Setup-1.exe", "download_count": "muitos"}]}]
        )
        is None
    )
