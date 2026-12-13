"""Testes das ferramentas de internet e utilidade (sem rede, sem Windows)."""

from __future__ import annotations

import json
import sys
import types
from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest

from jarvis.config import Settings
from jarvis.tools.internet_tools import InternetTools
from jarvis.tools.util_tools import UtilTools

RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>G1</title>
<item><title>Selecao brasileira vence amistoso de futebol</title></item>
<item><title>Chuva forte atinge o litoral paulista</title></item>
<item><title>Dolar fecha em queda pelo terceiro dia</title></item>
<item><title>Nova escola e inaugurada no interior</title></item>
<item><title>Festival de musica anuncia atracoes</title></item>
<item><title>Sexta manchete que nao entra no top 5</title></item>
</channel></rss>"""


def _handler(pedido: httpx.Request) -> httpx.Response:
    url = str(pedido.url)
    if "geocoding-api" in url:
        if "Narnia" in url:
            return httpx.Response(200, json={"results": []})
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "name": "Sao Paulo",
                        "admin1": "Sao Paulo",
                        "latitude": -23.55,
                        "longitude": -46.63,
                    }
                ]
            },
        )
    if "api.open-meteo.com" in url:
        return httpx.Response(
            200,
            json={
                "current": {
                    "temperature_2m": 24.5,
                    "relative_humidity_2m": 60,
                    "weather_code": 2,
                    "wind_speed_10m": 10.2,
                },
                "daily": {
                    "temperature_2m_max": [28.0, 27.0],
                    "temperature_2m_min": [18.0, 17.0],
                    "precipitation_probability_max": [20, 80],
                },
            },
        )
    if "g1.globo.com" in url:
        return httpx.Response(200, content=RSS.encode("utf-8"))
    if "awesomeapi" in url:
        if "BTC" in url:
            return httpx.Response(200, json={"BTCBRL": {"bid": "350000.50", "pctChange": "-1.25"}})
        if "EUR" in url:
            return httpx.Response(200, json={"EURBRL": {"bid": "6.00", "pctChange": "0.10"}})
        return httpx.Response(200, json={"USDBRL": {"bid": "5.43", "pctChange": "0.25"}})
    return httpx.Response(404)


def _transporte() -> httpx.MockTransport:
    return httpx.MockTransport(_handler)


def _transporte_quebrado() -> httpx.MockTransport:
    def handler(pedido: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("sem internet", request=pedido)

    return httpx.MockTransport(handler)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(api_key="chave-teste", cidade="Sao Paulo", project_root=tmp_path)


@pytest.fixture
def internet(settings: Settings, tmp_path: Path) -> InternetTools:
    return InternetTools(settings, transporte=_transporte(), pasta=tmp_path)


@pytest.fixture
def util(settings: Settings, tmp_path: Path) -> UtilTools:
    return UtilTools(settings, pasta=tmp_path)


class ClipboardFalso:
    def __init__(self, texto: str = "") -> None:
        self.texto = texto

    def copiar(self, texto: str) -> bool:
        self.texto = texto
        return True

    def ler(self) -> str:
        return self.texto


def _provedor_falso(monkeypatch: pytest.MonkeyPatch, resposta: str | None) -> list[str]:
    chamadas: list[str] = []
    modulo = types.ModuleType("jarvis.provedores")

    def gerar_texto(settings: Settings, prompt: str) -> str | None:
        chamadas.append(prompt)
        return resposta

    modulo.gerar_texto = gerar_texto  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "jarvis.provedores", modulo)
    return chamadas


# --------------------------------------------------------------------- clima
def test_clima_da_cidade_salva(internet: InternetTools) -> None:
    texto = internet.clima()
    assert "24,5 graus" in texto
    assert "parcialmente nublado" in texto
    assert "umidade de 60%" in texto
    assert "máxima é 28" in texto
    assert "20% de chance de chuva" in texto
    assert "Amanhã fica entre 17 e 27" in texto


def test_clima_cidade_pedida_e_nao_encontrada(internet: InternetTools) -> None:
    assert "24,5 graus" in internet.clima("Campinas")
    assert "Não achei essa cidade" in internet.clima("Narnia")


def test_clima_sem_cidade_pede_para_configurar(tmp_path: Path) -> None:
    sem_cidade = Settings(api_key="x", project_root=tmp_path)
    ferramentas = InternetTools(sem_cidade, transporte=_transporte())
    assert "Qual cidade" in ferramentas.clima()


def test_clima_sem_internet_nao_levanta(settings: Settings) -> None:
    ferramentas = InternetTools(settings, transporte=_transporte_quebrado())
    assert "não consegui ver o clima" in ferramentas.clima()


# ------------------------------------------------------------------ noticias
def test_noticias_principais_ate_cinco(internet: InternetTools) -> None:
    texto = internet.noticias()
    assert "principais manchetes do G1" in texto
    assert "1. Selecao brasileira" in texto
    assert "5. Festival de musica" in texto
    assert "Sexta manchete" not in texto


def test_noticias_com_tema_filtra(internet: InternetTools) -> None:
    texto = internet.noticias("futebol")
    assert "Manchetes sobre futebol" in texto
    assert "Selecao brasileira" in texto
    assert "Chuva forte" not in texto


def test_noticias_tema_sem_casamento_avisa(internet: InternetTools) -> None:
    texto = internet.noticias("astronauta")
    assert "Não achei manchete sobre astronauta" in texto
    assert "Selecao brasileira" in texto


def test_noticias_sem_internet_nao_levanta(settings: Settings) -> None:
    ferramentas = InternetTools(settings, transporte=_transporte_quebrado())
    assert "não consegui pegar as notícias" in ferramentas.noticias()


# -------------------------------------------------------------------- cambio
def test_cambio_dolar_euro_bitcoin(internet: InternetTools) -> None:
    assert "dólar está cotado a R$ 5,43" in internet.cambio()
    assert "alta de 0,25%" in internet.cambio("dolar")
    assert "euro está cotado a R$ 6,00" in internet.cambio("euro")
    bitcoin = internet.cambio("bitcoin")
    assert "R$ 350.000,50" in bitcoin
    assert "queda de 1,25%" in bitcoin
    assert "Conheço dólar, euro e bitcoin" in internet.cambio("iene")


def test_converter_moeda(internet: InternetTools) -> None:
    assert "100,00 dólares valem cerca de 543,00 reais" in internet.converter_moeda(
        100, "dolar", "real"
    )
    assert "543,00 reais valem cerca de 100,00 dólares" in internet.converter_moeda(
        543, "reais", "dolares"
    )
    assert "60,00 euros valem cerca de 66,30 dólares" in internet.converter_moeda(
        60, "euro", "dolar"
    )
    assert "50,00 reais" in internet.converter_moeda(50, "real", "real")
    assert "Consigo converter" in internet.converter_moeda(10, "iene", "real")


# ------------------------------------------------------------------- bom dia
def test_bom_dia_junta_clima_manchetes_e_lembretes(internet: InternetTools, tmp_path: Path) -> None:
    hoje = date.today().isoformat()
    ontem = (date.today() - timedelta(days=1)).isoformat()
    amanha = (date.today() + timedelta(days=1)).isoformat()
    (tmp_path / "lembretes.json").write_text(
        json.dumps(
            {
                "lembretes": [
                    {"texto": "pagar a conta de luz", "vence_em": hoje, "avisado": False},
                    {"texto": "renovar o documento", "vence_em": ontem, "avisado": True},
                    {"texto": "consulta futura", "vence_em": amanha, "avisado": False},
                ]
            }
        ),
        encoding="utf-8",
    )
    texto = internet.bom_dia()
    assert "senhor!" in texto
    assert "24,5 graus" in texto
    assert "Selecao brasileira" in texto
    assert "pagar a conta de luz" in texto
    assert "renovar o documento" in texto
    assert "consulta futura" not in texto


def test_bom_dia_parcial_sem_internet(settings: Settings, tmp_path: Path) -> None:
    hoje = date.today().isoformat()
    (tmp_path / "lembretes.json").write_text(
        json.dumps({"lembretes": [{"texto": "ligar para a escola", "vence_em": hoje}]}),
        encoding="utf-8",
    )
    ferramentas = InternetTools(settings, transporte=_transporte_quebrado(), pasta=tmp_path)
    texto = ferramentas.bom_dia()
    assert "senhor!" in texto
    assert "ligar para a escola" in texto
    assert "graus" not in texto


# ------------------------------------------------------------------ favoritos
def test_favoritos_abrir_e_listar(settings: Settings, tmp_path: Path) -> None:
    (tmp_path / "integracoes.json").write_text(
        json.dumps({"favoritos": {"youtube": "https://youtube.com", "g1": "https://g1.globo.com"}}),
        encoding="utf-8",
    )
    abertos: list[str] = []
    ferramentas = InternetTools(
        settings, transporte=_transporte(), abrir=abertos.append, pasta=tmp_path
    )
    assert "Abrindo youtube" in ferramentas.abrir_favorito("YouTube")
    assert abertos == ["https://youtube.com"]
    assert "youtube" in ferramentas.listar_favoritos()
    assert "Não achei o favorito" in ferramentas.abrir_favorito("netflix")


def test_favoritos_vazios(internet: InternetTools) -> None:
    assert "ainda não tem sites favoritos" in internet.listar_favoritos()
    assert "ainda não tem sites favoritos" in internet.abrir_favorito("youtube")


# --------------------------------------------------------------- calculadora
def test_calculadora_contas(util: UtilTools) -> None:
    assert "é igual a 120" in util.calculadora("15 vezes 8")
    assert "é igual a 14" in util.calculadora("2 + 3 * 4")
    assert "é igual a 20" in util.calculadora("(2 + 3) * 4")
    assert "é igual a 1.024" in util.calculadora("2 ** 10")
    assert "é igual a 2,5" in util.calculadora("10 dividido por 4")
    assert "é igual a 1" in util.calculadora("10 % 3")
    assert "é igual a -5" in util.calculadora("3 menos 8")


def test_calculadora_recusa_injecao_e_exageros(util: UtilTools) -> None:
    assert "Não entendi a conta" in util.calculadora("__import__('os').system('dir')")
    assert "Não entendi a conta" in util.calculadora("open('segredo.txt').read()")
    assert "Não entendi a conta" in util.calculadora("x + 1")
    assert "Não entendi a conta" in util.calculadora("")
    assert "grande demais" in util.calculadora("9 ** 999")
    assert "grande demais" in util.calculadora("10 ** 100")
    assert "Divisão por zero" in util.calculadora("1 / 0")


# ------------------------------------------------------------ converter medida
def test_converter_medida(util: UtilTools) -> None:
    assert "10 quilômetros são 6,2137 milhas" in util.converter_medida(10, "km", "milhas")
    assert "6,2137 milhas" in util.converter_medida(10, "quilômetros", "milhas")
    assert "1 milha é 1.609,344 metros" in util.converter_medida(1, "milha", "metros")
    assert "2,2046 libras" in util.converter_medida(1, "quilo", "libras")
    assert "30,48 centímetros" in util.converter_medida(1, "pe", "cm")
    assert "2,54 centímetros" in util.converter_medida(1, "polegada", "centimetros")
    assert "3,7854 litros" in util.converter_medida(1, "galao", "litros")
    assert "212 graus fahrenheit" in util.converter_medida(100, "celsius", "fahrenheit")
    assert "0 graus celsius" in util.converter_medida(32, "fahrenheit", "celsius")
    assert "não combinam" in util.converter_medida(1, "quilos", "litros")
    assert "Consigo converter" in util.converter_medida(1, "parsecs", "metros")


# ----------------------------------------------------------------- clipboard
def test_clipboard_copiar_e_ler(settings: Settings) -> None:
    falso = ClipboardFalso()
    ferramentas = UtilTools(settings, clipboard=falso)
    assert "Copiado" in ferramentas.copiar_texto("ola mundo")
    assert falso.texto == "ola mundo"
    assert "O texto copiado é: ola mundo" in ferramentas.ler_copiado()
    assert "Diga o texto" in ferramentas.copiar_texto("  ")


def test_clipboard_vazio_e_fora_do_windows(settings: Settings, util: UtilTools) -> None:
    ferramentas = UtilTools(settings, clipboard=ClipboardFalso(""))
    assert "Não há texto copiado" in ferramentas.ler_copiado()
    if sys.platform.startswith("linux"):
        # Sem xclip/wl-clipboard o Jarvis explica; com eles, funciona.
        resposta = util.ler_copiado()
        assert "copiado" in resposta or "xclip" in resposta
    elif not sys.platform.startswith("win"):
        assert "só funciona no Windows" in util.ler_copiado()
        assert "só funciona no Windows" in util.copiar_texto("oi")


def test_resumir_copiado(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    chamadas = _provedor_falso(monkeypatch, "RESUMO PRONTO")
    ferramentas = UtilTools(settings, clipboard=ClipboardFalso("texto longo " * 20))
    assert ferramentas.resumir_copiado() == "RESUMO PRONTO"
    assert "texto longo" in chamadas[0]
    vazio = UtilTools(settings, clipboard=ClipboardFalso(""))
    assert "Não há texto copiado" in vazio.resumir_copiado()


def test_resumir_copiado_sem_ia(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    _provedor_falso(monkeypatch, None)
    ferramentas = UtilTools(settings, clipboard=ClipboardFalso("algum texto"))
    assert "preciso da IA de texto" in ferramentas.resumir_copiado()


# --------------------------------------------------------------------- ditado
def test_salvar_ditado_acrescenta(util: UtilTools, tmp_path: Path) -> None:
    assert "Ditado salvo" in util.salvar_ditado("primeira ideia")
    assert "Ditado salvo" in util.salvar_ditado("segunda ideia")
    conteudo = (tmp_path / "ditados.md").read_text(encoding="utf-8")
    assert "primeira ideia" in conteudo
    assert "segunda ideia" in conteudo
    assert conteudo.count("- [") == 2
    assert "Diga o ditado" in util.salvar_ditado("   ")


# ----------------------------------------------------------------- print/tela
def test_tirar_print_fora_do_windows(util: UtilTools) -> None:
    if sys.platform.startswith("linux"):
        assert "print" in util.tirar_print().lower()
    elif not sys.platform.startswith("win"):
        assert "só funciona no Windows" in util.tirar_print()


def test_descrever_tela_sem_chave(tmp_path: Path) -> None:
    sem_chave = Settings(api_key="", project_root=tmp_path)
    ferramentas = UtilTools(sem_chave, pasta=tmp_path)
    assert "preciso da chave do Google" in ferramentas.descrever_tela()


def test_descrever_tela_com_gemini_falso(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PIL import Image

    class ModelosFalsos:
        def generate_content(self, model: str, contents: list) -> object:
            assert contents[1]  # prompt presente
            return types.SimpleNamespace(text="O navegador esta aberto no YouTube.")

    cliente = types.SimpleNamespace(models=ModelosFalsos())
    ferramentas = UtilTools(settings, fabrica_gemini=lambda: cliente)
    monkeypatch.setattr(ferramentas, "_capturar_tela", lambda: Image.new("RGB", (10, 10)))
    assert "YouTube" in ferramentas.descrever_tela()


# ----------------------------------------------------------------- quiz/explicar
def test_gerar_quiz_e_explicar(util: UtilTools, monkeypatch: pytest.MonkeyPatch) -> None:
    chamadas = _provedor_falso(monkeypatch, "TEXTO DA IA")
    assert util.gerar_quiz("fracoes", 3) == "TEXTO DA IA"
    assert "3 perguntas" in chamadas[0]
    assert util.explicar_simples("fotossintese") == "TEXTO DA IA"
    assert "Sobre qual tema" in util.gerar_quiz("")
    assert "Sobre qual tema" in util.explicar_simples("")


def test_quiz_e_explicar_sem_ia(util: UtilTools, monkeypatch: pytest.MonkeyPatch) -> None:
    _provedor_falso(monkeypatch, None)
    assert "preciso da IA de texto" in util.gerar_quiz("fracoes")
    assert "preciso da IA de texto" in util.explicar_simples("fracoes")


def test_nomes_das_ferramentas() -> None:
    assert InternetTools.TOOL_NAMES == (
        "clima",
        "noticias",
        "cambio",
        "converter_moeda",
        "bom_dia",
        "abrir_favorito",
        "listar_favoritos",
    )
    assert UtilTools.TOOL_NAMES == (
        "calculadora",
        "converter_medida",
        "copiar_texto",
        "ler_copiado",
        "resumir_copiado",
        "salvar_ditado",
        "tirar_print",
        "descrever_tela",
        "gerar_quiz",
        "explicar_simples",
    )
    for classe in (InternetTools, UtilTools):
        for nome in classe.TOOL_NAMES:
            assert callable(getattr(classe, nome))
