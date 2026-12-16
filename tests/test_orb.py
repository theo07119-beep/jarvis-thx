"""Testes do orb, do observador e do atalho (sem janela, sem microfone, sem Windows)."""

from __future__ import annotations

import array
import asyncio
import re
import warnings
from pathlib import Path

import pytest

from jarvis.__main__ import _build_parser
from jarvis.assistants.observer import NullObserver, pcm_level
from jarvis.config import Settings
from jarvis.os_integration import shortcut, windows
from jarvis.tools import ToolRegistry
from jarvis.ui import preferencias
from jarvis.ui.orb_window import ICON_FILE, ORB_HTML, VISUAIS_DIR


class FakeObserver:
    def __init__(self) -> None:
        self.events: list[tuple[str, object]] = []

    def on_state(self, state: str) -> None:
        self.events.append(("state", state))

    def on_level(self, level: float) -> None:
        self.events.append(("level", level))

    def on_transcript(self, speaker: str, text: str) -> None:
        self.events.append(("transcript", (speaker, text)))


def _pcm(value: int, samples: int = 256) -> bytes:
    return array.array("h", [value, -value] * (samples // 2)).tobytes()


def test_pcm_level_silencio_e_zero() -> None:
    assert pcm_level(b"") == 0.0
    assert pcm_level(_pcm(0)) == 0.0


def test_pcm_level_cresce_com_o_volume_e_satura_em_1() -> None:
    baixo, alto = pcm_level(_pcm(500)), pcm_level(_pcm(4000))
    assert 0.0 < baixo < alto <= 1.0
    assert pcm_level(_pcm(32000)) == 1.0


def test_pcm_level_ignora_byte_sobrando() -> None:
    assert pcm_level(_pcm(1000) + b"\x01") == pytest.approx(pcm_level(_pcm(1000)))


def test_null_observer_nao_faz_nada() -> None:
    observer = NullObserver()
    observer.on_state("speaking")
    observer.on_level(0.5)
    observer.on_transcript("jarvis", "oi")


def test_html_do_orb_expoe_a_api_usada_pelo_python() -> None:
    html = ORB_HTML.read_text(encoding="utf-8")
    for trecho in ("window.jarvis", "setState", "setLevel", "addLine", "addTool", "setLatency"):
        assert trecho in html
    for estado in ("idle", "listening", "thinking", "speaking", "offline"):
        assert estado in html
    # Nada carregado da internet: nenhuma URL (o "http-equiv" da CSP nao conta).
    assert not re.search(r"https?://", html, re.IGNORECASE)
    csp = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', html)
    assert csp and not re.search(r"https?:|//", csp.group(1)), "a CSP nao pode liberar URL"
    for visual in sorted(VISUAIS_DIR.glob("*.js")):
        texto = visual.read_text(encoding="utf-8")
        assert not re.search(r"https?://", texto, re.IGNORECASE), visual.name


def test_icone_existe() -> None:
    assert ICON_FILE.exists() and ICON_FILE.stat().st_size > 0


def test_cli_padrao_e_orb_e_aceita_atalho() -> None:
    parser = _build_parser()
    assert parser.parse_args([]).modo == "orb"
    assert parser.parse_args(["--modo", "voz"]).modo == "voz"
    assert parser.parse_args(["--criar-atalho"]).criar_atalho is True


def test_atalho_fora_do_windows_so_avisa(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(shortcut, "IS_WINDOWS", False)
    monkeypatch.setattr(shortcut, "IS_LINUX", False)
    assert "Windows" in shortcut.create_desktop_shortcut(tmp_path)


def test_instancia_unica_fora_do_windows_libera(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(windows, "IS_WINDOWS", False)
    assert windows.acquire_single_instance("teste") is True


@pytest.fixture
def live(tmp_path: Path):
    pytest.importorskip("google.genai")
    from jarvis.assistants.live_assistant import LiveAssistant

    settings = Settings(api_key="x", project_root=tmp_path)
    registry = ToolRegistry(settings, confirm=lambda title, message: False)
    observer = FakeObserver()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        assistant = LiveAssistant(settings, registry, observer=observer)
    return assistant, observer


def test_live_envia_falas_do_turno_ao_observador(live) -> None:
    assistant, observer = live
    assistant._notify_turn("  que horas sao  ", "Sao dez, senhor.")
    assert ("transcript", ("voce", "que horas sao")) in observer.events
    assert ("transcript", ("jarvis", "Sao dez, senhor.")) in observer.events


def test_live_queda_avisa_o_orb(live, monkeypatch: pytest.MonkeyPatch) -> None:
    assistant, observer = live

    async def no_sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr(asyncio, "sleep", no_sleep)
    asyncio.run(assistant._handle_disconnect(RuntimeError("rede caiu")))
    assert ("state", "offline") in observer.events
    assert any(kind == "transcript" and value[0] == "sistema" for kind, value in observer.events)
    assert ("level", 0.0) in observer.events


def test_live_ao_tocar_audio_informa_volume(live) -> None:
    assistant, observer = live

    class FakeAudio:
        def __init__(self) -> None:
            self.written: list[bytes] = []

        def write_speaker(self, data: bytes) -> None:
            self.written.append(data)

    assistant.audio = FakeAudio()
    data = _pcm(3000, samples=3000)  # 6000 bytes -> 3 fatias
    asyncio.run(assistant._play(data))
    assert b"".join(assistant.audio.written) == data
    levels = [value for kind, value in observer.events if kind == "level"]
    assert len(levels) == 3 and all(level > 0 for level in levels)


class _FakeEvent:
    def __init__(self) -> None:
        self.handlers: list = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self


class _FakeWindow:
    def __init__(self) -> None:
        self.events = type("Events", (), {})()
        self.events.loaded = _FakeEvent()
        self.events.closing = _FakeEvent()
        self.js: list[str] = []
        self.oculta = False
        self.destruida = False
        self.x, self.y = 100, 80
        self.width, self.height = 1280, 760
        self.on_top = False
        self.min_size = (440, 58)
        self.redimensionou: list[tuple[int, int]] = []
        self.moveu: list[tuple[int, int]] = []

    def resize(self, largura: int, altura: int) -> None:
        self.width, self.height = largura, altura
        self.redimensionou.append((largura, altura))

    def move(self, x: int, y: int) -> None:
        self.x, self.y = x, y
        self.moveu.append((x, y))

    def evaluate_js(self, code: str) -> None:
        self.js.append(code)

    def hide(self) -> None:
        self.oculta = True

    def show(self) -> None:
        self.oculta = False

    def restore(self) -> None:
        pass

    def destroy(self) -> None:
        self.destruida = True


class _FakeWebview:
    def __init__(self) -> None:
        self.window = _FakeWindow()
        self.started_with = None
        self.created_with: dict = {}
        tela = type("Tela", (), {})()
        tela.x, tela.y, tela.width, tela.height = 0, 0, 1920, 1080
        self.screens = [tela]

    def create_window(self, *args, **kwargs):
        self.created_with = kwargs
        return self.window

    def start(self, func, icon=None):
        self.started_with = (func, icon)


@pytest.fixture
def orb(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    import sys

    from jarvis.ui.orb_window import OrbWindow

    fake = _FakeWebview()
    monkeypatch.setitem(sys.modules, "webview", fake)
    monkeypatch.setattr(
        preferencias, "caminho_preferencias", lambda: tmp_path / "preferencias.json"
    )
    return OrbWindow(), fake


def _load(fake: _FakeWebview) -> None:
    for handler in fake.window.events.loaded.handlers:
        handler()


def _wait_js(fake: _FakeWebview, predicate, timeout: float = 1.0) -> bool:
    """O envio de JS roda numa thread propria: espera ate a condicao valer."""
    import time

    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate(fake.window.js):
            return True
        time.sleep(0.01)
    return False


def test_orb_so_manda_js_depois_de_carregar(orb) -> None:
    window, fake = orb
    window.on_state("listening")
    assert not _wait_js(fake, lambda js: js, timeout=0.1)  # ainda nao carregou
    _load(fake)
    assert _wait_js(fake, lambda js: js and js[-1] == 'window.jarvis.setState("listening")')


def test_orb_escapa_texto_da_legenda(orb) -> None:
    window, fake = orb
    _load(fake)
    window.on_transcript("jarvis", 'Diga "ola" </script>')
    assert _wait_js(fake, lambda js: any('\\"ola\\"' in code for code in js))


def test_orb_limita_frequencia_do_volume(orb) -> None:
    window, fake = orb
    _load(fake)
    assert _wait_js(fake, lambda js: len(js) >= 1)
    for _ in range(50):
        window.on_level(0.5)  # mesmo valor repetido: nao reenvia
    assert _wait_js(fake, lambda js: "window.jarvis.setLevel(0.500)" in js)
    assert sum(code.startswith("window.jarvis.setLevel") for code in fake.window.js) == 1
    window.on_level(0.0)  # silencio sempre passa (o orb precisa "desligar")
    assert _wait_js(fake, lambda js: js[-1] == "window.jarvis.setLevel(0.000)")


def test_orb_on_nunca_bloqueia_quem_chama(orb) -> None:
    import time

    window, fake = orb
    _load(fake)

    def slow(code: str) -> None:
        time.sleep(0.2)  # janela lenta para responder

    fake.window.evaluate_js = slow
    start = time.monotonic()
    for i in range(20):
        window.on_level(i / 20)
        window.on_state("speaking" if i % 2 else "listening")
    assert time.monotonic() - start < 0.1  # o loop de voz nao espera a janela


def test_orb_nunca_quebra_se_a_janela_falhar(orb) -> None:
    window, fake = orb
    for handler in fake.window.events.loaded.handlers:
        handler()

    def explode(code: str) -> None:
        raise RuntimeError("janela fechada")

    fake.window.evaluate_js = explode
    window.on_state("speaking")
    window.on_transcript("sistema", "teste")


def test_orb_start_roda_o_assistente_em_thread(orb) -> None:
    window, fake = orb
    window.start(lambda: None)
    func, icon = fake.started_with
    assert callable(func)
    assert icon is None or icon.endswith("jarvis.ico")


def test_orb_janela_grande_com_api_do_visual(orb) -> None:
    _window, fake = orb
    kwargs = fake.created_with
    assert (kwargs["width"], kwargs["height"]) == (1280, 760)  # sem chave: configuracao
    assert kwargs["min_size"] == (440, 58)  # minimo da barrinha
    from jarvis.ui.api_config import METODOS_PUBLICOS

    publicos = [n for n in dir(kwargs["js_api"]) if not n.startswith("_")]
    assert publicos == sorted(METODOS_PUBLICOS)
    assert "/*JARVIS_CONFIG*/" not in kwargs["html"]


def test_orb_envia_acoes_e_latencia(orb) -> None:
    window, fake = orb
    _load(fake)
    window.on_tool('abre "isso"', True)
    window.on_tool("delete_to_trash", False)
    window.on_latency(0.91234)
    window.on_latency(float("nan"))  # ignorado
    window.on_latency("lixo")  # type: ignore[arg-type]  # ignorado, sem levantar
    assert _wait_js(fake, lambda js: "window.jarvis.setLatency(0.912)" in js)
    assert 'window.jarvis.addTool("abre \\"isso\\"", true)' in fake.window.js
    assert 'window.jarvis.addTool("delete_to_trash", false)' in fake.window.js
    assert sum(code.startswith("window.jarvis.setLatency") for code in fake.window.js) == 1


def test_html_tem_interruptor_ver_a_tela_desligado_e_selo_da_captura() -> None:
    """Permissao "tela" no painel (desligada por padrao) + selo "vendo sua tela"."""
    html = ORB_HTML.read_text(encoding="utf-8")
    # mesmo modelo das outras permissoes: chave no fim, padrao desligado
    assert 'const CHAVES_PERM = ["apps", "internet", "email", "outros_drives", "tela"];' in html
    assert "outros_drives: false, tela: false" in html
    assert '{ id: "tela", rotulo: "Ver a tela", descricao: ' in html
    assert (
        "Só captura a tela quando você pedir, numa imagem reduzida. "
        "Nada fica gravado e, parado, não gasta RAM." in html
    )
    # selo breve da captura: nasce escondido, gancho JS exposto e excecao no mini
    assert '<div id="tela-selo" role="status" aria-live="polite" hidden>' in html
    assert "<span>vendo sua tela</span>" in html
    assert "function mostrarVendoTela(segundos)" in html
    assert "mostrarVendoTela," in html  # exposto em window.jarvis
    assert "body.mini > #tela-selo:not([hidden])" in html


def test_orb_on_vendo_tela_manda_js_e_ignora_lixo(orb) -> None:
    """Contrato do observador: True ao capturar (selo), False ao entregar (apaga)."""
    window, fake = orb
    _load(fake)
    window.on_vendo_tela(True)
    # teto de 30s na pagina: se o False nao chegar, o selo nao fica esquecido
    assert _wait_js(fake, lambda js: "window.jarvis.mostrarVendoTela(30.0)" in js)
    window.on_vendo_tela(False)  # entregou/expirou: apaga na hora
    assert _wait_js(fake, lambda js: "window.jarvis.mostrarVendoTela(0.0)" in js)
    window.on_vendo_tela("lixo")  # type: ignore[arg-type]  # nao e True: apaga, sem levantar
    assert _wait_js(
        fake,
        lambda js: sum(c.startswith("window.jarvis.mostrarVendoTela") for c in js) == 3,
    )


def test_live_fila_de_textos_envia_na_sessao_e_arma_prazo(live) -> None:
    """Chat por texto: enfileirar de outra thread e enviar como turno do usuario."""
    assistant, _observer = live
    assert assistant.enfileirar_texto("  que horas sao?  ") is True
    assert assistant.enfileirar_texto("") is False
    assert assistant.enfileirar_texto("   ") is False
    assert assistant.enfileirar_texto(123) is False  # type: ignore[arg-type]

    enviados: list = []

    class SessaoFalsa:
        async def send_client_content(self, turns, turn_complete) -> None:
            enviados.append((turns.parts[0].text, turn_complete))

    async def cenario() -> None:
        tarefa = asyncio.create_task(assistant._enviar_textos(SessaoFalsa()))
        for _ in range(100):
            if enviados:
                break
            await asyncio.sleep(0.02)
        tarefa.cancel()
        with pytest.raises(asyncio.CancelledError):
            await tarefa

    asyncio.run(cenario())
    assert enviados == [("que horas sao?", True)]
    assert assistant._reply_deadline is not None  # prazo de resposta armado


def test_live_texto_volta_para_fila_se_sessao_cair(live) -> None:
    assistant, _observer = live
    assert assistant.enfileirar_texto("oi") is True

    class SessaoCaida:
        async def send_client_content(self, turns, turn_complete) -> None:
            raise ConnectionError("sessao caiu")

    asyncio.run(assistant._enviar_textos(SessaoCaida()))
    # nao perdeu: continua na fila para a proxima sessao
    assert assistant._textos.get_nowait() == "oi"


def test_live_estilo_do_perfil_entra_no_prompt(tmp_path: Path) -> None:
    pytest.importorskip("google.genai")
    from jarvis.assistants.live_assistant import LiveAssistant

    settings = Settings(api_key="x", project_root=tmp_path, perfil_voz="mordomo", voice="Charon")
    registry = ToolRegistry(settings, confirm=lambda title, message: False)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        assistant = LiveAssistant(settings, registry, observer=FakeObserver())
    prompt = str(assistant.config.system_instruction)
    assert "Mordomo clássico" in prompt
    assert "mordomo clássico" in prompt


def test_html_tem_abinhas_principais_e_paineis() -> None:
    html = ORB_HTML.read_text(encoding="utf-8")
    assert 'id="abas-principais" role="tablist"' in html
    for aba in ("inicio", "video"):
        assert f'id="aba-{aba}"' in html
        assert f'id="painel-{aba}"' in html
        assert f'aria-controls="painel-{aba}"' in html
    # Calendario mora nas Configuracoes; Habilidades/estrela sairam (0.29.0)
    assert 'id="cfg-aba-calendario"' in html and 'id="painel-calendario"' in html
    assert 'id="aba-calendario"' not in html and 'id="aba-habilidades"' not in html
    assert 'id="painel-habilidades"' not in html
    # Calendário mês/semana/dia + formulário completo
    for trecho in ("data-cal-vista=\"mes\"", "data-cal-vista=\"semana\"", "data-cal-vista=\"dia\"",
                   "cal-f-titulo", "cal-f-data", "cal-f-inicio", "cal-f-fim", "cal-f-local",
                   "cal-f-lembrete", "cal-f-repeticao", "cal-dia-lista",
                   "calendario_listar", "calendario_salvar", "calendario_apagar"):
        assert trecho in html
    # Vídeo (criar vídeo com IA) + quiz de botões do briefing de edição
    for trecho in ("video-ia-tema", "video-ia-duracao", "video-ia-estilo",
                   "quiz-caminho", "quiz-grupos", "quiz-preset", "quiz-enviar",
                   "Editar com essas escolhas", "nível referência", "recomendado",
                   "marca-texto", "karaokê", "texto atrás da cabeça"):
        assert trecho in html
    assert 'api("enviar_texto"' in html  # pedidos vão pelo chat existente
    # Habilidades/estrela sairam da janela (0.29.0): descobre-se falando
    for trecho in ("grade-habilidades", "painel-habilidades", "aba-habilidades"):
        assert trecho not in html
    # Criar video renderiza de verdade e mostra player + baixar + roteiro
    for trecho in ("criar_video_agora", "video-player", "video-baixar", "video-roteiro",
                   "Criar o vídeo agora"):
        assert trecho in html
    # Assistente da primeira vez continua escondendo barra e painéis
    assert "body.configurando #abas-principais" in html


def test_api_calendario_sem_modulo_avisa_sem_travar(monkeypatch: pytest.MonkeyPatch) -> None:
    import sys

    from jarvis.ui.api_config import METODOS_PUBLICOS, ApiJs

    for nome in ("calendario_listar", "calendario_salvar", "calendario_apagar"):
        assert nome in METODOS_PUBLICOS
    monkeypatch.setitem(sys.modules, "jarvis.calendario", None)  # type: ignore[arg-type]
    api = ApiJs()
    listar = api.calendario_listar(2026, 12)
    assert listar["ok"] is False and listar["disponivel"] is False
    assert listar["compromissos"] == [] and "calendário" in listar["mensagem"].lower()
    salvar = api.calendario_salvar(
        {"titulo": "Dentista", "data": "2026-12-20", "inicio": "14:00", "fim": "15:00",
         "local": "Centro", "lembrete_minutos": 30, "repeticao": "semanal"}
    )
    assert salvar["ok"] is False and salvar["disponivel"] is False
    assert api.calendario_apagar("abc")["ok"] is False
    # Dados inválidos são recusados antes de qualquer backend.
    assert api.calendario_listar("2026", 13)["ok"] is False
    assert api.calendario_salvar({"titulo": "", "data": "2026-12-20"})["ok"] is False
    assert api.calendario_salvar(
        {"titulo": "X", "data": "2026-12-20", "inicio": "15:00", "fim": "14:00"}
    )["ok"] is False


def test_api_calendario_com_backend_falso(monkeypatch: pytest.MonkeyPatch) -> None:
    import sys
    import types

    from jarvis.ui.api_config import ApiJs

    guardados: dict[str, dict] = {}
    falso = types.ModuleType("jarvis.calendario")

    def criar(titulo, inicio=None, **campos):
        evento = {"id": "ev1", "titulo": titulo, "inicio": inicio, **campos}
        guardados["ev1"] = evento
        return dict(evento)

    def editar(evento_id, **campos):
        if evento_id not in guardados:
            return None
        guardados[evento_id].update(campos)
        return dict(guardados[evento_id])

    def apagar(evento_id):
        return guardados.pop(evento_id, None) is not None

    def listar_periodo(inicio, fim):
        assert inicio < fim
        return list(guardados.values())

    falso.criar = criar  # type: ignore[attr-defined]
    falso.editar = editar  # type: ignore[attr-defined]
    falso.apagar = apagar  # type: ignore[attr-defined]
    falso.listar_periodo = listar_periodo  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "jarvis.calendario", falso)

    api = ApiJs()
    criado = api.calendario_salvar(
        {"titulo": "Dentista", "data": "2026-12-20", "inicio": "14:00", "fim": "15:00",
         "local": "Centro", "lembrete_minutos": 30, "repeticao": "semanal"}
    )
    assert criado["ok"] is True
    assert criado["compromisso"] == {
        "id": "ev1", "titulo": "Dentista", "data": "2026-12-20", "inicio": "14:00",
        "fim": "15:00", "local": "Centro", "lembrete_minutos": 30, "repeticao": "semanal",
    }
    # O backend recebeu o formato dele (ISO + lembrete_minutos_antes).
    assert guardados["ev1"]["inicio"] == "2026-12-20T14:00:00"
    assert guardados["ev1"]["lembrete_minutos_antes"] == 30
    listar = api.calendario_listar(2026, 12)
    assert listar["ok"] is True and listar["disponivel"] is True
    assert [c["titulo"] for c in listar["compromissos"]] == ["Dentista"]
    editado = api.calendario_salvar(
        {"id": "ev1", "titulo": "Dentista (remarcado)", "data": "2026-12-21",
         "inicio": "16:00", "fim": "17:00", "local": "", "lembrete_minutos": None,
         "repeticao": "nenhuma"}
    )
    assert editado["ok"] is True and editado["compromisso"]["data"] == "2026-12-21"
    assert api.calendario_salvar(
        {"id": "sumiu", "titulo": "X", "data": "2026-12-21", "inicio": "", "fim": "",
         "local": "", "lembrete_minutos": None, "repeticao": "nenhuma"}
    )["ok"] is False
    assert api.calendario_apagar("ev1")["ok"] is True
    assert api.calendario_apagar("ev1")["ok"] is False


def test_orb_minimizar_canto_e_expandir(orb) -> None:
    """Barrinha 440x58 no topo centralizado, sempre por cima; expandir restaura."""
    window, fake = orb
    _load(fake)
    assert window.minimizar_canto() is True
    assert window.mini is True
    assert fake.window.redimensionou == [(440, 58)]
    assert fake.window.moveu == [((1920 - 440) // 2, 16)]  # topo centralizado
    assert fake.window.on_top is True
    assert _wait_js(fake, lambda js: "window.jarvis.setMini(true)" in js)
    # minimizar de novo nao mexe em nada
    assert window.minimizar_canto() is True
    assert fake.window.redimensionou == [(440, 58)]

    assert window.expandir() is True
    assert window.mini is False
    assert fake.window.redimensionou[-1] == (1280, 760)  # tamanho de antes
    assert fake.window.moveu[-1] == (100, 80)  # posicao de antes
    assert fake.window.on_top is False
    assert _wait_js(fake, lambda js: "window.jarvis.setMini(false)" in js)


def test_orb_mostrar_e_abrir_configuracao_expandem_a_pilula(orb) -> None:
    window, fake = orb
    _load(fake)
    assert window.minimizar_canto() is True
    window.mostrar()  # palmas/bandeja: janela inteira, nao o cantinho
    assert window.mini is False
    assert window.minimizar_canto() is True
    window.abrir_configuracao("conexoes")  # aba que nao existe mais: cai na primeira
    assert window.mini is False
    assert _wait_js(fake, lambda js: "window.jarvis.abrirConfiguracao()" in js)


def test_orb_minimizar_sem_telas_usa_a_borda_da_janela(orb) -> None:
    window, fake = orb
    fake.screens = []
    assert window.minimizar_canto() is True
    assert fake.window.moveu == [(100 + 1280 - 440, 80)]


def test_orb_minimizar_recusado_nao_quebra_nem_finge(orb) -> None:
    window, fake = orb

    def explode(*_args: object) -> None:
        raise RuntimeError("backend recusou")

    fake.window.resize = explode  # type: ignore[method-assign]
    assert window.minimizar_canto() is False
    assert window.mini is False
    assert fake.window.on_top is False  # desfaz o sempre-por-cima


def test_janela_modo_pela_api(orb) -> None:
    from jarvis.ui.api_config import METODOS_PUBLICOS, ApiJs

    window, _fake = orb
    assert "janela_modo" in METODOS_PUBLICOS
    api = ApiJs(janela=window)  # type: ignore[arg-type]
    assert api.janela_modo("mini") == {"ok": True, "mensagem": "", "modo": "mini"}
    assert window.mini is True
    assert api.janela_modo("normal")["ok"] is True
    assert window.mini is False
    for invalido in ("", "pequeno", None, 3, {"modo": "mini"}):
        resposta = api.janela_modo(invalido)
        assert resposta["ok"] is False and resposta["mensagem"]
    assert window.mini is False
    # sem janela ligada: avisa, nao levanta
    assert ApiJs().janela_modo("mini")["ok"] is False
