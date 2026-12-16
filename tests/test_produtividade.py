"""Testes das ferramentas de produtividade embutida (0.26.0)."""

from __future__ import annotations

import random

from jarvis.tools.produtividade_tools import ProdutividadeTools


def _tools(tmp_path):
    return ProdutividadeTools(pasta=tmp_path, aleatorio=random.Random(7))


def test_notas_ciclo_completo(tmp_path):
    tools = _tools(tmp_path)
    assert "Nota guardada" in tools.criar_nota("comprar pilha", titulo="casa")
    assert "comprar pilha" in tools.listar_notas()
    assert "Achei 1" in tools.buscar_nota("pilha")
    assert "apagada" in tools.apagar_nota(numero=1)
    assert "Nenhuma nota" in tools.listar_notas()


def test_diario_e_rotinas(tmp_path):
    tools = _tools(tmp_path)
    assert "diário" in tools.registrar_diario("hoje desenhei um robô")
    assert "desenhei" in tools.ler_diario()
    assert "criada" in tools.criar_rotina("manhã", "alongar, café, estudar")
    assert "manhã" in tools.listar_rotinas()
    assert "alongar" in tools.executar_rotina("manhã")
    assert "apagada" in tools.apagar_rotina("manhã")


def test_copiados_habilidades_decisao_backup(tmp_path):
    tools = _tools(tmp_path)
    assert "Guardado" in tools.salvar_copiado("link importante")
    assert "link importante" in tools.listar_copiados()
    assert "Calendário" in tools.habilidades()
    assert "marca reunião" in tools.habilidades("calendário")
    assert "Sorteio" in tools.decidir_por_mim("pizza ou hambúrguer")
    assert "Backup pronto" in tools.backup_dados()
    assert list((tmp_path / "backup").rglob("*.json"))


def test_plano_do_dia_sem_calendario_nao_trava(tmp_path):
    tools = _tools(tmp_path)
    texto = tools.plano_do_dia()
    assert "tarefa" in texto.lower()
