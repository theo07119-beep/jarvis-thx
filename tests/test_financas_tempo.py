"""Testes das ferramentas de financas e de tempo (pasta temporaria, apito falso)."""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from pathlib import Path

from jarvis.tools.financas_tools import DICAS_FIXAS, FinancasTools
from jarvis.tools.tempo_tools import TempoTools


def _esperar(condicao, limite: float = 3.0) -> bool:
    fim = time.monotonic() + limite
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.02)
    return condicao()


# -- financas ------------------------------------------------------------


def test_registrar_e_resumo(tmp_path: Path) -> None:
    financas = FinancasTools(pasta=tmp_path)
    assert "R$ 50,00" in financas.registrar_ganho(50, "mesada")
    assert "R$ 25,50" in financas.registrar_gasto(25.5, "lanche")
    assert "R$ 10,00" in financas.registrar_gasto(10, "figurinhas")
    resumo = financas.resumo_financeiro()
    assert "R$ 50,00" in resumo
    assert "R$ 35,50" in resumo
    assert "Saldo: R$ 14,50" in resumo
    assert "lanche" in resumo  # maior gasto
    assert "R$ 14,50" in financas.resumo_financeiro("tudo")


def test_valor_invalido_nao_grava(tmp_path: Path) -> None:
    financas = FinancasTools(pasta=tmp_path)
    assert "maior que zero" in financas.registrar_gasto(0, "nada")
    assert "maior que zero" in financas.registrar_ganho(-5, "nada")
    assert "maior que zero" in financas.registrar_gasto(2_000_000, "carro")
    assert "descrição" in financas.registrar_gasto(10, "  ")
    assert "nada anotado" in financas.resumo_financeiro()


def test_meta_no_resumo(tmp_path: Path) -> None:
    financas = FinancasTools(pasta=tmp_path)
    assert "R$ 300,00" in financas.definir_meta_economia(300, "teclado novo")
    financas.registrar_ganho(150, "mesada")
    resumo = financas.resumo_financeiro()
    assert "teclado novo" in resumo
    assert "50%" in resumo
    assert "Faltam R$ 150,00" in resumo
    financas.registrar_ganho(200, "presente")
    assert "já foi alcançada" in financas.resumo_financeiro()


def test_dicas_com_gerador_falso(tmp_path: Path) -> None:
    prompts: list[str] = []

    def gerador(prompt: str) -> str:
        prompts.append(prompt)
        return "Dica um. Dica dois. Dica três."

    financas = FinancasTools(pasta=tmp_path, gerador=gerador)
    financas.registrar_ganho(100, "mesada")
    assert financas.dicas_financeiras() == "Dica um. Dica dois. Dica três."
    assert "R$ 100,00" in prompts[0]
    assert "Nunca prometa rendimento" in prompts[0]


def test_dicas_sem_gerador_usa_locais(tmp_path: Path) -> None:
    def gerador_quebrado(prompt: str) -> str | None:
        raise RuntimeError("sem internet")

    quebrado = FinancasTools(pasta=tmp_path, gerador=gerador_quebrado)
    assert quebrado.dicas_financeiras() == DICAS_FIXAS
    vazio = FinancasTools(pasta=tmp_path, gerador=lambda p: None)
    assert vazio.dicas_financeiras() == DICAS_FIXAS
    # Sem gerador injetado e sem o modulo de provedores: cai nas dicas locais.
    assert FinancasTools(pasta=tmp_path).dicas_financeiras() == DICAS_FIXAS


# -- tempo: timer e cronometro -------------------------------------------


def test_timer_curto_apita_e_lista(tmp_path: Path) -> None:
    apitos: list[str] = []
    tempo = TempoTools(pasta=tmp_path, tocar=apitos.append)
    assert "forno" in tempo.criar_timer(0.01, "forno")  # 0,6 segundo
    assert "forno" in tempo.listar_timers()
    assert _esperar(lambda: bool(apitos))
    assert "forno" in apitos[0]
    assert "já acabou" in tempo.listar_timers()


def test_timer_cancelar_e_invalido(tmp_path: Path) -> None:
    tempo = TempoTools(pasta=tmp_path, tocar=lambda: None)
    assert "24 horas" in tempo.criar_timer(0)
    tempo.criar_timer(10, "estudo")
    assert "cancelado" in tempo.cancelar_timer("estudo")
    assert "Nenhum timer" in tempo.listar_timers()
    assert "Não achei" in tempo.cancelar_timer("estudo")


def test_cronometro_com_relogio_falso(tmp_path: Path) -> None:
    relogio = [datetime(2026, 12, 12, 10, 0, 0)]
    tempo = TempoTools(pasta=tmp_path, agora=lambda: relogio[0], tocar=lambda: None)
    assert "não está rodando" in tempo.ver_cronometro()
    tempo.iniciar_cronometro()
    relogio[0] += timedelta(minutes=2, seconds=30)
    assert "2 minutos e 30 segundos" in tempo.ver_cronometro()
    relogio[0] += timedelta(seconds=30)
    assert "3 minutos" in tempo.parar_cronometro()
    assert "não estava rodando" in tempo.parar_cronometro()


# -- tempo: lembretes ------------------------------------------------------


def test_lembrete_grava_lista_apaga_e_sobrevive(tmp_path: Path) -> None:
    tempo = TempoTools(pasta=tmp_path, tocar=lambda: None)
    resposta = tempo.criar_lembrete("tomar água", 30)
    assert "tomar água" in resposta
    assert "só toca com o Jarvis aberto" in resposta
    assert "tomar água" in tempo.listar_lembretes()
    # Nova instancia (fechou e abriu o Jarvis) enxerga o lembrete salvo.
    outro = TempoTools(pasta=tmp_path, tocar=lambda: None)
    assert "tomar água" in outro.listar_lembretes()
    assert "apagado" in outro.apagar_lembrete("água")
    assert "Nenhum lembrete" in outro.listar_lembretes()
    assert "Não achei" in outro.apagar_lembrete("água")


def test_lembrete_vencido_apita(tmp_path: Path) -> None:
    apitos: list[str] = []
    tempo = TempoTools(pasta=tmp_path, tocar=apitos.append)
    tempo.criar_lembrete("esticar as pernas", 0.01)  # 0,6 segundo
    assert _esperar(lambda: bool(apitos))
    assert "esticar as pernas" in apitos[0]
    assert "Nenhum lembrete pendente" in tempo.listar_lembretes()


# -- tempo: pomodoro -------------------------------------------------------


def test_pomodoro_status_fases_e_parar(tmp_path: Path) -> None:
    apitos: list[str] = []
    tempo = TempoTools(pasta=tmp_path, tocar=apitos.append, foco_s=0.3, pausa_s=0.3)
    assert "Nenhum pomodoro" in tempo.status_pomodoro()
    assert "ciclo 1 de 2" in tempo.iniciar_pomodoro(2)
    status = tempo.status_pomodoro()
    assert "ciclo 1 de 2" in status and "foco" in status
    assert _esperar(lambda: "pausa" in tempo.status_pomodoro())
    assert apitos  # apitou na troca de fase
    assert "parado" in tempo.parar_pomodoro()
    assert "Nenhum pomodoro" in tempo.status_pomodoro()
    assert "não estava rodando" in tempo.parar_pomodoro()
    assert "1 até 12" in tempo.iniciar_pomodoro(99)
