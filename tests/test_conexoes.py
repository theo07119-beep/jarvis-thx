"""Conexões: Alexa (Voice Monkey), agenda iCal, e-mail IMAP e aparelhos/WoL."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from types import SimpleNamespace

import httpx

from jarvis import integracoes
from jarvis.tools.agenda_tools import AgendaTools, analisar_ics
from jarvis.tools.alexa_tools import AlexaTools
from jarvis.tools.aparelhos_tools import AparelhosTools, pacote_wake_on_lan

URL_GATILHO = "https://api.voicemonkey.io/trigger?token=segredo&device=luz"


def _alexa(tmp_path, status=200):
    pedidos = []

    def responder(pedido):
        pedidos.append(str(pedido.url))
        return httpx.Response(status, text="ok")

    integracoes.salvar(
        {
            "alexa_comandos": {
                "ligar a luz do quarto": URL_GATILHO,
                "desligar a luz do quarto": URL_GATILHO + "2",
            }
        },
        pasta=tmp_path,
    )
    return AlexaTools(pasta=tmp_path, transporte=httpx.MockTransport(responder)), pedidos


def test_alexa_aciona_sem_vazar_url(tmp_path):
    alexa, pedidos = _alexa(tmp_path)
    resposta = alexa.acionar_alexa("Ligar a Luz do Quarto")
    assert resposta == "Pronto, pedi para a Alexa: ligar a luz do quarto."
    assert pedidos == [URL_GATILHO]
    assert "segredo" not in resposta and "voicemonkey" not in resposta
    assert "ligar a luz do quarto" in alexa.listar_comandos_alexa()


def test_alexa_parcial_unico_e_ambiguo(tmp_path):
    alexa, pedidos = _alexa(tmp_path)
    assert "Mais de um comando" in alexa.acionar_alexa("luz do quarto")
    assert pedidos == []
    assert alexa.acionar_alexa("ligar a luz").startswith("Pronto")
    assert "Não achei" in alexa.acionar_alexa("abrir o portão")


def test_alexa_sem_cadastro_e_erro_http(tmp_path):
    alexa = AlexaTools(pasta=tmp_path)
    assert "engrenagem" in alexa.listar_comandos_alexa()
    assert "engrenagem" in alexa.acionar_alexa("ligar a luz")
    alexa, _ = _alexa(tmp_path, status=500)
    resposta = alexa.acionar_alexa("ligar a luz")
    assert "recusou" in resposta and "segredo" not in resposta


def _ics():
    amanha = date.today() + timedelta(days=1)
    semanal = datetime.now() + timedelta(days=2)
    dia_todo = date.today() + timedelta(days=3)
    fmt = "%Y%m%dT%H%M%S"
    return (
        "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"
        "BEGIN:VEVENT\r\nSUMMARY:Dentista\r\n"
        f"DTSTART:{amanha:%Y%m%d}T143000\r\nDTEND:{amanha:%Y%m%d}T150000\r\nEND:VEVENT\r\n"
        "BEGIN:VEVENT\r\nSUMMARY:Treino\\, parte 1\r\n"
        f"DTSTART:{semanal:{fmt}}\r\nRRULE:FREQ=WEEKLY;COUNT=4\r\nEND:VEVENT\r\n"
        "BEGIN:VEVENT\r\nSUMMARY:Aniversário da mãe\r\n"
        f"DTSTART;VALUE=DATE:{dia_todo:%Y%m%d}\r\nEND:VEVENT\r\n"
        "BEGIN:VEVENT\r\nSUMMARY:Passado\r\n"
        f"DTSTART:{date.today() - timedelta(days=2):%Y%m%d}T100000\r\nEND:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )


def test_ics_parse_unico_semanal_e_dia_todo():
    compromissos = analisar_ics(_ics(), datetime.now(), 30)
    titulos = [titulo for _inicio, titulo in compromissos]
    assert titulos[0] == "Dentista"
    assert titulos.count("Treino, parte 1") == 4  # semanal com COUNT=4
    assert "Aniversário da mãe" in titulos
    assert "Passado" not in titulos
    inicios = [inicio for inicio, _titulo in compromissos]
    assert inicios == sorted(
        inicios,
        key=lambda i: i if isinstance(i, datetime) else datetime.combine(i, datetime.min.time()),
    )


def test_agenda_baixa_ics_e_sem_url_explica(tmp_path):
    agenda = AgendaTools(SimpleNamespace(email_senha_app=""), pasta=tmp_path)
    assert "calendário embutido" in agenda.proximos_compromissos()
    integracoes.salvar(
        {"agenda_ics_url": "https://calendar.google.com/calendar/ical/x/segredo/basic.ics"},
        pasta=tmp_path,
    )
    transporte = httpx.MockTransport(lambda pedido: httpx.Response(200, text=_ics()))
    agenda = AgendaTools(SimpleNamespace(email_senha_app=""), pasta=tmp_path, transporte=transporte)
    resposta = agenda.proximos_compromissos(7)
    assert "Dentista" in resposta and "amanhã às 14:30" in resposta
    assert "segredo" not in resposta


class ImapFalso:
    def __init__(self):
        self.login_args = None

    def login(self, usuario, senha):
        self.login_args = (usuario, senha)
        return "OK", [b""]

    def select(self, caixa, readonly=False):
        return "OK", [b"2"]

    def search(self, charset, criterio):
        return "OK", [b"1 2"]

    def fetch(self, numero, partes):
        assunto = "=?UTF-8?B?UmV1bmnDo28gZGUgc2VndW5kYQ==?=" if numero == b"2" else "Fatura"
        bruto = f"From: Ana <ana@exemplo.com>\r\nSubject: {assunto}\r\n\r\ncorpo secreto"
        return "OK", [(b"cabecalho", bruto.encode())]

    def logout(self):
        return "BYE", [b""]


def _agenda_email(tmp_path, senha="senha-de-app"):
    integracoes.salvar(
        {"email": {"servidor": "imap.gmail.com", "porta": 993, "usuario": "voce@gmail.com"}},
        pasta=tmp_path,
    )
    falso = ImapFalso()
    agenda = AgendaTools(
        SimpleNamespace(email_senha_app=senha),
        pasta=tmp_path,
        imap_fabrica=lambda servidor, porta: falso,
    )
    return agenda, falso


def test_email_lista_remetente_e_assunto_sem_corpo(tmp_path):
    agenda, falso = _agenda_email(tmp_path)
    resposta = agenda.ler_emails(5)
    assert falso.login_args == ("voce@gmail.com", "senha-de-app")
    assert "Ana <ana@exemplo.com>" in resposta
    assert "Reunião de segunda" in resposta  # assunto MIME decodificado
    assert "corpo secreto" not in resposta and "senha-de-app" not in resposta


def test_email_sem_config_explica_senha_de_app(tmp_path):
    agenda = AgendaTools(SimpleNamespace(email_senha_app=""), pasta=tmp_path)
    resposta = agenda.ler_emails()
    assert "senha de app" in resposta and "2 etapas" in resposta
    agenda, _ = _agenda_email(tmp_path, senha="")
    assert "senha de app" in agenda.resumir_emails()


def test_wake_on_lan_pacote_correto(tmp_path):
    integracoes.salvar(
        {"aparelhos": {"pc do quarto": {"mac": "aa-bb-cc-dd-ee-ff", "url": ""}}}, pasta=tmp_path
    )
    enviados = []
    aparelhos = AparelhosTools(pasta=tmp_path, enviar_udp=enviados.append)
    resposta = aparelhos.ligar_pc("pc")
    assert len(enviados) == 1
    assert enviados[0] == b"\xff" * 6 + bytes.fromhex("aabbccddeeff") * 16
    assert len(enviados[0]) == 102
    assert "Wake-on-LAN" in resposta and "BIOS" in resposta
    assert pacote_wake_on_lan("não é mac") is None
    assert "Não achei" in aparelhos.ligar_pc("geladeira")


def test_listar_aparelhos_sem_bibliotecas_nao_quebra(tmp_path):
    integracoes.salvar(
        {"aparelhos": {"roteador": {"mac": "", "url": "http://192.168.0.1"}}}, pasta=tmp_path
    )

    def sem_lib():
        raise ImportError("sem biblioteca")

    aparelhos = AparelhosTools(pasta=tmp_path, listar_audio=sem_lib, listar_cameras=sem_lib)
    resposta = aparelhos.listar_aparelhos()
    assert "não consegui ver" in resposta
    assert "roteador (tem página na rede)" in resposta
    # E com as listas injetadas, mostra tudo (câmera selecionada pelo índice).
    aparelhos = AparelhosTools(
        settings=SimpleNamespace(camera_indice=1),
        pasta=tmp_path,
        listar_audio=lambda: (["Microfone USB"], ["Caixa de som"]),
        listar_cameras=lambda: ["Webcam A", "Webcam B"],
    )
    resposta = aparelhos.listar_aparelhos()
    assert "Webcam B (selecionada)" in resposta
    assert "Microfone USB" in resposta and "Caixa de som" in resposta


def test_abrir_aparelho(tmp_path):
    integracoes.salvar(
        {"aparelhos": {"roteador": {"mac": "", "url": "http://192.168.0.1"}}}, pasta=tmp_path
    )
    abertos = []
    aparelhos = AparelhosTools(pasta=tmp_path, abrir=abertos.append)
    assert aparelhos.abrir_aparelho("roteador").startswith("Abri a página")
    assert abertos == ["http://192.168.0.1"]
    assert "Nenhum aparelho" in AparelhosTools(pasta=tmp_path / "vazio").abrir_aparelho("x")
