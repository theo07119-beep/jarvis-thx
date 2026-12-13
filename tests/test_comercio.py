"""0.23.0: comércio grátis para todo mundo, sem pagamento nem ativação.

As 13 funções de loja funcionam direto, os dados antigos de ``comercio.json``
continuam valendo e a aba Comércios mostra o indicador honesto de downloads
do instalador (contagem pública do GitHub, com cache e falha silenciosa).
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from jarvis import comercio
from jarvis.tools.comercio_tools import ComercioTools

AGORA = datetime(2026, 12, 13, 12, 0)


def _ferramentas(pasta: Path) -> ComercioTools:
    return ComercioTools(pasta=pasta, agora=lambda: AGORA)


def test_comercio_funciona_sem_ativacao_nenhuma(tmp_path: Path) -> None:
    ferramentas = _ferramentas(tmp_path)
    assert "grátis" in ferramentas.comercio_status_plano()
    assert "cadastrado" in ferramentas.comercio_cadastrar_produto("corte de cabelo", 35.0, 10)
    assert "R$ 35,00" in ferramentas.comercio_preco_produto("corte")
    assert "corte de cabelo" in ferramentas.comercio_listar_produtos()
    ferramentas.comercio_definir_loja(
        nome_loja="Barbearia do Zé", horario="segunda a sábado, das 9h às 19h"
    )
    assert "9h" in ferramentas.comercio_info_loja()
    assert "Agendado" in ferramentas.comercio_agendar_cliente(
        "João", "2026-12-13", "15:30", "corte"
    )
    assert "ocupado" in ferramentas.comercio_agendar_cliente("Maria", "2026-12-13", "15:30")
    assert "João" in ferramentas.comercio_listar_agenda()
    assert "Venda registrada" in ferramentas.comercio_registrar_venda("corte de cabelo", 2)
    assert "R$ 70,00" in ferramentas.comercio_caixa_do_dia()
    assert "corte de cabelo: 8" in ferramentas.comercio_estoque()
    resposta = ferramentas.comercio_resposta_whatsapp("catalogo")
    assert "corte de cabelo: R$ 35,00" in resposta
    assert "cancelado" in ferramentas.comercio_cancelar_agendamento("João", "2026-12-13", "15:30")


def test_estoque_baixo_avisa(tmp_path: Path) -> None:
    ferramentas = _ferramentas(tmp_path)
    ferramentas.comercio_cadastrar_produto("pomada", 25.0, 4)
    resposta = ferramentas.comercio_registrar_venda("pomada", 2)
    assert "estoque de pomada baixo" in resposta
    assert "Estoque baixo" in ferramentas.comercio_estoque()


def test_dados_antigos_com_plano_sao_preservados(tmp_path: Path) -> None:
    antigo = {
        "loja": {"nome": "Loja Antiga", "horario": "9h às 18h", "endereco": "Rua A"},
        "produtos": [{"nome": "barba", "preco": 20.0, "estoque": 5}],
        "agenda": [],
        "vendas": [],
        "plano": {"ativo_ate": "2020-01-01T00:00:00", "codigos_usados": ["x"]},
    }
    (tmp_path / "comercio.json").write_text(json.dumps(antigo), encoding="utf-8")
    ferramentas = _ferramentas(tmp_path)
    # Plano vencido não bloqueia mais nada: é grátis.
    assert "R$ 20,00" in ferramentas.comercio_preco_produto("barba")
    assert "Loja Antiga" in ferramentas.comercio_info_loja()
    estado = comercio.carregar(tmp_path)
    assert estado["produtos"][0]["nome"] == "barba"
    assert "plano" not in estado


def test_sem_pagamento_na_interface_nem_no_codigo() -> None:
    raiz = Path(__file__).resolve().parent.parent
    html = (raiz / "src/jarvis/ui/orb.html").read_text(encoding="utf-8")
    secao = html.split('id="cfg-painel-comercios"')[1].split("</section>")[0]
    assert "Comércios (grátis)" in secao
    assert "Tutorial" in secao
    assert "cfg-comercio-downloads" in secao
    for termo in (" Pix", "19,90", "ativação", "assinatura", "cfg-admin", "Plano Comércios"):
        assert termo not in secao, termo
        assert termo not in html, termo
    for caminho in (
        "src/jarvis/comercio.py",
        "src/jarvis/tools/comercio_tools.py",
        "src/jarvis/persona.py",
        "src/jarvis/ui/api_config.py",
        "pyproject.toml",
        "requirements.txt",
        "packaging/requirements-build.txt",
    ):
        texto = (raiz / caminho).read_text(encoding="utf-8")
        for termo in ("segno", "CHAVE_PIX", "payload_pix", "admin_comercio", "area_reservada"):
            assert termo not in texto, (caminho, termo)
    assert not (raiz / "src/jarvis/admin_comercio.py").exists()
    assert not (raiz / "src/jarvis/ed25519_puro.py").exists()


def _releases() -> list[dict[str, Any]]:
    return [
        {
            "tag_name": "v0.23.0",
            "assets": [
                {"name": "Jarvis-Setup-0.23.0.exe", "download_count": 40},
                {"name": "Jarvis-Setup-0.23.0.exe.sha256.txt", "download_count": 40},
            ],
        },
        {
            "tag_name": "v0.22.2",
            "assets": [{"name": "Jarvis-Setup-0.22.2.exe", "download_count": 2}],
        },
    ]


def _cliente(resposta: httpx.Response | Exception) -> httpx.Client:
    def responder(request: httpx.Request) -> httpx.Response:
        assert "api.github.com/repos/theo07119-beep/jarvis-thx/releases" in str(request.url)
        if isinstance(resposta, Exception):
            raise resposta
        return resposta

    return httpx.Client(transport=httpx.MockTransport(responder))


def test_downloads_soma_instaladores_e_usa_cache(tmp_path: Path) -> None:
    cliente = _cliente(httpx.Response(200, json=_releases()))
    total = comercio.downloads_instalador(pasta=tmp_path, cliente=cliente, agora=AGORA)
    assert total == 42  # só os .exe, sem o .sha256.txt
    cache = json.loads((tmp_path / "downloads_cache.json").read_text(encoding="utf-8"))
    assert cache["downloads"] == 42
    # Cache fresco: nem chama a API (cliente que explode não é usado).
    explosivo = _cliente(httpx.ConnectError("sem internet"))
    assert (
        comercio.downloads_instalador(
            pasta=tmp_path, cliente=explosivo, agora=AGORA + timedelta(hours=1)
        )
        == 42
    )
    # estado_para_tela sem rede usa só o cache.
    assert comercio.estado_para_tela(pasta=tmp_path) == {"gratis": True, "downloads": 42}


def test_downloads_falha_silenciosa_sem_internet(tmp_path: Path) -> None:
    sem_rede = _cliente(httpx.ConnectError("sem internet"))
    # Sem cache e sem internet: None (a tela esconde), sem exceção nem número inventado.
    assert comercio.downloads_instalador(pasta=tmp_path, cliente=sem_rede, agora=AGORA) is None
    assert comercio.estado_para_tela(pasta=tmp_path, cliente=sem_rede, buscar_rede=True) == {
        "gratis": True,
        "downloads": None,
    }
    # API fora do ar também não quebra.
    fora = _cliente(httpx.Response(503, json={"message": "indisponível"}))
    assert comercio.downloads_instalador(pasta=tmp_path, cliente=fora, agora=AGORA) is None
    # Formato estranho também não.
    estranho = _cliente(httpx.Response(200, json={"nada": True}))
    assert comercio.downloads_instalador(pasta=tmp_path, cliente=estranho, agora=AGORA) is None


def test_downloads_cache_velho_e_renovado(tmp_path: Path) -> None:
    (tmp_path / "downloads_cache.json").write_text(
        json.dumps({"downloads": 7, "atualizado_em": (AGORA - timedelta(days=2)).isoformat()}),
        encoding="utf-8",
    )
    cliente = _cliente(httpx.Response(200, json=_releases()))
    assert comercio.downloads_instalador(pasta=tmp_path, cliente=cliente, agora=AGORA) == 42
    # Se a renovação falhar, vale o último número conhecido do cache.
    (tmp_path / "downloads_cache.json").write_text(
        json.dumps({"downloads": 7, "atualizado_em": (AGORA - timedelta(days=2)).isoformat()}),
        encoding="utf-8",
    )
    sem_rede = _cliente(httpx.ConnectError("sem internet"))
    assert comercio.downloads_instalador(pasta=tmp_path, cliente=sem_rede, agora=AGORA) == 7


def test_somar_downloads_rejeita_formato_ruim() -> None:
    assert comercio.somar_downloads(None) is None
    assert comercio.somar_downloads([]) is None
    assert (
        comercio.somar_downloads([{"assets": [{"name": "outro.zip", "download_count": 9}]}])
        is None
    )
    assert (
        comercio.somar_downloads(
            [{"assets": [{"name": "Jarvis-Setup-1.exe", "download_count": "muitos"}]}]
        )
        is None
    )
