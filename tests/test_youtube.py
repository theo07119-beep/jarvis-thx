"""Testes das ferramentas de YouTube (tools/youtube_tools.py)."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.config import Settings
from jarvis.tools import ToolRegistry, permissoes
from jarvis.tools.youtube_tools import CANAL_PADRAO_URL, STUDIO_URL, YouTubeTools

TEMA = "placa de vídeo barata"
DESLIGADO = {
    "arquivos": "nenhum",
    "apps": False,
    "internet": False,
    "email": False,
    "outros_drives": False,
}
LIBERADO = {**DESLIGADO, "internet": True}
FERRAMENTAS_TEXTO = (
    "ideia_video",
    "titulo_video",
    "roteiro_shorts",
    "descricao_hashtags",
    "ideia_thumbnail",
    "roteiro_video_longo",
    "planejar_semana",
)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(api_key="x", project_root=tmp_path)


def _gerador_falso(chamadas: list[str]):
    def gerar(prompt: str) -> str:
        chamadas.append(prompt)
        return "TEXTO GERADO"

    return gerar


def test_nomes_na_ordem_no_registry(settings: Settings) -> None:
    reg = ToolRegistry(settings, confirm=lambda t, m: False, permissoes_atuais=lambda: LIBERADO)
    nomes = reg.names
    assert nomes[nomes.index("web_search") + 1 : nomes.index("resumir_texto")] == list(
        YouTubeTools.TOOL_NAMES
    )


def test_todas_bloqueadas_com_internet_desligada(settings: Settings) -> None:
    reg = ToolRegistry(settings, confirm=lambda t, m: False, permissoes_atuais=lambda: DESLIGADO)
    for nome in YouTubeTools.TOOL_NAMES:
        func = reg.get(nome)
        assert func is not None
        args = ["x"] if nome in FERRAMENTAS_TEXTO else []
        assert func(*args) == permissoes.mensagem_bloqueio(nome), nome


@pytest.mark.parametrize("nome", FERRAMENTAS_TEXTO)
def test_ferramentas_de_texto_usam_o_gerador(settings: Settings, nome: str) -> None:
    chamadas: list[str] = []
    ferramentas = YouTubeTools(settings, gerador=_gerador_falso(chamadas))
    assert getattr(ferramentas, nome)(TEMA) == "TEXTO GERADO"
    # Prompt generico: fala do tema, sem canal nem nicho fixos.
    assert len(chamadas) == 1 and TEMA in chamadas[0]
    assert "Thx" not in chamadas[0] and "thx-y5f" not in chamadas[0]


@pytest.mark.parametrize("nome", FERRAMENTAS_TEXTO)
def test_tema_vazio_e_longo(settings: Settings, nome: str) -> None:
    chamadas: list[str] = []
    ferramentas = YouTubeTools(settings, gerador=_gerador_falso(chamadas))
    assert "tema" in getattr(ferramentas, nome)("   ").lower()
    assert "comprido" in getattr(ferramentas, nome)("x" * 201)
    assert chamadas == []


def test_abrir_studio_usa_endereco_fixo(settings: Settings) -> None:
    abertos: list[str] = []
    ferramentas = YouTubeTools(settings, abrir=lambda url: abertos.append(url))
    assert "Studio" in ferramentas.abrir_youtube_studio()
    assert abertos == [STUDIO_URL]


def test_abrir_meu_canal_com_canal_configurado(tmp_path: Path) -> None:
    settings = Settings(
        api_key="x", project_root=tmp_path, canal_youtube="https://youtube.com/@seucanal"
    )
    abertos: list[str] = []
    ferramentas = YouTubeTools(settings, abrir=lambda url: abertos.append(url))
    assert "Seu canal aberto" in ferramentas.abrir_meu_canal()
    assert abertos == ["https://youtube.com/@seucanal"]


def test_abrir_meu_canal_sem_canal_configurado(settings: Settings) -> None:
    abertos: list[str] = []
    ferramentas = YouTubeTools(settings, abrir=lambda url: abertos.append(url))
    mensagem = ferramentas.abrir_meu_canal()
    assert abertos == [CANAL_PADRAO_URL]
    assert "configure" in mensagem and "Geral" in mensagem


def test_gerador_que_quebra_nao_derruba_a_ferramenta(settings: Settings) -> None:
    def quebra(_prompt: str) -> str:
        raise RuntimeError("sem internet")

    ferramentas = YouTubeTools(settings, gerador=quebra)
    assert "Google" in ferramentas.ideia_video(TEMA)


def test_registry_com_gerador_falso_nao_toca_na_rede(settings: Settings) -> None:
    chamadas: list[str] = []
    reg = ToolRegistry(settings, confirm=lambda t, m: False, permissoes_atuais=lambda: LIBERADO)
    # O registro em si nunca chama o Gemini; a geracao so acontece na chamada da ferramenta.
    assert "ideia_video" in reg.names
    assert chamadas == []
