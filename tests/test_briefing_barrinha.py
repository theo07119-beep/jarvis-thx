"""Briefing em cartoes, tempos configuraveis da barrinha e pilula viva.

Sem rede: ferramentas falsas injetadas no briefing; o HTML e conferido por
trechos (padrao dos outros testes da janela), sem abrir navegador.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from jarvis import briefing
from jarvis.config import Settings
from jarvis.tools.internet_tools import MSG_CLIMA_FALHOU, MSG_NOTICIAS_FALHOU
from jarvis.ui import preferencias
from jarvis.ui.api_config import METODOS_PUBLICOS, ApiJs, estado_config

HTML = (Path(__file__).resolve().parents[1] / "src/jarvis/ui/orb.html").read_text(encoding="utf-8")
AGORA = datetime(2026, 12, 16, 7, 32)  # quarta-feira de manha


class _InternetFalsa:
    def __init__(self, clima: str, noticias: str) -> None:
        self._clima = clima
        self._noticias = noticias

    def clima(self) -> str:
        return self._clima

    def noticias(self) -> str:
        return self._noticias


class _ProdutividadeFalsa:
    def plano_do_dia(self) -> str:
        return "Compromissos de hoje: reuniao as 14h. Tarefas abertas (1): estudar."


def _settings(**kw) -> Settings:
    base = {"api_key": "", "user_name": "Theo", "cidade": "Palmas"}
    base.update(kw)
    return Settings(**base)


# ------------------------------------------------------------------ briefing
def test_briefing_sequencia_completa():
    cartoes = briefing.montar_cartoes(
        _settings(),
        agora=AGORA,
        internet_liberada=True,
        internet=_InternetFalsa(
            "Em Palmas agora faz 30 graus.",
            "As principais manchetes do G1, senhor:\n1. Primeira\n2. Segunda\n"
            "3. Terceira\n4. Quarta nao entra",
        ),
        produtividade=_ProdutividadeFalsa(),
    )
    assert [c["tipo"] for c in cartoes] == ["saudacao", "clima", "dia", "noticias"]
    assert cartoes[0]["titulo"] == "Bom dia, Theo!"
    assert "07:32" in cartoes[0]["texto"] and "quarta-feira" in cartoes[0]["texto"]
    assert "reuniao" in cartoes[2]["texto"]
    assert cartoes[3]["itens"] == ["Primeira", "Segunda", "Terceira"]


def test_briefing_sem_rede_pula_clima_e_noticias_honestamente():
    cartoes = briefing.montar_cartoes(
        _settings(),
        agora=AGORA,
        internet_liberada=True,
        internet=_InternetFalsa(MSG_CLIMA_FALHOU, MSG_NOTICIAS_FALHOU),
        produtividade=_ProdutividadeFalsa(),
    )
    assert [c["tipo"] for c in cartoes] == ["saudacao", "dia"]


def test_briefing_sem_permissao_ou_sem_cidade_nao_tenta_rede():
    class _Explode:
        def clima(self):  # pragma: no cover - nao pode ser chamado
            raise AssertionError("sem permissao nao chama a rede")

        def noticias(self):  # pragma: no cover
            raise AssertionError("sem permissao nao chama a rede")

    cartoes = briefing.montar_cartoes(
        _settings(cidade=""),
        agora=datetime(2026, 12, 16, 20, 5),
        internet_liberada=False,
        internet=_Explode(),
        produtividade=_ProdutividadeFalsa(),
    )
    assert [c["tipo"] for c in cartoes] == ["saudacao", "dia"]
    assert cartoes[0]["titulo"].startswith("Boa noite")


def test_briefing_pela_api_respeita_permissao(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    api = ApiJs(carregar_settings=lambda: _settings())
    resposta = api.briefing_dia()
    assert resposta["ok"] is True
    # Sem permissao de internet salva: so saudacao + dia (local).
    assert [c["tipo"] for c in resposta["cartoes"]] == ["saudacao", "dia"]
    assert "briefing_dia" in METODOS_PUBLICOS
    assert list(METODOS_PUBLICOS) == sorted(METODOS_PUBLICOS)


def test_briefing_html_um_cartao_por_vez_botao_e_voz():
    assert 'id="briefing"' in HTML and 'id="btn-resumo"' in HTML
    assert 'id="briefing-pular"' in HTML and 'id="briefing-fechar"' in HTML
    assert 'api("briefing_dia")' in HTML
    assert "briefingPorVoz" in HTML  # falar "pula"/"fecha"
    # Voz rodando bom_dia/plano_do_dia abre os cartoes enquanto ele fala.
    assert '"bom_dia", "rotina_bom_dia", "plano_do_dia"' in HTML
    # Um unico timer de avanco, nada de polling novo.
    assert "briefingTimer = setTimeout(avancarBriefing, 9000)" in HTML


# ------------------------------------------------------- tempos da barrinha
def test_tempos_barrinha_padrao_e_limites(tmp_path):
    arquivo = tmp_path / "preferencias.json"
    assert preferencias.tempos_barrinha(arquivo) == {"abrir_ms": 130, "fechar_ms": 650}
    preferencias.atualizar({"barrinha_abrir_ms": 700, "barrinha_fechar_ms": 2000}, arquivo)
    assert preferencias.tempos_barrinha(arquivo) == {"abrir_ms": 700, "fechar_ms": 2000}
    for lixo in (True, "130", -1, 1001, 1.5, None):
        assert preferencias.tempo_barrinha_valido(lixo, 0, 1000) is None
    preferencias.atualizar({"barrinha_abrir_ms": 99999}, arquivo)
    assert preferencias.tempos_barrinha(arquivo)["abrir_ms"] == 130  # volta ao padrao


def test_tempos_barrinha_salvar_preferencias_e_estado(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    api = ApiJs(carregar_settings=lambda: _settings())
    assert (
        api.salvar_preferencias({"barrinha_abrir_ms": 350, "barrinha_fechar_ms": 1200})["ok"]
        is True
    )
    estado = estado_config(_settings())
    assert estado["barrinha_abrir_ms"] == 350
    assert estado["barrinha_fechar_ms"] == 1200
    # Fora dos limites / tipo errado: recusa sem salvar.
    assert api.salvar_preferencias({"barrinha_abrir_ms": 5000})["ok"] is False
    assert api.salvar_preferencias({"barrinha_fechar_ms": True})["ok"] is False
    assert estado_config(_settings())["barrinha_abrir_ms"] == 350


def test_tempos_barrinha_html_respeita_histerese():
    assert 'id="cfg-barrinha-abrir"' in HTML
    assert 'id="cfg-barrinha-fechar"' in HTML
    assert "}, barrinhaAbrirMs);" in HTML
    # Piso de permanencia do painel continua valendo com qualquer tempo.
    assert "Math.max(barrinhaFecharMs, 400 - (performance.now() - painelAbertoEm))" in HTML


# ---------------------------------------------------------------- pilula viva
def test_pilula_viva_executando_e_transcricao_html():
    assert 'id="mini-transcricao"' in HTML
    assert "mostrarTranscricaoCurta" in HTML
    assert "toolInicio(nome)" in HTML
    assert '"executando · " + executandoNome' in HTML
    # Ouvindo/pensando/falando ja existiam no setState.
    assert 'listening: { texto: "ouvindo você"' in HTML
    assert 'thinking: { texto: "pensando"' in HTML
    assert 'speaking: { texto: "falando"' in HTML


def test_on_tool_inicio_chega_na_janela():
    from jarvis.ui.orb_window import OrbWindow

    orb = OrbWindow.__new__(OrbWindow)
    enviados: list[str] = []
    orb._enqueue = enviados.append  # type: ignore[method-assign]
    orb.on_tool_inicio("bom_dia")
    assert enviados == ['window.jarvis.toolInicio("bom_dia")']


# ------------------------------------------------------- ilha no topo (pilula)
def test_ilha_tamanho_certo_e_painel_contido():
    from jarvis.ui.orb_window import MINI_SIZE, PAINEL_SIZE

    # Pilula grande o bastante p/ orbe + estado + transcricao sem espremer;
    # painel quase na mesma largura (expande como ilha), nunca a janela gigante.
    assert MINI_SIZE == (480, 76)
    assert PAINEL_SIZE == (460, 540)
    assert PAINEL_SIZE[0] < MINI_SIZE[0] and PAINEL_SIZE[1] < 600


def test_ilha_estrutura_estados_e_leveza_html():
    for trecho in (
        'id="mini-pilula" type="button" data-estado="idle"',
        'class="mini-orbe-anel"', 'class="mini-orbe-nucleo"',
        'class="mini-linha"', 'class="nivel-barras mini-ondas"',
        '#mini-pilula[data-estado="listening"] .mini-orbe-anel',
        '#mini-pilula[data-estado="thinking"] .mini-orbe-anel',
        '#mini-pilula[data-estado="executando"]',
        '#mini-pilula[data-estado="offline"]',
        "prefers-reduced-motion: reduce",
        "passe o mouse para abrir · fale comigo",  # dica quando nao ha transcricao
        "1000 / 12",  # teto de fps da barrinha continua baixo
    ):
        assert trecho in HTML, trecho
    # Em espera nada anima (residente o dia todo): animacao so nos estados ativos.
    assert '#mini-pilula[data-estado="idle"] .mini-orbe-anel' not in HTML
    assert '#mini-pilula[data-estado="speaking"] .mini-orbe-anel' not in HTML


def test_ilha_transcricao_curta_voce_e_jarvis_pelo_fim():
    assert 'mostrarTranscricaoCurta(t, "voce")' in HTML
    assert 'mostrarTranscricaoCurta(t, "jarvis")' in HTML
    assert "limpo.slice(-57)" in HTML  # mostra o fim da fala, nao o comeco cortado
    assert 'alvo.dataset.quem' in HTML


def test_briefing_cartao_com_tipo_e_pontos():
    assert 'id="briefing-tipo"' in HTML and 'id="briefing-pontos"' in HTML
    assert 'saudacao: "Saudação"' in HTML and 'noticias: "Manchetes"' in HTML
    assert 'ponto.className = "atual"' in HTML
