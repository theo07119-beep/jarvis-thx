"""0.21.0: 24 funcoes novas (150 no total) e camera leve para PC fraco."""

from __future__ import annotations

import json
import random
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from jarvis import camera
from jarvis.camera import CapturaCamera, GerenciadorCamera
from jarvis.tools import permissoes
from jarvis.tools.novidades_tools import NovidadesTools


def _settings() -> SimpleNamespace:
    return SimpleNamespace(cidade="Goiânia")


def _transporte(respostas: dict[str, httpx.Response]) -> httpx.MockTransport:
    def responder(request: httpx.Request) -> httpx.Response:
        for trecho, resposta in respostas.items():
            if trecho in str(request.url):
                return resposta
        return httpx.Response(404)

    return httpx.MockTransport(responder)


def _tools(**kwargs: object) -> NovidadesTools:
    kwargs.setdefault("aleatorio", random.Random(7))
    kwargs.setdefault("agora", lambda: datetime(2026, 12, 13, 9, 0))
    return NovidadesTools(_settings(), **kwargs)  # type: ignore[arg-type]


def test_sao_24_funcoes_novas_todas_na_lista_fechada() -> None:
    assert len(NovidadesTools.TOOL_NAMES) == 24
    assert len(set(NovidadesTools.TOOL_NAMES)) == 24
    for nome in NovidadesTools.TOOL_NAMES:
        assert nome in permissoes.EXIGENCIAS, nome
        assert nome in permissoes.NOMES_AMIGAVEIS, nome


def test_total_de_funcoes_e_200() -> None:
    from jarvis.config import Settings
    from jarvis.tools import ToolRegistry

    registro = ToolRegistry(Settings(api_key="teste"), permissoes_atuais=lambda: {})
    assert len(registro.names) == 241
    assert len(set(registro.names)) == 241
    for nome in NovidadesTools.TOOL_NAMES:
        assert nome in registro.names


def test_permissoes_das_novidades() -> None:
    tudo = {
        "arquivos": "ler_gravar_excluir",
        "apps": True,
        "internet": True,
        "email": True,
        "outros_drives": False,
    }
    nada: dict[str, object] = {}
    assert permissoes.permitido("rotina_modo_jogo", tudo)
    assert not permissoes.permitido("rotina_modo_jogo", nada)
    assert not permissoes.permitido("limpar_temporarios", {"arquivos": "ler_gravar"})
    assert permissoes.permitido("limpar_temporarios", tudo)
    assert permissoes.permitido("fase_da_lua", nada)  # local: sempre liberada
    assert not permissoes.permitido("taxa_selic", nada)


def test_rotinas_estudo_jogo_e_boa_noite(tmp_path: Path) -> None:
    abertos: list[str] = []
    tools = _tools(
        abrir_app=lambda nome: abertos.append(nome) or f"{nome} aberto.",
        iniciar_pomodoro=lambda: "Pomodoro de foco iniciado.",
        pasta=tmp_path,
    )
    estudo = tools.rotina_modo_estudo("matemática")
    assert "Modo estudo de matemática" in estudo and "Pomodoro" in estudo
    jogo = tools.rotina_modo_jogo("steam")
    assert "Modo jogo" in jogo and "Saúde do PC" in jogo
    assert abertos == ["bloco de notas", "steam"]
    (tmp_path / "lembretes.json").write_text(
        json.dumps(
            {
                "lembretes": [
                    {"texto": "prova de história", "vence_em": "2026-12-14T08:00:00"},
                ]
            }
        ),
        encoding="utf-8",
    )
    assert "prova de história" in tools.rotina_boa_noite()


def test_saude_disco_e_processos_com_mock(tmp_path: Path) -> None:
    tools = _tools(
        disco=tmp_path,
        sistema=lambda: {
            "cpu_pct": 35.0,
            "ram_usada": 4e9,
            "ram_total": 8e9,
            "bateria_pct": 80,
            "na_tomada": True,
        },
        processos=lambda: [("chrome.exe", 500.0), ("chrome.exe", 300.0), ("code.exe", 900.0)],
    )
    saude = tools.saude_do_pc()
    assert "35%" in saude and "bateria em 80%" in saude
    assert "livres" in tools.uso_de_disco()
    pesados = tools.processos_pesados()
    assert pesados.index("code.exe") < pesados.index("chrome.exe")  # ordenado
    assert "800 MB" in pesados  # chrome somado


def test_limpar_temporarios_so_na_pasta_temp(tmp_path: Path) -> None:
    temp = tmp_path / "Temp"
    temp.mkdir()
    (temp / "lixo.tmp").write_bytes(b"x" * 2048)
    sub = temp / "sub"
    sub.mkdir()
    (sub / "a.tmp").write_bytes(b"y" * 1024)
    documento = tmp_path / "documento.txt"
    documento.write_text("importante", encoding="utf-8")
    tools = _tools(pastas_temp=[temp])
    resposta = tools.limpar_temporarios()
    assert "liberei" in resposta
    assert list(temp.iterdir()) == []
    assert documento.exists()  # documento nunca e tocado
    assert "já estão vazias" in tools.limpar_temporarios()


def test_rede_com_mock_e_falha_honesta() -> None:
    rss = (
        "<rss><channel><item><title>IA nova chega ao Brasil</title></item>"
        "<item><title>Chip mais rápido é lançado</title></item></channel></rss>"
    )
    transporte = _transporte(
        {
            "tecnologia": httpx.Response(200, text=rss),
            "bcb.gov.br": httpx.Response(200, json=[{"data": "12/12/2026", "valor": "15,00"}]),
            "cloudflare": httpx.Response(200, content=b"x" * 2_000_000),
            "geocoding": httpx.Response(
                200,
                json={"results": [{"name": "Goiânia", "latitude": -16.68, "longitude": -49.25}]},
            ),
            "forecast": httpx.Response(
                200,
                json={"daily": {"sunrise": ["2026-12-13T05:40"], "sunset": ["2026-12-13T18:55"]}},
            ),
            "air-quality": httpx.Response(200, json={"current": {"european_aqi": 35}}),
        }
    )
    relogio = iter([0.0, 1.0])
    tools = _tools(transporte=transporte, relogio=lambda: next(relogio))
    assert "IA nova" in tools.manchetes_tecnologia()
    assert "15% ao ano" in tools.taxa_selic()
    assert "16 Mbps" in tools.velocidade_internet()
    assert "05:40" in tools.nascer_do_sol()
    assert "razoável" in tools.qualidade_do_ar()
    sem_rede = _tools(transporte=_transporte({}))
    assert "não consegui" in sem_rede.taxa_selic()
    assert "não consegui" in sem_rede.velocidade_internet()


def test_abrir_sites_e_musica() -> None:
    urls: list[str] = []
    tools = _tools(abrir=urls.append)
    assert "Spotify" in tools.tocar_musica("lofi beats")
    assert "WhatsApp" in tools.abrir_whatsapp_web()
    assert "Gmail" in tools.abrir_gmail()
    assert "Maps" in tools.abrir_maps("praia de Ipanema")
    assert urls[0].startswith("https://open.spotify.com/search/")
    assert urls[1] == "https://web.whatsapp.com"
    assert "Qual música" in tools.tocar_musica("")


def test_diversao_local() -> None:
    tools = _tools()
    pergunta = tools.quiz_pergunta()
    assert "Pergunta do quiz" in pergunta
    certa = tools._quiz_atual[1]  # noqa: SLF001
    assert "Isso mesmo" in tools.quiz_pergunta(certa)
    assert "Fato do espaço" in tools.fato_do_espaco()
    assert "Desafio leve" in tools.desafio_fitness_leve()
    assert "omelete" in tools.receita_rapida("tenho ovo e queijo")
    assert "desenhe" in tools.ideia_de_desenho()
    assert "lua" in tools.fase_da_lua()
    assert "Thx" in tools.gerador_nome_usuario("thx")


# ------------------------------------------------------------------ camera leve
def test_camera_modo_leve_e_o_padrao() -> None:
    assert camera.normalizar_qualidade(None) == "leve"
    assert camera.normalizar_qualidade("inventado") == "leve"
    captura = CapturaCamera(fabrica_grafo=lambda: None)  # type: ignore[arg-type,return-value]
    assert captura.qualidade == "leve"
    assert captura._nivel == 0  # comeca no degrau mais leve (512px/320px)  # noqa: SLF001
    assert captura._intervalo_s == pytest.approx(0.2)  # previa ~5fps (leve)  # noqa: SLF001
    gerenciador = GerenciadorCamera(carregar_preferencia=lambda: False)
    assert gerenciador.estado()["camera_qualidade"] == "leve"


def test_camera_adaptativa_desce_espaca_e_sobe_ate_o_teto_do_modo() -> None:
    captura = CapturaCamera(fabrica_grafo=lambda: None, qualidade="leve")  # type: ignore[arg-type,return-value]
    # Rapido por varios quadros: sobe um degrau, mas nunca passa do teto do Leve.
    for _ in range(camera.QUADROS_RAPIDOS_PARA_SUBIR * 3):
        captura._ajustar_qualidade(0.001)  # noqa: SLF001
    assert captura._nivel == 1  # noqa: SLF001
    # Lento: desce na hora e espaca a previa.
    intervalo_antes = captura._intervalo_s  # noqa: SLF001
    captura._ajustar_qualidade(camera.CODIFICACAO_LENTA_S + 0.1)  # noqa: SLF001
    assert captura._nivel == 0  # noqa: SLF001
    assert captura._intervalo_s > intervalo_antes  # noqa: SLF001
    normal = CapturaCamera(fabrica_grafo=lambda: None, qualidade="normal")  # type: ignore[arg-type,return-value]
    assert normal._nivel == 1  # noqa: SLF001
    for _ in range(camera.QUADROS_RAPIDOS_PARA_SUBIR):
        normal._ajustar_qualidade(0.001)  # noqa: SLF001
    assert normal._nivel == 2  # Normal chega ao degrau cheio  # noqa: SLF001
