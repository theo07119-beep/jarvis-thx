"""0.30.0: FFmpeg embutido, barrinha Kobi por padrao, pessoinha editavel."""
import os
import sys
import types as _types
from pathlib import Path

import pytest

from jarvis.config import Settings
from jarvis.ffmpeg_bin import localizar_binario
from jarvis.ui import preferencias
from jarvis.ui.orb_window import (
    MINI_SIZE,
    ORB_HTML,
    PAINEL_SIZE,
    OrbWindow,
    ancorar_painel,
    posicao_barrinha_restaurada,
    tela_principal,
)


def test_ffmpeg_resolver_acha_embutido(tmp_path, monkeypatch):
    binario = tmp_path / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    binario.write_bytes(b"x")
    monkeypatch.setenv("JARVIS_FFMPEG_DIR", str(tmp_path))
    monkeypatch.setenv("PATH", "")
    assert localizar_binario("ffmpeg") == str(binario)


def test_render_sem_ffmpeg_no_path(tmp_path, monkeypatch):
    """Render de verdade usando so o binario embutido (PATH vazio)."""
    import shutil, subprocess
    real = shutil.which("ffmpeg")
    if not real:
        import pytest; pytest.skip("sem ffmpeg na maquina de teste")
    pasta = tmp_path / "bin"; pasta.mkdir()
    nome = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    (pasta / nome).symlink_to(real)
    monkeypatch.setenv("JARVIS_FFMPEG_DIR", str(pasta))
    monkeypatch.setenv("PATH", "")
    from jarvis.video_criacao import renderizar
    r = renderizar("teste", tmp_path / "v.mp4", roteiro="Voce: oi\nJarvis: ola")
    assert r["ok"] and (tmp_path / "v.mp4").stat().st_size > 1000


def test_barrinha_ligada_por_padrao(tmp_path):
    assert preferencias.barrinha_ligada(tmp_path / "nada.json") is True
    html = ORB_HTML.read_text(encoding="utf-8")
    assert 'id="cfg-barrinha" type="checkbox" role="switch" checked' in html
    assert "barrinhaLigada = CONFIG.modoBarrinha !== false" in html


def test_pessoinha_editavel():
    assert preferencias.pessoinha_valida({"roupa_estilo": "terno", "gesto": "calmo"})["roupa_estilo"] == "terno"
    assert preferencias.pessoinha_valida({"roupa_estilo": "lixo"}) is None
    html = ORB_HTML.read_text(encoding="utf-8")
    for id_ in ("cfg-pess-roupa", "cfg-pess-cor", "cfg-pess-cabelo", "cfg-pess-pele", "cfg-pess-gesto"):
        assert id_ in html
    js = Path("src/jarvis/ui/visuais/pessoinha.js").read_text(encoding="utf-8")
    assert "JARVIS_PESSOINHA" in js and "heroi" in js and "cacheado" in js


def test_builds_baixam_ffmpeg_embutido():
    assert "baixar_ffmpeg.py" in Path("packaging/build.ps1").read_text(encoding="utf-8")
    assert "baixar_ffmpeg.py" in Path("packaging/build-linux.sh").read_text(encoding="utf-8")
    assert "ffmpeg-bin" in Path("packaging/jarvis.spec").read_text(encoding="utf-8")


# ------------------------------------------------- barrinha: monitor e painel
# Regressao: nascia no monitor secundario (primeira tela da lista), o hover
# expandia a janela gigante de volta para o monitor antigo. Agora lembra
# onde foi arrastada, o hover abre um painelzinho ancorado na mesma tela e
# a janela grande so vem a pedido explicito.

PRINCIPAL = (0, 0, 1920, 1080)
SECUNDARIA_ESQ = (-1920, 0, 1920, 1080)  # monitor a esquerda: x negativo
SECUNDARIA_DIR = (1920, 0, 1366, 768)


def test_tela_principal_e_a_da_origem_nao_a_primeira_da_lista():
    assert tela_principal([SECUNDARIA_ESQ, PRINCIPAL]) == PRINCIPAL
    assert tela_principal([SECUNDARIA_DIR, PRINCIPAL]) == PRINCIPAL
    assert tela_principal([SECUNDARIA_DIR]) == SECUNDARIA_DIR  # sem origem: primeira
    assert tela_principal([]) is None


def test_posicao_restaurada_lembra_monitor_e_cai_para_principal_se_sumiu():
    salva = {"x": -1200, "y": 40, "tela": {"x": -1920, "y": 0, "largura": 1920, "altura": 1080}}
    telas = [SECUNDARIA_ESQ, PRINCIPAL]
    assert posicao_barrinha_restaurada(salva, telas) == (-1200, 40)
    # monitor salvo sumiu: topo centralizado da PRINCIPAL, nunca do secundario
    assert posicao_barrinha_restaurada(salva, [PRINCIPAL, SECUNDARIA_DIR]) == (
        (1920 - MINI_SIZE[0]) // 2, 16,
    )
    # sem nada salvo: principal, mesmo com o secundario primeiro na lista
    assert posicao_barrinha_restaurada(None, [SECUNDARIA_ESQ, PRINCIPAL]) == (
        (1920 - MINI_SIZE[0]) // 2, 16,
    )
    # resolucao mudou mas o ponto ainda cai numa tela: fica nela, preso dentro
    assert posicao_barrinha_restaurada(
        {"x": 1800, "y": 30, "tela": {"x": 0, "y": 0, "largura": 2560, "altura": 1440}},
        [PRINCIPAL],
    ) == (1920 - MINI_SIZE[0], 30)
    # sem lista de telas: devolve o ponto salvo (o sistema posiciona o resto)
    assert posicao_barrinha_restaurada(salva, []) == (-1200, 40)
    assert posicao_barrinha_restaurada(None, []) is None


def test_ancorar_painel_na_mesma_tela_sem_vazar():
    # barrinha no topo: painel cresce para baixo, centralizado nela
    pos, cima = ancorar_painel(PRINCIPAL, (740, 16, *MINI_SIZE))
    assert pos == (750, 16) and cima is False
    assert PAINEL_SIZE[0] <= MINI_SIZE[0] and PAINEL_SIZE[1] <= 560  # painelzinho, nao gigante
    # barrinha perto da borda de baixo: cresce para cima, base alinhada nela
    pos, cima = ancorar_painel(PRINCIPAL, (740, 980, *MINI_SIZE))
    assert cima is True and pos[1] + PAINEL_SIZE[1] == 980 + MINI_SIZE[1]
    # colada no chao, a margem da tela manda: painel inteiro dentro da tela
    pos, cima = ancorar_painel(PRINCIPAL, (740, 1000, *MINI_SIZE))
    assert cima is True and pos[1] + PAINEL_SIZE[1] <= 1080 - 16
    # barrinha na beirada direita/esquerda: preso dentro da tela
    pos, _ = ancorar_painel(PRINCIPAL, (1900, 16, *MINI_SIZE))
    assert pos[0] + PAINEL_SIZE[0] <= 1920 - 16
    pos, _ = ancorar_painel(SECUNDARIA_ESQ, (-1910, 16, *MINI_SIZE))
    assert -1920 + 16 <= pos[0] and pos[0] + PAINEL_SIZE[0] <= 0


def test_preferencias_posicao_barrinha_ida_e_volta_e_lixo(tmp_path):
    arquivo = tmp_path / "preferencias.json"
    assert preferencias.salvar_posicao_barrinha(-1200, 40, SECUNDARIA_ESQ, arquivo) is True
    assert preferencias.posicao_barrinha_inicial(arquivo) == {
        "x": -1200, "y": 40,
        "tela": {"x": -1920, "y": 0, "largura": 1920, "altura": 1080},
    }
    for lixo in ({"x": "10", "y": 0}, {"x": True, "y": 0}, {"x": 1.5, "y": 0},
                 {"x": 10**9, "y": 0}, "nada", None):
        assert preferencias.posicao_barrinha_valida(lixo) is None
    # tela invalida nao mata o ponto
    assert preferencias.posicao_barrinha_valida(
        {"x": 5, "y": 6, "tela": {"x": 0, "y": 0, "largura": 10, "altura": 10}}
    ) == {"x": 5, "y": 6, "tela": None}
    assert preferencias.salvar_posicao_barrinha("x", 0, None, arquivo) is False


class _EventoFalso:
    def __init__(self):
        self.handlers = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self


class _JanelaFalsa:
    def __init__(self):
        self.events = _types.SimpleNamespace(
            loaded=_EventoFalso(), closing=_EventoFalso(), moved=_EventoFalso()
        )
        self.x, self.y = 100, 80
        self.width, self.height = 1280, 760
        self.on_top = False
        self.min_size = MINI_SIZE
        self.redimensionou = []
        self.moveu = []
        self.js = []

    def resize(self, largura, altura):
        self.width, self.height = largura, altura
        self.redimensionou.append((largura, altura))

    def move(self, x, y):
        self.x, self.y = x, y
        self.moveu.append((x, y))

    def evaluate_js(self, codigo):
        self.js.append(codigo)

    def hide(self):
        pass

    def show(self):
        pass

    def restore(self):
        pass

    def destroy(self):
        pass


def _orb_com_telas(monkeypatch, tmp_path, telas, salva=None):
    """OrbWindow nascendo barrinha, com monitores falsos na ordem dada."""
    arquivo = tmp_path / "preferencias.json"
    monkeypatch.setattr(preferencias, "caminho_preferencias", lambda: arquivo)
    if salva is not None:
        preferencias.salvar_posicao_barrinha(salva[0], salva[1], salva[2], arquivo)
    janela = _JanelaFalsa()
    fake = _types.SimpleNamespace(screens=[
        _types.SimpleNamespace(x=t[0], y=t[1], width=t[2], height=t[3]) for t in telas
    ], created={})

    def create_window(*args, **kwargs):
        fake.created = kwargs
        janela.x, janela.y = kwargs.get("x", janela.x), kwargs.get("y", janela.y)
        janela.width, janela.height = kwargs["width"], kwargs["height"]
        return janela

    fake.create_window = create_window
    monkeypatch.setitem(sys.modules, "webview", fake)
    orb = OrbWindow(Settings(api_key="chave-teste", project_root=tmp_path))
    return orb, janela, fake, arquivo


def test_barrinha_nasce_na_principal_mesmo_com_secundario_primeiro(monkeypatch, tmp_path):
    orb, janela, fake, _ = _orb_com_telas(
        monkeypatch, tmp_path, [SECUNDARIA_ESQ, PRINCIPAL]
    )
    assert orb.modo == "mini" and orb.mini is True
    assert (fake.created["x"], fake.created["y"]) == ((1920 - MINI_SIZE[0]) // 2, 16)
    assert (fake.created["width"], fake.created["height"]) == MINI_SIZE


def test_barrinha_nasce_onde_foi_deixada_e_volta_se_monitor_sumiu(monkeypatch, tmp_path):
    orb, janela, fake, _ = _orb_com_telas(
        monkeypatch, tmp_path, [PRINCIPAL, SECUNDARIA_ESQ],
        salva=(-1200, 40, SECUNDARIA_ESQ),
    )
    assert (fake.created["x"], fake.created["y"]) == (-1200, 40)
    orb2, janela2, fake2, _ = _orb_com_telas(
        monkeypatch, tmp_path, [PRINCIPAL, SECUNDARIA_DIR],
        salva=(-1200, 40, SECUNDARIA_ESQ),  # monitor da esquerda nao existe mais
    )
    assert (fake2.created["x"], fake2.created["y"]) == ((1920 - MINI_SIZE[0]) // 2, 16)


def test_hover_abre_painelzinho_ancorado_e_recolhe_para_a_ancora(monkeypatch, tmp_path):
    orb, janela, fake, arquivo = _orb_com_telas(
        monkeypatch, tmp_path, [SECUNDARIA_ESQ, PRINCIPAL]
    )
    # Theo arrasta a barrinha para a tela principal, num canto qualquer
    janela.x, janela.y = 1300, 24
    assert orb.abrir_painel() is True
    assert orb.modo == "painel" and orb.painel is True and orb.mini is False
    assert janela.redimensionou[-1] == PAINEL_SIZE  # 460x540, nunca 1280x760
    assert janela.moveu[-1][1] == 24  # ancorado no topo da barrinha
    assert 0 <= janela.moveu[-1][0] and janela.moveu[-1][0] + PAINEL_SIZE[0] <= 1920
    assert janela.on_top is True
    # posicao/monitor persistidos para a proxima abertura
    salva = preferencias.posicao_barrinha_inicial(arquivo)
    assert (salva["x"], salva["y"]) == (1300, 24)
    assert salva["tela"] == {"x": 0, "y": 0, "largura": 1920, "altura": 1080}
    # tirar o mouse: recolhe para a ancora exata
    assert orb.minimizar_canto() is True
    assert orb.modo == "mini"
    assert janela.redimensionou[-1] == MINI_SIZE
    assert janela.moveu[-1] == (1300, 24)


def test_hover_no_monitor_negativo_e_perto_do_chao(monkeypatch, tmp_path):
    orb, janela, fake, arquivo = _orb_com_telas(
        monkeypatch, tmp_path, [PRINCIPAL, SECUNDARIA_ESQ],
        salva=(-1000, 980, SECUNDARIA_ESQ),
    )
    assert orb.abrir_painel() is True
    x, y = janela.moveu[-1]
    assert -1920 <= x and x + PAINEL_SIZE[0] <= 0  # nao vaza para a principal
    assert y + PAINEL_SIZE[1] == 980 + MINI_SIZE[1]  # cresceu para cima
    assert orb.minimizar_canto() is True
    assert janela.moveu[-1] == (-1000, 980)


def test_janela_grande_explicita_fica_na_tela_da_barrinha(monkeypatch, tmp_path):
    orb, janela, fake, arquivo = _orb_com_telas(
        monkeypatch, tmp_path, [SECUNDARIA_ESQ, PRINCIPAL]
    )
    # janela grande morava no secundario; barrinha arrastada para a principal
    orb._pos_normal = (-1500, 100)
    janela.x, janela.y = 700, 16
    assert orb.expandir() is True
    assert orb.modo == "normal"
    assert janela.redimensionou[-1] == (1280, 760)
    x, y = janela.moveu[-1]
    assert 0 <= x and x + 1280 <= 1920  # centralizada na principal, nao no antigo
    assert janela.on_top is False


def test_arrastar_barrinha_atualiza_ancora(monkeypatch, tmp_path):
    orb, janela, fake, arquivo = _orb_com_telas(monkeypatch, tmp_path, [PRINCIPAL])
    orb._suprimir_moved_ate = 0.0
    for handler in janela.events.moved.handlers:
        handler(555, 33)
    assert orb._pos_barrinha == (555, 33)
    if orb._timer_persistir is not None:
        orb._timer_persistir.cancel()
    orb._persistir_posicao_barrinha()
    assert preferencias.posicao_barrinha_inicial(arquivo)["x"] == 555


def test_janela_modo_painel_pela_api(monkeypatch, tmp_path):
    from jarvis.ui.api_config import ApiJs

    orb, janela, fake, arquivo = _orb_com_telas(monkeypatch, tmp_path, [PRINCIPAL])
    api = ApiJs(janela=orb)
    assert api.janela_modo("painel") == {"ok": True, "mensagem": "", "modo": "painel"}
    assert janela.redimensionou[-1] == PAINEL_SIZE
    assert api.janela_modo("mini")["ok"] is True and orb.mini is True
    assert api.janela_modo("gigante")["ok"] is False


def test_hover_html_histerese_e_painel_com_rolagem():
    html = ORB_HTML.read_text(encoding="utf-8")
    assert 'alternarModo("painel")' in html  # hover abre painel, nao "normal"
    assert "hoverTimer" in html and "modoPendente" in html  # histerese + coalesce
    assert "body.painel .secao-principal" in html
    assert "body.painel .config-corpo { overflow-y: auto; }" in html
    assert 'id="btn-janela-grande"' in html


# ------------------------------------------------------- estabilidade/leveza

def test_pessoinha_desenha_sem_erro():
    """Regressao: 'pulo' usado antes da declaracao (TDZ) = pessoinha nao abria."""
    import shutil
    import subprocess

    js = Path("src/jarvis/ui/visuais/pessoinha.js").read_text(encoding="utf-8")
    assert "typeof pulo" not in js
    assert js.index("const pulo") < js.index("const cy")
    node = shutil.which("node")
    if not node:
        pytest.skip("sem node para executar os visuais")
    roteiro = r"""
global.window = global;
let defs = [];
global.JarvisVisuais = { registrar: (d) => defs.push(d) };
const fs = require("fs"), path = require("path");
for (const f of fs.readdirSync("src/jarvis/ui/visuais").sort())
  eval(fs.readFileSync(path.join("src/jarvis/ui/visuais", f), "utf8"));
const grad = { addColorStop() {} };
const ctx = () => new Proxy({}, {
  get: (o, k) => k === "createRadialGradient" || k === "createLinearGradient"
    ? () => grad : (o[k] !== undefined ? o[k] : () => {}),
  set: (o, k, v) => { o[k] = v; return true; },
});
const cores = { fundo:"#000", primaria:"#2EA8FF", destaque:"#8FE3FF" };
for (const def of defs) for (const estado of ["idle","listening","thinking","speaking","offline"]) {
  const inst = def.criar();
  for (let i = 0; i < 3; i++)
    inst.desenhar(ctx(), { t: i * 0.7, dt: 0.016, x: 0, y: 0, w: 420, h: 400,
      estado, nivel: 0.6, mistura: 0.5, agitacao: 0.5, previa: false, cores });
}
console.log("visuais-ok", defs.length);
"""
    r = subprocess.run([node, "-e", roteiro], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert "visuais-ok 21" in r.stdout


def test_receive_vazio_nao_gira_e_desiste_para_reconectar(monkeypatch):
    """Sessao que devolve receive() vazio na hora: espera e derruba, sem spin."""
    import asyncio
    import time

    from jarvis.assistants import live_assistant as live

    monkeypatch.setattr(live, "RECEIVE_VAZIO_ESPERA_S", 0.01)
    monkeypatch.setattr(live, "RECEIVE_VAZIO_MAX_ESPERA_S", 0.02)
    monkeypatch.setattr(live, "RECEIVE_VAZIOS_MAX", 5)
    chamadas = [0]

    class SessaoVazia:
        async def receive(self):
            chamadas[0] += 1
            return
            yield  # pragma: no cover

    assistente = object.__new__(live.LiveAssistant)
    comecou = time.monotonic()
    with pytest.raises(ConnectionError):
        asyncio.run(assistente._receive(SessaoVazia()))
    assert chamadas[0] == 5  # nao girou milhares de vezes
    assert time.monotonic() - comecou >= 0.05  # esperou entre as voltas


def test_filas_de_audio_com_teto_nao_levantam():
    import asyncio

    from jarvis.assistants.voice_output import VoiceOutput

    async def cenario():
        fila: asyncio.Queue = asyncio.Queue(maxsize=2)
        voz = VoiceOutput(fila, observer=object())  # type: ignore[arg-type]
        for i in range(10):
            voz.on_model_audio(bytes([i]) * 4)  # nunca QueueFull
        assert fila.qsize() == 2
        assert fila.get_nowait() == bytes([8]) * 4  # ficou o mais novo

    asyncio.run(cenario())


def test_fila_de_comandos_js_com_teto(monkeypatch, tmp_path):
    orb, janela, fake, arquivo = _orb_com_telas(monkeypatch, tmp_path, [PRINCIPAL])
    for i in range(3000):
        orb._enqueue(f"window.jarvis.setState({i})")
    assert orb._commands.qsize() <= 1000


def test_pagina_leve_fps_dpr_e_polling():
    html = ORB_HTML.read_text(encoding="utf-8")
    assert "1000 / 12" in html and "1000 / 30" in html  # teto de fps por modo
    assert "Math.min(window.devicePixelRatio || 1, 1.25)" in html  # DPR com teto
    assert "}, 20000);" in html  # polling de tema espacado (era 5s)
    assert 'corpo.classList.contains("mini")) return;' in html  # nao na barrinha
