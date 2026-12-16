"""Calendario proprio local (calendario.py) e suas ferramentas de voz."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest

from jarvis import calendario as cal
from jarvis.calendario import Calendario
from jarvis.tools.calendario_tools import CalendarioTools

AGORA = datetime(2026, 12, 16, 14, 0)  # quarta-feira


@pytest.fixture
def calendario(tmp_path: Path) -> Calendario:
    return Calendario(tmp_path / "calendario.json")


@pytest.fixture
def tools(tmp_path: Path) -> CalendarioTools:
    return CalendarioTools(caminho=tmp_path / "calendario.json", agora=lambda: AGORA)


# --------------------------------------------------------------------- CRUD


def test_criar_obter_e_persistir(calendario: Calendario, tmp_path: Path) -> None:
    evento = calendario.criar(
        "Dentista",
        "20/12/2026 15:00",
        local="Centro",
        descricao="Levar a carteirinha",
        categoria="saúde",
        cor="verde",
        lembrete_minutos_antes=30,
    )
    assert evento["inicio"] == "2026-12-20T15:00:00"
    assert evento["fim"] == "2026-12-20T16:00:00"  # padrao: 1 hora
    assert evento["dia_inteiro"] is False
    assert len(evento["id"]) == 8

    relido = Calendario(tmp_path / "calendario.json")
    assert relido.obter(evento["id"])["titulo"] == "Dentista"
    dados = json.loads((tmp_path / "calendario.json").read_text(encoding="utf-8"))
    assert dados["versao"] == 1 and len(dados["eventos"]) == 1
    # escrita atomica: nao sobra temporario na pasta
    assert [p.name for p in tmp_path.iterdir()] == ["calendario.json"]


def test_criar_dia_inteiro_e_validacoes(calendario: Calendario) -> None:
    feriado = calendario.criar("Feriado", "25/12/2026", dia_inteiro=True)
    assert feriado["inicio"] == "2026-12-25T00:00:00"
    assert feriado["fim"] == "2026-12-26T00:00:00"  # fim exclusivo

    with pytest.raises(ValueError):
        calendario.criar("", "20/12/2026 15:00")
    with pytest.raises(ValueError):
        calendario.criar("X", "data torta")
    with pytest.raises(ValueError):
        calendario.criar("X", "20/12/2026 15:00", fim="20/12/2026 14:00")
    with pytest.raises(ValueError):
        calendario.criar("X", "20/12/2026 15:00", repeticao="quinzenal")
    with pytest.raises(ValueError):
        calendario.criar("X", "20/12/2026 15:00", lembrete_minutos_antes=-5)
    assert len(calendario.listar_todos()) == 1  # nada invalido entrou


def test_editar_e_apagar(calendario: Calendario) -> None:
    evento = calendario.criar("Aula", "2026-12-17T10:00", local="Escola")
    novo = calendario.editar(evento["id"], titulo="Aula de piano", local=None)
    assert novo is not None
    assert novo["titulo"] == "Aula de piano" and novo["local"] == ""
    assert novo["id"] == evento["id"] and novo["criado_em"] == evento["criado_em"]

    assert calendario.editar("naoexiste", titulo="X") is None
    with pytest.raises(ValueError):
        calendario.editar(evento["id"], campo_torto=1)

    assert calendario.apagar(evento["id"]) is True
    assert calendario.apagar(evento["id"]) is False
    assert calendario.listar_todos() == []


def test_buscar_ignora_acento_e_caso(calendario: Calendario) -> None:
    calendario.criar("Reunião da escola", "18/12/2026 09:00", local="Auditório")
    calendario.criar("Futebol", "19/12/2026 16:00")
    assert [e["titulo"] for e in calendario.buscar("reuniao")] == ["Reunião da escola"]
    assert [e["titulo"] for e in calendario.buscar("AUDITORIO")] == ["Reunião da escola"]
    assert calendario.buscar("nada disso") == []
    assert calendario.buscar("") == []


# ---------------------------------------------------------------- repeticoes


def test_repeticao_semanal_com_ate_inclusivo(calendario: Calendario) -> None:
    calendario.criar(
        "Treino",
        "16/12/2026 18:00",
        repeticao="semanal",
        repetir_ate="06/01/2027",  # quarta: a ocorrencia desse dia entra
    )
    ocorrencias = calendario.listar_periodo("2026-12-01", "2027-02-01")
    assert [o["inicio"][:10] for o in ocorrencias] == [
        "2026-12-16",
        "2026-12-23",
        "2026-12-30",
        "2027-01-06",
    ]
    assert all(o["serie_id"] == o["id"] for o in ocorrencias)


def test_repeticao_diaria_mensal_anual_e_intervalo(calendario: Calendario) -> None:
    calendario.criar("Remédio", "2026-12-16T08:00", repeticao="diária", repetir_ate="2026-12-18")
    calendario.criar("Aluguel", "2026-01-31T09:00", repeticao="mensal", repetir_ate="2026-04-30")
    calendario.criar(
        "Aniversário", "2024-02-29", dia_inteiro=True, repeticao="anual", repetir_ate="2028-12-31"
    )
    calendario.criar(
        "Faxina",
        "2026-12-07T10:00",
        repeticao="semanal",
        repeticao_intervalo=2,
        repetir_ate="2027-01-31",
    )
    por_titulo: dict[str, list[str]] = {}
    for ocorrencia in calendario.listar_periodo("2024-01-01", "2029-01-01", limite=500):
        por_titulo.setdefault(ocorrencia["titulo"], []).append(ocorrencia["inicio"][:10])
    assert por_titulo["Remédio"] == ["2026-12-16", "2026-12-17", "2026-12-18"]
    # 31/01 mensal prende no fim de fevereiro e volta ao dia 31
    assert por_titulo["Aluguel"] == ["2026-01-31", "2026-02-28", "2026-03-31", "2026-04-30"]
    # 29/02 anual vira 28/02 fora do bissexto
    assert por_titulo["Aniversário"] == [
        "2024-02-29",
        "2025-02-28",
        "2026-02-28",
        "2027-02-28",
        "2028-02-29",
    ]
    assert por_titulo["Faxina"] == ["2026-12-07", "2026-12-21", "2027-01-04", "2027-01-18"]


def test_listar_periodo_cruza_a_janela_e_ordena(calendario: Calendario) -> None:
    calendario.criar("Longo", "2026-12-15T22:00", fim="2026-12-16T02:00")
    calendario.criar("Cedo", "2026-12-16T08:00")
    calendario.criar("Fora", "2026-12-20T08:00")
    ocorrencias = calendario.listar_periodo("2026-12-16", "2026-12-17")
    assert [o["titulo"] for o in ocorrencias] == ["Longo", "Cedo"]


def test_proximos_inclui_o_que_esta_acontecendo(calendario: Calendario) -> None:
    calendario.criar("Agora", "2026-12-16T13:00", fim="2026-12-16T15:00")
    calendario.criar("Depois", "2026-12-16T18:00")
    calendario.criar("Passado", "2026-12-16T10:00")
    calendario.criar("Semanal", "2026-12-09T20:00", repeticao="semanal")
    proximos = calendario.proximos(3, agora=AGORA)
    assert [p["titulo"] for p in proximos] == ["Agora", "Depois", "Semanal"]
    assert proximos[2]["inicio"] == "2026-12-16T20:00:00"


# ------------------------------------------------------------------ lembrete


def test_lembretes_vencendo(calendario: Calendario) -> None:
    calendario.criar("Dentista", "2026-12-16T15:00", lembrete_minutos_antes=60)
    calendario.criar("Longe", "2026-12-20T15:00", lembrete_minutos_antes=30)
    calendario.criar("Sem lembrete", "2026-12-16T14:30")
    calendario.criar("Diário", "2026-12-10T14:30", repeticao="diaria", lembrete_minutos_antes=45)

    vencendo = calendario.lembretes_vencendo(agora=AGORA)
    # Dentista: lembrete as 14:00 (agora). Diario: lembrete as 13:45, evento 14:30.
    assert [v["titulo"] for v in vencendo] == ["Diário", "Dentista"]
    assert vencendo[1]["lembrete_em"] == "2026-12-16T14:00:00"

    # dentro_de_minutos enxerga o lembrete que ainda vai vencer
    calendario.criar("Logo mais", "2026-12-16T16:00", lembrete_minutos_antes=30)
    com_folga = calendario.lembretes_vencendo(agora=AGORA, dentro_de_minutos=120)
    assert "Logo mais" in [v["titulo"] for v in com_folga]
    assert "Logo mais" not in [v["titulo"] for v in vencendo]

    # depois que o compromisso acaba, o lembrete nao vence mais
    depois = calendario.lembretes_vencendo(agora=datetime(2026, 12, 16, 17, 0))
    assert "Dentista" not in [v["titulo"] for v in depois]


# ----------------------------------------------------------------------- ICS


def test_ics_ida_e_volta(calendario: Calendario, tmp_path: Path) -> None:
    calendario.criar(
        "Dentista, revisão; anual",
        "20/12/2026 15:00",
        fim="20/12/2026 15:45",
        local="Clínica Central",
        descricao="Levar carteirinha\ne chegar cedo",
        categoria="saúde",
        cor="#2e7d32",
        lembrete_minutos_antes=30,
        repeticao="semanal",
        repetir_ate="31/01/2027",
    )
    calendario.criar("Feriado", "25/12/2026", dia_inteiro=True)

    texto = calendario.exportar_ics()
    assert "BEGIN:VCALENDAR" in texto and "RRULE:FREQ=WEEKLY" in texto
    assert "TRIGGER:-PT30M" in texto and "DTSTART;VALUE=DATE:20261225" in texto
    assert all(len(linha.encode("utf-8")) <= 75 for linha in texto.split("\r\n"))

    outro = Calendario(tmp_path / "outro.json")
    resultado = outro.importar_ics(texto)
    assert resultado["importados"] == 2 and resultado["ignorados"] == 0

    dentista = outro.buscar("dentista")[0]
    assert dentista["titulo"] == "Dentista, revisão; anual"
    assert dentista["local"] == "Clínica Central"
    assert dentista["descricao"] == "Levar carteirinha\ne chegar cedo"
    assert dentista["categoria"] == "saúde" and dentista["cor"] == "#2e7d32"
    assert dentista["lembrete_minutos_antes"] == 30
    assert dentista["repeticao"] == "semanal" and dentista["repetir_ate"] == "2027-01-31"
    feriado = outro.buscar("feriado")[0]
    assert feriado["dia_inteiro"] is True and feriado["fim"] == "2026-12-26T00:00:00"

    # importar o mesmo texto de novo nao duplica
    de_novo = outro.importar_ics(texto)
    assert de_novo["importados"] == 0 and de_novo["duplicados"] == 2
    assert len(outro.listar_todos()) == 2


def test_importar_ics_externo(calendario: Calendario) -> None:
    texto = (
        "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"
        "BEGIN:VEVENT\r\nUID:abc@google.com\r\nSUMMARY:Aula de inglês\r\n"
        "DTSTART;TZID=America/Sao_Paulo:20261221T190000\r\n"
        "DTEND;TZID=America/Sao_Paulo:20261221T200000\r\n"
        "RRULE:FREQ=WEEKLY;COUNT=3\r\n"
        "BEGIN:VALARM\r\nACTION:DISPLAY\r\nTRIGGER:-PT1H\r\nEND:VALARM\r\n"
        "END:VEVENT\r\n"
        "BEGIN:VEVENT\r\nUID:xyz@google.com\r\nSUMMARY:Sem data valida\r\n"
        "DTSTART:lixo\r\nEND:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )
    resultado = calendario.importar_ics(texto)
    assert resultado["importados"] == 1 and resultado["ignorados"] == 1
    aula = calendario.buscar("ingles")[0]
    assert aula["lembrete_minutos_antes"] == 60
    assert aula["repeticao"] == "semanal"
    ocorrencias = calendario.listar_periodo("2026-12-01", "2027-02-01")
    assert len(ocorrencias) == 3  # COUNT=3 virou repetir_ate na 3a ocorrencia
    with pytest.raises(ValueError):
        calendario.importar_ics("   ")


# ----------------------------------------------------------------- corrompido


def test_arquivo_corrompido_nao_trava(tmp_path: Path) -> None:
    arquivo = tmp_path / "calendario.json"
    arquivo.write_bytes(b"{isso nao e json\x00\xff")
    calendario = Calendario(arquivo)
    assert calendario.listar_todos() == []
    assert calendario.proximos(agora=AGORA) == []
    evento = calendario.criar("Novo", "20/12/2026 10:00")  # grava por cima
    assert Calendario(arquivo).obter(evento["id"]) is not None

    # JSON valido mas com eventos tortos: os bons sobrevivem
    arquivo.write_text(
        json.dumps(
            {
                "eventos": [
                    {"titulo": "Bom", "inicio": "2026-12-20T10:00:00"},
                    {"titulo": "", "inicio": "2026-12-20T10:00:00"},
                    "lixo",
                    {"titulo": "Sem data"},
                ]
            }
        ),
        encoding="utf-8",
    )
    assert [e["titulo"] for e in Calendario(arquivo).listar_todos()] == ["Bom"]


def test_interpretar_data() -> None:
    assert cal.interpretar_data("2026-12-20T15:00") == datetime(2026, 12, 20, 15, 0)
    assert cal.interpretar_data("20/12/2026 15:00") == datetime(2026, 12, 20, 15, 0)
    assert cal.interpretar_data("20/12 15h30", agora=AGORA) == datetime(2026, 12, 20, 15, 30)
    assert cal.interpretar_data("amanhã às 15h", agora=AGORA) == datetime(2026, 12, 17, 15, 0)
    assert cal.interpretar_data("hoje", agora=AGORA) == datetime(2026, 12, 16, 0, 0)
    assert cal.interpretar_data("32/13/2026") is None
    assert cal.interpretar_data("qualquer coisa") is None


# ---------------------------------------------------------------- ferramentas


def test_ferramentas_fluxo_completo(tools: CalendarioTools) -> None:
    assert CalendarioTools.TOOL_NAMES == (
        "criar_compromisso",
        "listar_compromissos_calendario",
        "editar_compromisso",
        "apagar_compromisso",
        "buscar_compromisso",
        "proximo_compromisso",
        "exportar_calendario_ics",
        "importar_calendario_ics",
    )
    for nome in CalendarioTools.TOOL_NAMES:
        metodo = getattr(tools, nome)
        assert callable(metodo) and metodo.__doc__

    resposta = tools.criar_compromisso(
        "Dentista", "amanhã às 15h", local="Centro", lembrete_minutos_antes=30
    )
    assert "Compromisso criado" in resposta and "amanhã às 15:00" in resposta
    tools.criar_compromisso("Aniversário da mãe", "20/12/2026")  # sem hora = dia todo

    amanha = tools.listar_compromissos_calendario("amanhã")
    assert "Dentista" in amanha
    semana = tools.listar_compromissos_calendario("semana")
    assert "Dentista" in semana and "Aniversário da mãe" in semana
    assert "o dia todo" in semana
    assert "Nenhum compromisso hoje" in tools.listar_compromissos_calendario("hoje")
    assert "Dentista" in tools.listar_compromissos_calendario(dias=3)

    assert "Dentista" in tools.proximo_compromisso()
    assert "Dentista" in tools.buscar_compromisso("dentista")
    assert "Não achei" in tools.buscar_compromisso("xyz")

    editado = tools.editar_compromisso("dentista", inicio="18/12/2026 16:00")
    assert "sexta-feira" in editado and "16:00" in editado
    assert "Apagado" in tools.apagar_compromisso("aniversário")
    assert "Não achei" in tools.apagar_compromisso("aniversário")


def test_ferramentas_erros_viram_frase(tools: CalendarioTools) -> None:
    assert "Não entendi a data" in tools.criar_compromisso("X", "semana que vem")
    assert "não criei" in tools.criar_compromisso("", "20/12/2026 10:00")
    assert "Não achei" in tools.editar_compromisso("nada", titulo="Novo")
    tools.criar_compromisso("Aula", "17/12/2026 10:00")
    tools.criar_compromisso("Aula de piano", "18/12/2026 10:00")
    assert "mais de um" in tools.apagar_compromisso("aula")  # ambiguo: pede o codigo


def test_ferramentas_ics(tools: CalendarioTools) -> None:
    tools.criar_compromisso("Prova", "21/12/2026 08:00", repeticao="semanal")
    texto = tools.exportar_calendario_ics()
    assert texto.startswith("BEGIN:VCALENDAR") and "SUMMARY:Prova" in texto
    assert "já estavam" in tools.importar_calendario_ics(texto)  # nao duplica
    assert "não importei" in tools.importar_calendario_ics("")
