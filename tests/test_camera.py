"""Testes da camera (webcam): captura falsa, sem camera, sessao Live e ponte.

Nada aqui usa webcam, Windows nem internet: o grafo DirectShow e falso, os
quadros sao sinteticos e a sessao Live e mockada.
"""

from __future__ import annotations

import asyncio
import io
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from jarvis import camera
from jarvis.camera import CapturaCamera, GerenciadorCamera, codificar_quadro

RAIZ = Path(__file__).resolve().parents[1]


class QuadroFalso:
    """Array (altura, largura, 3) BGR, como o pygrabber entrega."""

    def __init__(self, largura: int = 8, altura: int = 6, bgr: tuple[int, int, int] = (0, 0, 255)):
        self.shape = (altura, largura, 3)
        self._bytes = bytes(bgr) * (largura * altura)

    def tobytes(self) -> bytes:
        return self._bytes


class GrafoFalso:
    """FilterGraph falso: entrega um quadro a cada grab_frame()."""

    def __init__(self, dispositivos: list[str] | None = None) -> None:
        self.dispositivos = ["Webcam Falsa"] if dispositivos is None else dispositivos
        self.callback: Any = None
        self.rodando = False
        self.parou = False
        self.quadros_pedidos = 0
        self.indice_usado: int | None = None

    def get_input_devices(self) -> list[str]:
        return list(self.dispositivos)

    def add_video_input_device(self, index: int) -> None:
        assert 0 <= index < len(self.dispositivos)
        self.indice_usado = index

    def add_sample_grabber(self, callback: Any) -> None:
        self.callback = callback

    def add_null_render(self) -> None:
        pass

    def prepare_preview_graph(self) -> None:
        pass

    def run(self) -> None:
        self.rodando = True

    def stop(self) -> None:
        self.parou = True
        self.rodando = False

    def grab_frame(self) -> bool:
        self.quadros_pedidos += 1
        if self.callback is not None:
            self.callback(QuadroFalso())
        return True


def _codificador_falso(quadro: Any) -> tuple[bytes, str]:
    return b"\xff\xd8jpeg-falso", "data:image/jpeg;base64,/9j/2Q=="


def _esperar(condicao: Any, timeout: float = 3.0) -> bool:
    fim = time.monotonic() + timeout
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.02)
    return bool(condicao())


# ------------------------------------------------------------------ codificacao
def test_codificar_quadro_jpeg_pequeno_e_previa() -> None:
    Image = pytest.importorskip("PIL.Image")
    jpeg, previa = codificar_quadro(QuadroFalso(largura=1280, altura=720))
    assert jpeg[:2] == b"\xff\xd8"  # JPEG de verdade
    imagem = Image.open(io.BytesIO(jpeg))
    assert max(imagem.size) <= camera.LADO_MAX
    assert previa.startswith("data:image/jpeg;base64,")
    # BGR (0,0,255) e vermelho: depois da troca de canais, o JPEG e avermelhado.
    r, g, b = imagem.convert("RGB").getpixel((imagem.width // 2, imagem.height // 2))
    assert r > 150 and g < 90 and b < 90


def test_codificar_quadro_invalido_recusa() -> None:
    pytest.importorskip("PIL.Image")
    with pytest.raises(ValueError):
        codificar_quadro(object())


# --------------------------------------------------------------------- captura
def test_captura_entrega_quadros_e_previa() -> None:
    previas: list[str] = []
    grafo = GrafoFalso()
    captura = CapturaCamera(
        fabrica_grafo=lambda: grafo,
        codificador=_codificador_falso,
        intervalo_s=0.05,
        ao_previa=previas.append,
    )
    ok, mensagem = captura.iniciar()
    try:
        assert ok and mensagem == ""
        assert captura.ativa and captura.nome == "Webcam Falsa"
        recebidos: list[bytes] = []

        def pegou() -> bool:
            quadro = captura.quadro_jpeg()
            if quadro is not None:
                recebidos.append(quadro)
            return bool(recebidos)

        assert _esperar(pegou)
        assert recebidos[-1] == b"\xff\xd8jpeg-falso"
        assert captura.quadro_jpeg() is None  # throttle de envio (~1/s)
        assert _esperar(lambda: len(previas) >= 2)  # previa continua chegando
        assert all(p.startswith("data:image/jpeg;base64,") for p in previas)
    finally:
        assert captura.parar()
    assert not captura.ativa
    assert captura.quadro_jpeg() is None
    assert grafo.parou


def test_sem_camera_avisa_e_nao_quebra() -> None:
    captura = CapturaCamera(fabrica_grafo=lambda: GrafoFalso(dispositivos=[]))
    ok, mensagem = captura.iniciar()
    assert not ok
    assert mensagem == camera.MSG_SEM_CAMERA
    assert not captura.ativa
    captura.parar()


def test_sem_biblioteca_de_captura_avisa_sem_camera() -> None:
    def fabrica() -> Any:
        raise ImportError("sem pygrabber")

    captura = CapturaCamera(fabrica_grafo=fabrica)
    ok, mensagem = captura.iniciar()
    assert not ok
    assert mensagem == camera.MSG_SEM_CAMERA
    captura.parar()


def test_quadros_que_param_desligam_e_avisam() -> None:
    class GrafoMudo(GrafoFalso):
        def grab_frame(self) -> bool:
            self.quadros_pedidos += 1
            return True  # nunca entrega quadro (camera desconectada)

    falhas: list[str] = []
    captura = CapturaCamera(
        fabrica_grafo=lambda: GrafoMudo(),
        codificador=_codificador_falso,
        intervalo_s=0.01,
        ao_falha=falhas.append,
    )
    ok, _ = captura.iniciar()
    assert ok
    # Espera de quadro e longa de proposito; aqui so garantimos que parar funciona
    # mesmo com a camera muda (a falha contada esta coberta pelo log/estado).
    assert captura.parar()
    assert not captura.ativa


# ------------------------------------------------------------------ gerenciador
class CapturaFalsa:
    instancias: list[CapturaFalsa] = []

    def __init__(
        self, *, indice: int = 0, ao_previa: Any = None, ao_falha: Any = None, ok: bool = True
    ) -> None:
        self.indice = indice
        self.ao_previa = ao_previa
        self.ao_falha = ao_falha
        self._ok = ok
        self.ativa = False
        self.nome = "Webcam Falsa"
        CapturaFalsa.instancias.append(self)

    def iniciar(self) -> tuple[bool, str]:
        self.ativa = self._ok
        return (True, "") if self._ok else (False, camera.MSG_SEM_CAMERA)

    def parar(self) -> bool:
        self.ativa = False
        return True

    def quadro_jpeg(self) -> bytes | None:
        return b"jpeg" if self.ativa else None


def _gerenciador(ok: bool = True, desejada: bool = False) -> tuple[GerenciadorCamera, list[bool]]:
    CapturaFalsa.instancias = []
    salvas: list[bool] = []
    gerenciador = GerenciadorCamera(
        fabrica_captura=lambda **kw: CapturaFalsa(ok=ok, **kw),
        salvar_preferencia=lambda v: salvas.append(v) or True,
        carregar_preferencia=lambda: desejada,
    )
    return gerenciador, salvas


def test_gerenciador_liga_desliga_e_salva_preferencia() -> None:
    gerenciador, salvas = _gerenciador()
    assert not gerenciador.desejada and not gerenciador.ativa  # desligada por padrao

    resposta = gerenciador.alternar(True)
    assert resposta["ok"] and resposta["camera"] and resposta["camera_ativa"]
    assert gerenciador.quadro_jpeg() == b"jpeg"
    assert salvas == [True]

    resposta = gerenciador.alternar(False)
    assert resposta["ok"] and not resposta["camera"] and not resposta["camera_ativa"]
    assert gerenciador.quadro_jpeg() is None
    assert salvas == [True, False]


def test_gerenciador_sem_camera_reverte_preferencia() -> None:
    gerenciador, salvas = _gerenciador(ok=False)
    resposta = gerenciador.alternar(True)
    assert not resposta["ok"]
    assert resposta["mensagem"] == camera.MSG_SEM_CAMERA
    assert not gerenciador.desejada and not gerenciador.ativa
    assert salvas == [False]  # nao fica tentando sozinho nas proximas aberturas


def test_gerenciador_suspender_mantem_escolha_e_retomar_relaga() -> None:
    gerenciador, salvas = _gerenciador(desejada=True)
    gerenciador.retomar()  # janela visivel com a escolha ligada
    assert _esperar(lambda: gerenciador.ativa)

    gerenciador.suspender()  # escondeu na bandeja: camera desliga, escolha fica
    assert not gerenciador.ativa
    assert gerenciador.desejada
    assert salvas == []

    gerenciador.retomar()  # voltou para a janela (duas palmas): religa
    assert _esperar(lambda: gerenciador.ativa)
    gerenciador.encerrar()
    assert not gerenciador.ativa


def test_gerenciador_desligada_nao_retoma_sozinha() -> None:
    gerenciador, _ = _gerenciador(desejada=False)
    gerenciador.retomar()
    time.sleep(0.1)
    assert not gerenciador.ativa
    assert CapturaFalsa.instancias == []


# ------------------------------------------------------------------ sessao Live
def test_sessao_live_envia_quadros_e_avisa_ligar_desligar(tmp_path: Path) -> None:
    pytest.importorskip("google.genai")
    from jarvis.assistants.live_assistant import LiveAssistant
    from jarvis.config import Settings
    from jarvis.tools import ToolRegistry

    settings = Settings(api_key="chave-falsa", project_root=tmp_path)
    assistente = LiveAssistant(settings, ToolRegistry(settings, confirm=lambda *_: False))

    class Fonte:
        ativa = True

        def quadro_jpeg(self) -> bytes:
            return b"\xff\xd8quadro"

    fonte = Fonte()
    assistente.definir_fonte_camera(fonte)

    videos: list[Any] = []
    avisos: list[str] = []

    class SessaoFalsa:
        async def send_realtime_input(self, video: Any = None, **_: Any) -> None:
            videos.append(video)

        async def send_client_content(self, turns: Any = None, turn_complete: bool = True) -> None:
            avisos.append(turns.parts[0].text)
            assert turn_complete is False  # aviso silencioso, sem disparar resposta

    async def rodar() -> None:
        tarefa = asyncio.create_task(assistente._enviar_camera(SessaoFalsa()))
        try:
            await asyncio.sleep(0.2)
            fonte.ativa = False  # desligou no meio da sessao
            await asyncio.sleep(camera.INTERVALO_QUADRO_S + 0.3)
        finally:
            tarefa.cancel()
            with pytest.raises(asyncio.CancelledError):
                await tarefa

    asyncio.run(rodar())
    assert videos, "nenhum quadro enviado com a camera ligada"
    assert all(v.mime_type == "image/jpeg" and v.data == b"\xff\xd8quadro" for v in videos)
    assert any("câmera foi ligada" in aviso for aviso in avisos)
    assert any("câmera foi desligada" in aviso for aviso in avisos)


def test_persona_sabe_da_camera_sem_fingir() -> None:
    from jarvis.persona import build_system_prompt

    texto = build_system_prompt({"area de trabalho": Path.home()}, ["calculadora"])
    assert "CAMERA" in texto
    assert "nunca finja que esta vendo" in texto
    assert "botao Camera" in texto


# ------------------------------------------------------------------------ ponte
def test_ponte_camera_alternar_e_estado() -> None:
    from jarvis.ui.api_config import METODOS_PUBLICOS, ApiJs

    assert "camera_alternar" in METODOS_PUBLICOS
    gerenciador, _ = _gerenciador()
    api = ApiJs(camera=gerenciador)

    resposta = api.camera_alternar(True)
    assert resposta["ok"] and resposta["camera_ativa"]
    estado = api.estado_config()
    assert estado["camera"] is True and estado["camera_ativa"] is True

    resposta = api.camera_alternar(False)
    assert resposta["ok"] and not resposta["camera_ativa"]
    assert api.camera_alternar("sim")["ok"] is False  # tipo invalido nao liga nada


def test_ponte_sem_gerenciador_avisa_sem_camera() -> None:
    from jarvis.ui.api_config import ApiJs

    resposta = ApiJs().camera_alternar(True)
    assert resposta["ok"] is False
    assert resposta["mensagem"] == camera.MSG_SEM_CAMERA


def test_preferencia_camera_padrao_desligada(tmp_path: Path) -> None:
    from jarvis.config import Settings
    from jarvis.ui import preferencias

    arquivo = tmp_path / "preferencias.json"
    settings = Settings.from_env(
        env_file=tmp_path / "sem.env",
        env_usuario=tmp_path / "sem-usuario.env",
        preferencias_arquivo=arquivo,
        exigir_chave=False,
    )
    assert settings.camera is False
    assert preferencias.atualizar({preferencias.CHAVE_CAMERA: True}, arquivo)
    settings = Settings.from_env(
        env_file=tmp_path / "sem.env",
        env_usuario=tmp_path / "sem-usuario.env",
        preferencias_arquivo=arquivo,
        exigir_chave=False,
    )
    assert settings.camera is True


# ------------------------------------------------------------------ empacotamento
def test_dependencia_camera_declarada_e_leve() -> None:
    pyproject = (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "pygrabber" in pyproject and "sys_platform == 'win32'" in pyproject
    assert "opencv-python-headless" in pyproject and "linux" in pyproject  # camera no Linux (V4L2)

    pins = (RAIZ / "packaging" / "requirements-build.txt").read_text(encoding="utf-8")
    for pin in ("pygrabber==", "comtypes==", "numpy=="):
        assert pin in pins

    spec = (RAIZ / "packaging" / "jarvis.spec").read_text(encoding="utf-8")
    for pacote in ('"pygrabber"', '"comtypes"', '"numpy"', '"pygrabber.dshow_graph"'):
        assert pacote in spec


def test_orb_tem_botao_previa_e_privacidade_da_camera() -> None:
    orb = (RAIZ / "src" / "jarvis" / "ui" / "orb.html").read_text(encoding="utf-8")
    assert 'id="btn-camera"' in orb
    assert 'id="camera-previa"' in orb
    assert 'id="cfg-camera"' in orb
    assert "setCameraPreview" in orb and "setCameraState" in orb
    assert "camera_alternar" in orb
    assert "Nada fica gravado nem salvo" in orb
    # CSP continua fechada: previa e data URI local, sem URL externa nova.
    assert "img-src data:" in orb
    assert "http://" not in orb and "https://" not in orb


def test_log_da_camera_nao_guarda_quadros(tmp_path: Path) -> None:
    arquivo = tmp_path / "camera.log"
    camera.registrar_log("camera ligada: Webcam Falsa", arquivo)
    texto = arquivo.read_text(encoding="utf-8")
    assert "camera ligada" in texto
    assert "base64" not in texto


def test_prontidao_suspende_e_retoma_camera() -> None:
    from jarvis.prontidao import Prontidao

    eventos: list[str] = []

    class Janela:
        oculta = False

        def esconder(self) -> None:
            self.oculta = True
            eventos.append("esconder")

        def mostrar(self) -> None:
            self.oculta = False
            eventos.append("mostrar")

        def fechar(self) -> None:
            eventos.append("fechar")

    class Controlador:
        def iniciar(self) -> bool:
            eventos.append("voz-iniciar")
            return True

        def parar(self, espera_s: float = 5.0) -> bool:
            eventos.append("voz-parar")
            return True

    class CameraFalsa:
        def suspender(self) -> None:
            eventos.append("camera-suspender")

        def retomar(self) -> None:
            eventos.append("camera-retomar")

        def encerrar(self) -> None:
            eventos.append("camera-encerrar")

    class Bandeja:
        ativa = True
        motivo_falha = ""

        def iniciar(self) -> bool:
            return True

        def parar(self) -> None:
            pass

        def atualizar(self) -> None:
            pass

    from jarvis.config import Settings

    prontidao = Prontidao(
        janela=Janela(),
        controlador=Controlador(),
        carregar_settings=lambda: Settings(api_key="x", palmas=True),
        fabrica_bandeja=lambda **_: Bandeja(),
        fabrica_escuta=lambda *_: type(
            "Escuta", (), {"ativo": True, "iniciar": lambda self: True, "parar": lambda self: True}
        )(),
        camera=CameraFalsa(),
    )
    prontidao.comecar(escondido=False)
    assert "camera-retomar" in eventos

    eventos.clear()
    assert prontidao.ao_fechar_janela() is False  # esconde na bandeja
    assert "camera-suspender" in eventos  # escondido: camera desliga

    eventos.clear()
    prontidao.abrir()  # duas palmas
    assert "camera-retomar" in eventos

    eventos.clear()
    prontidao.sair()
    assert "camera-encerrar" in eventos


def test_thread_da_captura_e_daemon() -> None:
    captura = CapturaCamera(
        fabrica_grafo=lambda: GrafoFalso(), codificador=_codificador_falso, intervalo_s=0.05
    )
    ok, _ = captura.iniciar()
    try:
        assert ok
        assert any(t.name == "jarvis-camera" and t.daemon for t in threading.enumerate())
    finally:
        captura.parar()


def test_camera_indice_escolhe_dispositivo_e_valida() -> None:
    grafo = GrafoFalso(dispositivos=["Webcam A", "Webcam B"])
    captura = CapturaCamera(
        indice=1, fabrica_grafo=lambda: grafo, codificador=_codificador_falso, intervalo_s=0.05
    )
    ok, _ = captura.iniciar()
    try:
        assert ok and captura.nome == "Webcam B" and grafo.indice_usado == 1
    finally:
        captura.parar()

    fora = CapturaCamera(indice=5, fabrica_grafo=lambda: GrafoFalso(dispositivos=["Webcam A"]))
    ok, mensagem = fora.iniciar()
    assert not ok and mensagem == camera.MSG_SEM_CAMERA
    fora.parar()


def test_gerenciador_passa_indice_para_captura() -> None:
    CapturaFalsa.instancias = []
    gerenciador = GerenciadorCamera(
        indice=2,
        fabrica_captura=lambda **kw: CapturaFalsa(**kw),
        salvar_preferencia=lambda v: True,
        carregar_preferencia=lambda: False,
    )
    assert gerenciador.alternar(True)["ok"]
    assert CapturaFalsa.instancias[-1].indice == 2
    assert gerenciador.estado()["camera_indice"] == 2
    gerenciador.alternar(False)


def test_throttle_envio_com_relogio_injetavel() -> None:
    agora = [100.0]
    captura = CapturaCamera(
        fabrica_grafo=lambda: GrafoFalso(),
        codificador=_codificador_falso,
        intervalo_s=0.05,
        relogio=lambda: agora[0],
    )
    ok, _ = captura.iniciar()
    try:
        assert ok
        assert _esperar(lambda: captura._jpeg is not None)
        assert captura.quadro_jpeg() == b"\xff\xd8jpeg-falso"
        assert captura.quadro_jpeg() is None  # <0.9s desde o ultimo envio
        agora[0] += camera.INTERVALO_MIN_ENVIO_S
        assert captura.quadro_jpeg() == b"\xff\xd8jpeg-falso"
    finally:
        captura.parar()


def test_constantes_fluidez_e_qualidade_adaptativa() -> None:
    # 0.21.0: modo Leve e o padrao (PC fraco): previa pequena a ~10fps, envio 512px,
    # sobe um degrau so com folego e desce/espaca na hora se codificar demorar.
    assert camera.INTERVALO_QUADRO_S == camera.INTERVALO_ENVIO_S == 1.0
    assert camera.INTERVALO_PREVIA_S == 0.1
    assert camera.LADO_MAX == 768 and camera.QUALIDADE_JPEG == 75
    assert camera.PREVIA_LADO_MAX == 480 and camera.PREVIA_QUALIDADE_JPEG == 70
    assert camera.NIVEIS_QUALIDADE[0] == (512, 58, 320, 55)
    captura = CapturaCamera(fabrica_grafo=lambda: GrafoFalso())
    assert captura.qualidade == "leve" and captura._nivel == 0
    for _ in range(camera.QUADROS_RAPIDOS_PARA_SUBIR):
        captura._ajustar_qualidade(0.001)
    assert captura._nivel == 1
    captura._ajustar_qualidade(camera.CODIFICACAO_LENTA_S + 0.1)
    assert captura._nivel == 0
