"""Testes das ferramentas gerais (tools/geral_tools.py)."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.config import Settings
from jarvis.tools import ToolRegistry, permissoes
from jarvis.tools.geral_tools import GeralTools
from jarvis.tools.security import PathGuard

TEXTO_LONGO = "Este é um texto longo o suficiente para ser resumido pelo Jarvis. " * 3
DESLIGADO = {
    "arquivos": "nenhum",
    "apps": False,
    "internet": False,
    "email": False,
    "outros_drives": False,
}
LIBERADO = {**DESLIGADO, "internet": True, "arquivos": "ler_gravar"}


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(api_key="x", project_root=tmp_path)


@pytest.fixture
def ferramentas(tmp_path: Path, settings: Settings) -> GeralTools:
    # home separado da raiz do projeto: a raiz do projeto é protegida por padrão.
    guard = PathGuard(tmp_path / "projeto", home=tmp_path / "home")
    return GeralTools(settings, guard, gerador=lambda prompt: "TEXTO GERADO")


@pytest.fixture
def casa(tmp_path: Path) -> Path:
    return tmp_path / "home"


def _gerador_falso(chamadas: list[str]):
    def gerar(prompt: str) -> str:
        chamadas.append(prompt)
        return "TEXTO GERADO"

    return gerar


def test_nomes_na_ordem_no_registry(settings: Settings) -> None:
    reg = ToolRegistry(settings, confirm=lambda t, m: False, permissoes_atuais=lambda: LIBERADO)
    nomes = reg.names
    # Geral, depois Memoria; as ferramentas novas (0.16.0) vem antes de Arquivos.
    trecho = nomes[nomes.index("abrir_meu_canal") + 1 : nomes.index("create_folder")]
    assert trecho[:6] == [
        *GeralTools.TOOL_NAMES,
        "lembrar",
        "esquecer",
        "o_que_voce_lembra",
    ]
    assert "registrar_gasto" in trecho and "ativar_tradutor" in trecho


def test_resumir_e_traduzir_bloqueados_com_internet_desligada(settings: Settings) -> None:
    reg = ToolRegistry(settings, confirm=lambda t, m: False, permissoes_atuais=lambda: DESLIGADO)
    for nome in ("resumir_texto", "traduzir"):
        func = reg.get(nome)
        assert func is not None
        args = [TEXTO_LONGO] if nome == "resumir_texto" else [TEXTO_LONGO, "inglês"]
        assert func(*args) == permissoes.mensagem_bloqueio(nome), nome


def test_anotar_bloqueado_com_arquivos_desligados(settings: Settings) -> None:
    reg = ToolRegistry(settings, confirm=lambda t, m: False, permissoes_atuais=lambda: DESLIGADO)
    func = reg.get("anotar")
    assert func is not None
    assert func("comprar pilhas") == permissoes.mensagem_bloqueio("anotar")


def test_resumir_usa_o_gerador(tmp_path: Path, settings: Settings) -> None:
    chamadas: list[str] = []
    guard = PathGuard(tmp_path, home=tmp_path)
    ferramentas = GeralTools(settings, guard, gerador=_gerador_falso(chamadas))
    assert ferramentas.resumir_texto(TEXTO_LONGO) == "TEXTO GERADO"
    assert len(chamadas) == 1 and TEXTO_LONGO[:30] in chamadas[0]


def test_traduzir_usa_o_gerador_com_o_idioma(tmp_path: Path, settings: Settings) -> None:
    chamadas: list[str] = []
    guard = PathGuard(tmp_path, home=tmp_path)
    ferramentas = GeralTools(settings, guard, gerador=_gerador_falso(chamadas))
    assert ferramentas.traduzir(TEXTO_LONGO, "inglês") == "TEXTO GERADO"
    assert len(chamadas) == 1 and "inglês" in chamadas[0] and TEXTO_LONGO[:30] in chamadas[0]


def test_resumir_texto_vazio_curto_e_longo(ferramentas: GeralTools) -> None:
    assert "texto" in ferramentas.resumir_texto("   ").lower()
    assert "curto" in ferramentas.resumir_texto("oi, tudo bem?")
    assert "comprido" in ferramentas.resumir_texto("x" * 20_001)


def test_traduzir_sem_idioma_e_texto_vazio(ferramentas: GeralTools) -> None:
    assert "idioma" in ferramentas.traduzir(TEXTO_LONGO, "   ").lower()
    assert "texto" in ferramentas.traduzir("   ", "inglês").lower()


def test_gerador_que_quebra_nao_derruba_a_ferramenta(tmp_path: Path, settings: Settings) -> None:
    def quebra(_prompt: str) -> str:
        raise RuntimeError("sem internet")

    guard = PathGuard(tmp_path, home=tmp_path)
    ferramentas = GeralTools(settings, guard, gerador=quebra)
    assert "IA" in ferramentas.resumir_texto(TEXTO_LONGO)
    assert "IA" in ferramentas.traduzir(TEXTO_LONGO, "espanhol")


def test_anotar_cria_o_arquivo_com_data_e_hora(casa: Path, ferramentas: GeralTools) -> None:
    resposta = ferramentas.anotar("comprar pilhas para o controle")
    assert "Anotado" in resposta
    arquivo = casa / "Documents" / "Jarvis" / "anotacoes.md"
    assert arquivo.is_file()
    conteudo = arquivo.read_text(encoding="utf-8")
    assert "comprar pilhas para o controle" in conteudo
    assert "[" in conteudo and "]" in conteudo  # data e hora


def test_anotar_acrescenta_sem_apagar_o_que_ja_tinha(casa: Path, ferramentas: GeralTools) -> None:
    ferramentas.anotar("primeira anotação")
    ferramentas.anotar("segunda anotação")
    arquivo = casa / "Documents" / "Jarvis" / "anotacoes.md"
    conteudo = arquivo.read_text(encoding="utf-8")
    assert "primeira anotação" in conteudo
    assert "segunda anotação" in conteudo


def test_anotar_nota_vazia(ferramentas: GeralTools) -> None:
    assert "anotação" in ferramentas.anotar("   ").lower()
