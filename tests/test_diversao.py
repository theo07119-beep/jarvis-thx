"""Testes das ferramentas de diversao e utilidades rapidas (0.17.0)."""

from __future__ import annotations

import random
import re

from jarvis.tools import permissoes
from jarvis.tools.diversao_tools import DiversaoTools


def _ferramentas() -> DiversaoTools:
    return DiversaoTools(random.Random(42))


def test_todas_registradas_na_lista_fechada() -> None:
    for nome in DiversaoTools.TOOL_NAMES:
        assert nome in permissoes.EXIGENCIAS, nome
        assert hasattr(DiversaoTools, nome), nome
    assert len(DiversaoTools.TOOL_NAMES) == 30


def test_diversao_sempre_liberada_e_bloquear_pede_apps() -> None:
    desligado = permissoes.normalizar(None)
    for nome in DiversaoTools.TOOL_NAMES:
        if nome == "bloquear_tela":
            assert not permissoes.permitido(nome, desligado)
            assert permissoes.permitido(nome, {**desligado, "apps": True})
        else:
            assert permissoes.permitido(nome, desligado), nome


def test_aleatorios() -> None:
    f = _ferramentas()
    assert "CARA" in f.cara_ou_coroa() or "COROA" in f.cara_ou_coroa()
    assert "saiu" in f.rolar_dado(20)
    assert "Total:" in f.rolar_dado(6, 2)
    assert "sorteado" in f.numero_aleatorio(5, 5)
    assert "5" in f.numero_aleatorio(5, 5)
    assert "escolhido foi:" in f.sortear_nome("Ana, Bruno, Carla")
    assert "pelo menos dois" in f.sortear_nome("Ana")
    assert f.contar_piada()
    assert "Resposta secreta:" in f.charada()
    assert f.fato_curioso().startswith("Fato curioso")
    assert f.trava_lingua()
    assert f.frase_motivacional()
    assert f.desafio_video().startswith("Desafio de v")
    assert f.ideia_e_se().startswith("E se")


def test_pedra_papel_tesoura() -> None:
    f = _ferramentas()
    assert "Escolha pedra" in f.pedra_papel_tesoura("lagarto")
    resultado = f.pedra_papel_tesoura("pedra")
    assert "pedra" in resultado
    assert any(p in resultado for p in ("venceu", "Empate", "venci"))


def test_senha_forte_nao_salva() -> None:
    f = _ferramentas()
    resposta = f.gerar_senha(20)
    senha = re.search(r"gerada, senhor: (\S+)", resposta)
    assert senha is not None and len(senha.group(1)) == 20
    assert "não salvei" in resposta
    assert len(re.search(r"gerada, senhor: (\S+)", f.gerar_senha(2)).group(1)) == 8


def test_texto_e_cores() -> None:
    f = _ferramentas()
    assert "3 palavra(s)" in f.contar_texto("um dois tres")
    assert f.inverter_texto("abc").endswith("cba")
    assert f.transformar_texto("oi", "maiusculas") == "OI"
    assert f.transformar_texto("OI", "minusculas") == "oi"
    assert f.transformar_texto("oi mundo", "titulo") == "Oi Mundo"
    assert "A-B-C" in f.soletrar("abc")
    assert "#" in f.sortear_cor()
    assert f.paleta_cores().count("#") == 5
    assert "texto" in f.contar_texto("   ").lower()


def test_datas_e_contas() -> None:
    f = _ferramentas()
    assert "13 anos" in f.calcular_idade("14/02/2013")
    assert "13 anos" in f.calcular_idade("14 de fevereiro de 2013")
    assert "data" in f.calcular_idade("banana").lower()
    assert "Faltam" in f.dias_ate("25/12/2099")
    assert "já passou" in f.dias_ate("01/01/2020")
    assert "cai numa" in f.dia_da_semana("25/12/2026")
    assert "IMC é 17,6" in f.calcular_imc(45, 1.60)
    assert "IMC é 17,6" in f.calcular_imc(45, 160)
    assert "vale 15" in f.regra_de_tres(2, 10, 3)
    assert "é 30" in f.porcentagem(15, 200)
    assert "média de 3 nota(s) é 8,17" in f.media_notas("8, 7,5, 9")
    assert "7 x 7 = 49" in f.tabuada(7)


def test_estudos_e_canal() -> None:
    f = _ferramentas()
    palavra = f.palavra_ingles_do_dia()
    assert "Palavra do dia" in palavra and "significa" in palavra
    assert palavra == f.palavra_ingles_do_dia()  # mesma palavra o dia todo
    nomes = f.nome_de_canal("tech")
    assert "Tech" in nomes and nomes.count(",") >= 4
    assert f.nome_de_canal()


def test_bloquear_tela_fora_do_windows() -> None:
    import sys

    if sys.platform != "win32":
        assert "Windows" in _ferramentas().bloquear_tela()
