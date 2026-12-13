"""Camera (webcam): o Jarvis enxerga o que a pessoa mostra, estilo Homem de Ferro.

Como funciona: com a camera LIGADA pela pessoa (botao na janela ou engrenagem >
Geral > "Camera"), o modo padrao e o LEVE (0.21.0, pensado para PC fraco):
captura pedida em 640x480, previa pequena (320 px) a ~10 quadros por segundo e
so ~1 quadro por segundo (512 px) para a sessao Gemini Live. Se codificar for
rapido por varios quadros, a qualidade sobe um degrau (ate 640 px no Leve; o
modo Normal, opcional nas configuracoes, chega a 768 px); se demorar, desce e
a previa espaça os quadros — quadro atrasado e descartado, nunca enfileirado,
para a imagem nao ficar travando atras da realidade. A janela mostra a
previa com indicador de camera ativa: a pessoa sempre sabe o que o Jarvis esta
vendo. Havendo mais de uma camera, o indice escolhido diz qual usar.

Privacidade e regra:
- a camera comeca DESLIGADA e so liga com acao da pessoa (a preferencia salva
  lembra a escolha; escondido na bandeja ou fechado, ela desliga);
- quadro nenhum e gravado nem salvo em disco: cada quadro existe so na memoria,
  e enviado para a conversa e esquecido;
- sem camera no computador (ou sem a biblioteca de captura), nada quebra: a voz
  continua normal e a tela avisa "Nao encontrei uma camera neste computador".

Captura no Windows: DirectShow via ``pygrabber`` (+ ``comtypes``), bibliotecas
gratuitas e leves. No Linux: OpenCV (``opencv-python-headless``, V4L2) atras
da mesma interface de grafo, entao o resto da captura nao muda. A conversao
para JPEG usa o Pillow, que ja vem no Jarvis (icone da bandeja).
Tudo e importado tarde e protegido: sem essas bibliotecas, so a camera falta.
"""

from __future__ import annotations

import base64
import io
import logging
import sys
import threading
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

logger = logging.getLogger(__name__)

LOG_NOME = "camera.log"
_LOG_MAX_BYTES = 512 * 1024

INTERVALO_ENVIO_S = 1.0  # ~1 quadro/segundo ao Gemini: presenca sem estourar cota
INTERVALO_QUADRO_S = INTERVALO_ENVIO_S  # nome antigo (live_assistant dorme nele)
INTERVALO_PREVIA_S = 0.1  # previa a ~10fps no modo leve (quadro pequeno, barato)
INTERVALO_MIN_ENVIO_S = 0.9  # throttle: quadro_jpeg nao entrega mais rapido que isso
LADO_MAX = 768  # maior lado do quadro enviado ao Gemini
PREVIA_LADO_MAX = 480  # maior lado da previa mostrada na janela
QUALIDADE_JPEG = 75
PREVIA_QUALIDADE_JPEG = 70
# Qualidade adaptativa: (lado envio, qualidade envio, lado previa, qualidade previa),
# do mais leve ao mais pesado. Comeca leve, sobe so com folego, desce na hora se travar.
NIVEIS_QUALIDADE: tuple[tuple[int, int, int, int], ...] = (
    (512, 58, 320, 55),
    (640, 68, 400, 62),
    (LADO_MAX, QUALIDADE_JPEG, PREVIA_LADO_MAX, PREVIA_QUALIDADE_JPEG),
)
# Modos de qualidade (engrenagem > Geral > Camera). Padrao: leve (PC fraco agradece).
QUALIDADE_LEVE = "leve"
QUALIDADE_NORMAL = "normal"
QUALIDADES_CAMERA: tuple[str, ...] = (QUALIDADE_LEVE, QUALIDADE_NORMAL)
# modo -> (degrau inicial, degrau maximo, intervalo base da previa, largura pedida)
MODOS_CAMERA: dict[str, tuple[int, int, float, int]] = {
    QUALIDADE_LEVE: (0, 1, 0.1, 640),
    QUALIDADE_NORMAL: (1, 2, 0.125, 854),
}
INTERVALO_PREVIA_MAX_S = 0.34  # previa espacada ao maximo quando o PC esta sofrendo
QUADRO_ATRASADO_S = 0.6  # quadro mais velho que isso e descartado (nunca enfileira)


def normalizar_qualidade(valor: object) -> str:
    """Modo de qualidade valido; qualquer coisa estranha vira o padrao leve."""
    return valor if isinstance(valor, str) and valor in MODOS_CAMERA else QUALIDADE_LEVE


CODIFICACAO_LENTA_S = 0.12  # acima disso, desce um degrau de qualidade
CODIFICACAO_RAPIDA_S = 0.04  # abaixo disso conta como folego para subir de volta
QUADROS_RAPIDOS_PARA_SUBIR = 8
ESPERA_INICIO_S = 8.0  # tempo maximo para a camera responder ao ligar
ESPERA_QUADRO_S = 2.0  # tempo maximo esperando cada quadro
FALHAS_SEGUIDAS_MAX = 3  # quadros que nao chegam seguidos = camera sumiu/parou
QUADRO_FRESCO_S = 3.0  # quadro mais velho que isso nao e enviado de novo

MSG_SEM_CAMERA = "Não encontrei uma câmera neste computador."
MSG_CAMERA_FALHOU = "Não consegui ligar a câmera. A voz continua normal, senhor."
MSG_CAMERA_PAROU = "A câmera parou de responder e foi desligada. A voz continua normal."
MSG_CAMERA_LIGADA = "Pronto! O Jarvis está vendo pela câmera. Pergunte: o que você está vendo?"
MSG_CAMERA_DESLIGADA = "Câmera desligada. Voltei a ser só voz."


def caminho_log() -> Path:
    """``camera.log`` na pasta de logs (``%APPDATA%\\Jarvis\\logs`` no instalado)."""
    from jarvis.config import pasta_logs

    return pasta_logs() / LOG_NOME


def registrar_log(mensagem: str, caminho: Path | None = None) -> None:
    """Anota um evento da camera em ``camera.log`` (diagnostico, sem quadros).

    Nunca levanta excecao e o arquivo e limitado (passou do teto, recomeca).
    Nenhum quadro, imagem ou dado da camera entra aqui: so eventos e erros.
    """
    try:
        arquivo = caminho or caminho_log()
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        if arquivo.exists() and arquivo.stat().st_size > _LOG_MAX_BYTES:
            arquivo.write_text("", encoding="utf-8")
        linha = f"{datetime.now():%Y-%m-%d %H:%M:%S} {mensagem}\n"
        with arquivo.open("a", encoding="utf-8") as saida:
            saida.write(linha)
    except Exception:  # noqa: BLE001 - log nunca derruba o Jarvis
        logger.debug("nao consegui gravar o camera.log", exc_info=True)


# --------------------------------------------------------------------- quadros
def _imagem_bgr(quadro: Any) -> Any:
    """Quadro cru BGR -> imagem Pillow (canais ainda BGR; troca so depois de reduzir).

    Trocar os canais no quadro inteiro era o passo mais caro em PC fraco: agora a
    imagem e reduzida primeiro e a troca acontece na copia pequena.
    """
    from PIL import Image

    forma = getattr(quadro, "shape", None)
    if not isinstance(forma, tuple) or len(forma) != 3 or forma[2] != 3:
        raise ValueError(f"quadro com formato inesperado: {forma!r}")
    altura, largura = int(forma[0]), int(forma[1])
    if not (0 < largura <= 4096 and 0 < altura <= 4096):
        raise ValueError(f"quadro com tamanho inesperado: {largura}x{altura}")
    bruto = quadro.tobytes()
    if len(bruto) != largura * altura * 3:
        raise ValueError("quadro com bytes a menos que o esperado")
    return Image.frombytes("RGB", (largura, altura), bruto)


def _jpeg_reduzido(imagem_bgr: Any, lado_max: int, qualidade: int) -> bytes:
    """Reduz (barato, BILINEAR) e so entao troca BGR->RGB na copia pequena."""
    from PIL import Image

    copia = imagem_bgr.copy()
    copia.thumbnail((lado_max, lado_max), Image.BILINEAR, reducing_gap=2.0)
    azul, verde, vermelho = copia.split()
    return _para_jpeg(Image.merge("RGB", (vermelho, verde, azul)), qualidade)


def codificar_quadro(
    quadro: Any,
    *,
    lado_max: int = LADO_MAX,
    qualidade: int = QUALIDADE_JPEG,
    previa_lado_max: int = PREVIA_LADO_MAX,
    previa_qualidade: int = PREVIA_QUALIDADE_JPEG,
) -> tuple[bytes, str]:
    """Quadro cru da camera -> (JPEG para o Gemini, previa data URI para a janela).

    Args:
        quadro: array (altura, largura, 3) em ordem BGR, como o DirectShow
            entrega (o pygrabber ja vira a imagem de cabeca para cima). So
            precisa de ``shape`` e ``tobytes()``.
        lado_max/qualidade: teto e qualidade do JPEG enviado ao Gemini.
        previa_lado_max/previa_qualidade: idem para a previa da janela.

    Returns:
        ``(jpeg, previa)``: JPEG de no maximo ``lado_max`` px e a previa menor
        como ``data:image/jpeg;base64,...`` (imagem local, sem rede na pagina).

    Raises:
        ValueError: quadro com formato/tamanho inesperado.
        ImportError: sem Pillow (a camera fica indisponivel, a voz nao).
    """
    imagem = _imagem_bgr(quadro)
    jpeg = _jpeg_reduzido(imagem, lado_max, qualidade)
    previa_uri = "data:image/jpeg;base64," + base64.b64encode(
        _jpeg_reduzido(imagem, previa_lado_max, previa_qualidade)
    ).decode("ascii")
    return jpeg, previa_uri


def _para_jpeg(imagem: Any, qualidade: int) -> bytes:
    buffer = io.BytesIO()
    imagem.save(buffer, format="JPEG", quality=qualidade)
    return buffer.getvalue()


class GrafoCaptura(Protocol):
    """O que a captura precisa do grafo DirectShow (pygrabber ``FilterGraph``)."""

    def get_input_devices(self) -> list[str]: ...

    def add_video_input_device(self, index: int) -> None: ...

    def add_sample_grabber(self, callback: Callable[[Any], None]) -> None: ...

    def add_null_render(self) -> None: ...

    def prepare_preview_graph(self) -> None: ...

    def run(self) -> None: ...

    def stop(self) -> None: ...

    def grab_frame(self) -> bool: ...


def listar_cameras_linux() -> list[str]:
    """Cameras em ``/dev/video*`` com o nome de ``/sys/class/video4linux``."""
    dispositivos: list[str] = []
    for no in sorted(Path("/dev").glob("video[0-9]*")):
        nome = ""
        try:
            nome = (
                (Path("/sys/class/video4linux") / no.name / "name")
                .read_text(encoding="utf-8", errors="ignore")
                .strip()
            )
        except OSError:
            pass
        dispositivos.append(nome or f"Câmera {no.name}")
    return dispositivos


class _GrafoOpenCV:
    """Camera do Linux (OpenCV/V4L2) com a mesma cara do grafo DirectShow.

    ``grab_frame`` le um quadro na hora e entrega pelo callback, igual ao
    pygrabber: o resto da captura (previa, qualidade adaptativa, descarte de
    quadro atrasado) nao precisa saber o sistema.
    """

    def __init__(self, cv2: Any = None) -> None:
        if cv2 is None:
            import cv2 as _cv2

            cv2 = _cv2
        self._cv2 = cv2
        self._captura: Any = None
        self._indice = 0
        self._callback: Callable[[Any], None] | None = None

    def get_input_devices(self) -> list[str]:
        return listar_cameras_linux()

    def add_video_input_device(self, index: int) -> None:
        self._indice = int(index)
        # CAP_V4L2 evita o backend GStreamer (mais lento e com mais dependencias).
        backend = getattr(self._cv2, "CAP_V4L2", 0)
        self._captura = self._cv2.VideoCapture(self._indice, backend)
        if not self._captura.isOpened():
            raise RuntimeError("camera nao abriu (ocupada ou sem permissao)")

    def add_sample_grabber(self, callback: Callable[[Any], None]) -> None:
        self._callback = callback

    def add_null_render(self) -> None:
        pass

    def prepare_preview_graph(self) -> None:
        if self._captura is not None:
            self._captura.set(self._cv2.CAP_PROP_FRAME_WIDTH, 640)
            self._captura.set(self._cv2.CAP_PROP_FRAME_HEIGHT, 480)
            self._captura.set(self._cv2.CAP_PROP_BUFFERSIZE, 1)

    def run(self) -> None:
        pass

    def stop(self) -> None:
        if self._captura is not None:
            try:
                self._captura.release()
            except Exception:  # noqa: BLE001
                logger.debug("falha ao soltar a camera do Linux", exc_info=True)
            self._captura = None

    def grab_frame(self) -> bool:
        if self._captura is None or self._callback is None:
            return False
        ok, quadro = self._captura.read()
        if not ok or quadro is None:
            return False
        self._callback(quadro)  # OpenCV entrega BGR, igual ao DirectShow
        return True


def _fabrica_grafo_padrao() -> GrafoCaptura:
    """Cria o grafo de captura de verdade (import tardio e protegido)."""
    if sys.platform.startswith("linux"):
        return _GrafoOpenCV()  # type: ignore[return-value]
    from pygrabber.dshow_graph import FilterGraph

    return FilterGraph()  # type: ignore[return-value]


def _inicializar_com() -> Callable[[], None]:
    """Inicializa o COM nesta thread (a captura roda numa thread propria).

    Devolve a funcao de encerrar; sem comtypes/Windows, devolve um nada.
    """
    try:
        import comtypes

        comtypes.CoInitialize()
    except Exception:  # noqa: BLE001 - fora do Windows nao ha COM para inicializar
        return lambda: None

    def encerrar() -> None:
        try:
            comtypes.CoUninitialize()
        except Exception:  # noqa: BLE001
            logger.debug("falha ao encerrar o COM da camera", exc_info=True)

    return encerrar


class CapturaCamera:
    """Captura quadros da camera escolhida, numa thread propria, sem gravar nada.

    A thread dona do grafo DirectShow pede um quadro por vez (``grab_frame``)
    a ~4fps para a previa fluida, codifica o JPEG de envio so ~1x/s (o resto
    e so previa), guarda so o mais recente e avisa a previa. Parar e so
    sinalizar: a propria thread desliga o grafo (objeto COM nao troca de thread).
    """

    def __init__(
        self,
        *,
        indice: int = 0,
        fabrica_grafo: Callable[[], GrafoCaptura] | None = None,
        codificador: Callable[[Any], tuple[bytes, str]] | None = None,
        intervalo_s: float = INTERVALO_PREVIA_S,
        espera_inicio_s: float = ESPERA_INICIO_S,
        ao_previa: Callable[[str], None] | None = None,
        ao_falha: Callable[[str], None] | None = None,
        relogio: Callable[[], float] = time.monotonic,
        qualidade: str = QUALIDADE_LEVE,
    ) -> None:
        self.indice = indice if isinstance(indice, int) and not isinstance(indice, bool) else 0
        self._fabrica_grafo = fabrica_grafo or _fabrica_grafo_padrao
        self._codificador = codificador
        self._relogio = relogio
        self.qualidade = normalizar_qualidade(qualidade)
        nivel_inicial, self._nivel_max, intervalo_base, self._largura_alvo = MODOS_CAMERA[
            self.qualidade
        ]
        self._intervalo_base_s = intervalo_base
        padrao = intervalo_s == INTERVALO_PREVIA_S
        self._intervalo_s = intervalo_base if padrao else max(intervalo_base, intervalo_s)
        self._espera_inicio_s = espera_inicio_s
        self._ao_previa = ao_previa
        self._ao_falha = ao_falha
        self._trava = threading.Lock()
        self._thread: threading.Thread | None = None
        self._parar = threading.Event()
        self._pronto = threading.Event()
        self._quadro_chegou = threading.Event()
        self._quadro_cru: Any = None
        self._quadro_em = 0.0
        self._jpeg: bytes | None = None
        self._jpeg_em = 0.0
        self._ultimo_envio_em: float | None = None
        self._nivel = nivel_inicial  # degrau atual de NIVEIS_QUALIDADE (adaptativo)
        self._quadros_rapidos = 0
        self._previa = ""
        self._ativa = False
        self._erro = ""
        self.nome = ""

    @property
    def ativa(self) -> bool:
        """True enquanto a camera esta capturando de verdade."""
        return self._ativa

    @property
    def erro(self) -> str:
        """Mensagem simples do ultimo problema ("" se nenhum)."""
        return self._erro

    def quadro_jpeg(self) -> bytes | None:
        """JPEG mais recente para o Gemini, se fresco e fora do throttle.

        Entrega no maximo ~1 quadro/segundo (``INTERVALO_MIN_ENVIO_S``), mesmo
        com a captura/previa a ~4fps: quem chama rapido demais recebe None.
        """
        with self._trava:
            if not self._ativa or self._jpeg is None:
                return None
            agora = self._relogio()
            if agora - self._jpeg_em > QUADRO_FRESCO_S:
                return None
            if (
                self._ultimo_envio_em is not None
                and agora - self._ultimo_envio_em < INTERVALO_MIN_ENVIO_S
            ):
                return None
            self._ultimo_envio_em = agora
            return self._jpeg

    def iniciar(self) -> tuple[bool, str]:
        """Liga a camera e espera o primeiro sinal de vida (ou o erro).

        Returns:
            ``(True, "")`` capturando; ``(False, mensagem simples)`` sem camera,
            sem biblioteca ou com a camera ocupada/quebrada. Nunca levanta.
        """
        with self._trava:
            if self._thread is not None and self._thread.is_alive():
                return (True, "") if self._ativa else (False, self._erro or MSG_CAMERA_FALHOU)
            self._parar.clear()
            self._pronto.clear()
            self._quadro_chegou.clear()
            self._ultimo_envio_em = None
            self._erro = ""
            self._thread = threading.Thread(target=self._rodar, name="jarvis-camera", daemon=True)
            self._thread.start()
        if not self._pronto.wait(self._espera_inicio_s):
            self.parar()
            registrar_log("camera nao respondeu a tempo ao ligar")
            return False, MSG_CAMERA_FALHOU
        if self._ativa:
            return True, ""
        return False, self._erro or MSG_CAMERA_FALHOU

    def parar(self) -> bool:
        """Desliga a camera (a thread encerra o grafo). True se parou."""
        self._parar.set()
        thread = self._thread
        if thread is None or thread is threading.current_thread():
            return True
        thread.join(3.0)
        parou = not thread.is_alive()
        if parou:
            with self._trava:
                self._thread = None
        else:
            logger.warning("a thread da camera demorou para parar")
        return parou

    # ------------------------------------------------------------------ thread
    def _rodar(self) -> None:
        encerrar_com = _inicializar_com()
        grafo: GrafoCaptura | None = None
        try:
            try:
                grafo = self._fabrica_grafo()
            except Exception:  # noqa: BLE001 - sem pygrabber/comtypes: so falta a camera
                logger.warning("biblioteca de captura indisponivel", exc_info=True)
                registrar_log("biblioteca de captura indisponivel (pygrabber/OpenCV)")
                self._erro = MSG_SEM_CAMERA
                return
            dispositivos = list(grafo.get_input_devices() or [])
            if not dispositivos or not 0 <= self.indice < len(dispositivos):
                registrar_log(
                    f"camera de indice {self.indice} nao existe ({len(dispositivos)} encontrada(s))"
                )
                self._erro = MSG_SEM_CAMERA
                return
            self.nome = str(dispositivos[self.indice])
            grafo.add_video_input_device(self.indice)
            self._escolher_formato(grafo, self._largura_alvo)
            grafo.add_sample_grabber(self._recebeu_quadro)
            grafo.add_null_render()
            grafo.prepare_preview_graph()
            grafo.run()
            self._ativa = True
            self._pronto.set()
            registrar_log(
                f"camera ligada: {self.nome} (modo {self.qualidade}, "
                f"degrau {self._nivel}, previa a cada {self._intervalo_s:.2f}s)"
            )
            self._capturar(grafo)
        except Exception:  # noqa: BLE001 - camera ocupada/quebrada nunca derruba o Jarvis
            logger.warning("falha na captura da camera", exc_info=True)
            registrar_log("falha na captura da camera (ocupada ou com problema)")
            if not self._erro:
                self._erro = MSG_CAMERA_FALHOU
            if self._ativa and self._ao_falha is not None:
                self._avisar_falha(MSG_CAMERA_PAROU)
        finally:
            self._ativa = False
            self._pronto.set()
            with self._trava:
                self._jpeg = None
                self._previa = ""
            if grafo is not None:
                try:
                    grafo.stop()
                except Exception:  # noqa: BLE001
                    logger.debug("falha ao parar o grafo da camera", exc_info=True)
            encerrar_com()
            registrar_log("camera desligada")

    def _capturar(self, grafo: GrafoCaptura) -> None:
        falhas = 0
        while not self._parar.is_set():
            self._quadro_chegou.clear()
            try:
                grafo.grab_frame()
            except Exception:  # noqa: BLE001 - vira falha contada abaixo
                logger.debug("grab_frame falhou", exc_info=True)
            if not self._quadro_chegou.wait(ESPERA_QUADRO_S):
                if self._parar.is_set():
                    return
                falhas += 1
                if falhas >= FALHAS_SEGUIDAS_MAX:
                    registrar_log("quadros pararam de chegar; desligando a camera")
                    self._erro = MSG_CAMERA_PAROU
                    self._avisar_falha(MSG_CAMERA_PAROU)
                    return
                continue
            falhas = 0
            cru, self._quadro_cru = self._quadro_cru, None
            if cru is None:
                continue
            if self._relogio() - self._quadro_em > QUADRO_ATRASADO_S:
                continue  # atrasado: descarta e pede um fresco (nunca enfileira)
            comecou = self._relogio()
            try:
                jpeg, previa = self._codificar(cru)
            except Exception:  # noqa: BLE001 - um quadro ruim nao mata a captura
                logger.debug("falha ao codificar quadro da camera", exc_info=True)
                continue
            self._ajustar_qualidade(self._relogio() - comecou)
            with self._trava:
                if jpeg is not None:  # None = so previa neste quadro (envio ~1/s)
                    self._jpeg = jpeg
                    self._jpeg_em = self._relogio()
                self._previa = previa
            if self._ao_previa is not None:
                try:
                    self._ao_previa(previa)
                except Exception:  # noqa: BLE001 - a janela nunca derruba a captura
                    logger.debug("falha ao mandar a previa da camera", exc_info=True)
            # Desconta o tempo de codificar: a previa fica perto dos ~4fps.
            restante = self._intervalo_s - (self._relogio() - comecou)
            if restante > 0:
                self._parar.wait(restante)

    def _codificar(self, cru: Any) -> tuple[bytes | None, str]:
        """Codifica um quadro: previa sempre; JPEG de envio so quando vence ~1s."""
        if self._codificador is not None:  # codificador injetado (testes): os dois
            return self._codificador(cru)
        lado, qualidade, previa_lado, previa_qualidade = NIVEIS_QUALIDADE[self._nivel]
        imagem = _imagem_bgr(cru)
        previa_uri = "data:image/jpeg;base64," + base64.b64encode(
            _jpeg_reduzido(imagem, previa_lado, previa_qualidade)
        ).decode("ascii")
        with self._trava:
            envio_venceu = (
                self._jpeg is None or self._relogio() - self._jpeg_em >= INTERVALO_MIN_ENVIO_S
            )
        jpeg = _jpeg_reduzido(imagem, lado, qualidade) if envio_venceu else None
        return jpeg, previa_uri

    def _ajustar_qualidade(self, duracao_s: float) -> None:
        """Adaptativo: devagar -> desce degrau e espaca a previa; rapido -> sobe.

        Niveis_qualidade vai do leve (0) ao pesado (2); cada modo tem seu teto
        (leve sobe no maximo ate 1). O intervalo da previa acompanha: PC sofrendo
        recebe menos quadros por segundo em vez de travar a janela.
        """
        if duracao_s > CODIFICACAO_LENTA_S:
            self._quadros_rapidos = 0
            if self._nivel > 0:
                self._nivel -= 1
                registrar_log(f"camera: qualidade reduzida (degrau {self._nivel})")
            self._intervalo_s = min(INTERVALO_PREVIA_MAX_S, self._intervalo_s * 1.5)
        elif duracao_s < CODIFICACAO_RAPIDA_S:
            self._quadros_rapidos += 1
            if self._quadros_rapidos >= QUADROS_RAPIDOS_PARA_SUBIR:
                self._quadros_rapidos = 0
                if self._nivel < self._nivel_max:
                    self._nivel += 1
                    registrar_log(f"camera: qualidade aumentada (degrau {self._nivel})")
                self._intervalo_s = max(self._intervalo_base_s, self._intervalo_s / 1.5)
        else:
            self._quadros_rapidos = 0

    def _recebeu_quadro(self, quadro: Any) -> None:
        """Callback do DirectShow (outra thread): guarda SO o quadro mais novo."""
        self._quadro_cru = quadro
        self._quadro_em = self._relogio()
        self._quadro_chegou.set()

    def _avisar_falha(self, mensagem: str) -> None:
        if self._ao_falha is None:
            return
        try:
            self._ao_falha(mensagem)
        except Exception:  # noqa: BLE001
            logger.debug("falha ao avisar problema da camera", exc_info=True)

    @staticmethod
    def _escolher_formato(grafo: GrafoCaptura, largura_alvo: int = 640) -> None:
        """Pede um formato modesto (perto da largura do modo) para gastar menos CPU.

        Nem toda camera aceita trocar o formato: qualquer erro aqui e ignorado
        e vale o formato padrao dela (o JPEG e reduzido depois, de qualquer jeito).
        """
        try:
            entrada = grafo.get_input_device()  # type: ignore[attr-defined]
            formatos = entrada.get_formats()
            candidatos = [
                f for f in formatos if isinstance(f, dict) and 320 <= int(f.get("width", 0)) <= 1280
            ]
            if not candidatos:
                return
            melhor = min(
                candidatos,
                key=lambda f: (
                    abs(int(f["width"]) - largura_alvo)
                    + abs(int(f["height"]) - largura_alvo * 3 // 4)
                ),
            )
            entrada.set_format(int(melhor["index"]))
        except Exception:  # noqa: BLE001 - formato padrao da camera serve
            logger.debug("nao consegui escolher o formato da camera", exc_info=True)


class GerenciadorCamera:
    """Estado da camera para o resto do Jarvis: desejada (preferencia) x ativa.

    - ``alternar(True/False)`` e o botao da janela/engrenagem: salva a
      preferencia e liga/desliga na hora, com mensagem simples para a tela;
    - ``suspender()`` desliga sem esquecer a escolha (janela escondida na
      bandeja: nada de camera sem a janela aberta);
    - ``retomar()`` religa ao voltar para a janela, se a escolha era ligada;
    - ``quadro_jpeg()`` e o que a sessao Live envia (~1 quadro/segundo).
    """

    def __init__(
        self,
        *,
        indice: int = 0,
        fabrica_captura: Callable[..., CapturaCamera] | None = None,
        salvar_preferencia: Callable[[bool], bool] | None = None,
        carregar_preferencia: Callable[[], bool] | None = None,
        ao_previa: Callable[[str], None] | None = None,
        ao_estado: Callable[[bool, str], None] | None = None,
        qualidade: str = QUALIDADE_LEVE,
    ) -> None:
        self.qualidade = normalizar_qualidade(qualidade)
        self.indice = indice if isinstance(indice, int) and not isinstance(indice, bool) else 0
        self._fabrica_captura = fabrica_captura or CapturaCamera
        self._salvar = salvar_preferencia or _salvar_preferencia_padrao
        self._ao_previa = ao_previa
        self._ao_estado = ao_estado
        self._trava = threading.Lock()
        self._captura: CapturaCamera | None = None
        try:
            self._desejada = (
                bool(carregar_preferencia())
                if carregar_preferencia
                else _carregar_preferencia_padrao()
            )
        except Exception:  # noqa: BLE001 - sem preferencia legivel, desligada
            logger.debug("nao consegui ler a preferencia da camera", exc_info=True)
            self._desejada = False

    @property
    def desejada(self) -> bool:
        """A escolha salva da pessoa (True = quer a camera ligada com a janela)."""
        return self._desejada

    @property
    def ativa(self) -> bool:
        """True enquanto a camera esta capturando de verdade."""
        captura = self._captura
        return captura is not None and captura.ativa

    def estado(self) -> dict[str, Any]:
        """Resumo para a tela: escolha salva, capturando ou nao, nome da camera."""
        captura = self._captura
        return {
            "camera": self._desejada,
            "camera_ativa": self.ativa,
            "camera_nome": captura.nome if captura is not None else "",
            "camera_indice": self.indice,
            "camera_qualidade": self.qualidade,
        }

    def quadro_jpeg(self) -> bytes | None:
        """JPEG mais recente para a sessao Live; None com a camera desligada."""
        captura = self._captura
        return captura.quadro_jpeg() if captura is not None else None

    def alternar(self, ligado: bool) -> dict[str, Any]:
        """Botao da janela/engrenagem: liga/desliga na hora e salva a escolha."""
        if ligado:
            ok, mensagem = self._iniciar_captura()
            self._desejada = ok  # sem camera, nao fica tentando sozinho depois
            self._salvar_preferencia(ok)
            if ok:
                registrar_log("camera ligada pelo botao")
                return {"ok": True, "mensagem": MSG_CAMERA_LIGADA, **self.estado()}
            self._avisar_estado(False, mensagem)
            return {"ok": False, "mensagem": mensagem, **self.estado()}
        self._parar_captura()
        self._desejada = False
        self._salvar_preferencia(False)
        registrar_log("camera desligada pelo botao")
        self._avisar_estado(False, "")
        return {"ok": True, "mensagem": MSG_CAMERA_DESLIGADA, **self.estado()}

    def suspender(self) -> None:
        """Desliga a captura sem esquecer a escolha (janela escondida/fechando)."""
        if self.ativa:
            registrar_log("camera suspensa (janela escondida ou fechando)")
        self._parar_captura()
        self._avisar_estado(False, "")

    def encerrar(self) -> None:
        """Sair de verdade: desliga tudo (a escolha salva continua para a proxima)."""
        self.suspender()

    def retomar(self) -> None:
        """Janela visivel de novo: religa se a escolha salva era ligada.

        Roda em segundo plano para nao atrasar a janela abrindo; se a camera
        sumiu, avisa na tela e a voz segue normal.
        """
        if not self._desejada or self.ativa:
            return
        threading.Thread(
            target=self._retomar_agora, name="jarvis-camera-retomar", daemon=True
        ).start()

    def _retomar_agora(self) -> None:
        ok, mensagem = self._iniciar_captura()
        if ok:
            registrar_log("camera retomada (preferencia ligada)")
            self._avisar_estado(True, "")
        else:
            registrar_log(f"nao consegui retomar a camera: {mensagem}")
            self._avisar_estado(False, mensagem)

    # ------------------------------------------------------------------ pecas
    def _iniciar_captura(self) -> tuple[bool, str]:
        with self._trava:
            if self.ativa:
                return True, ""
            try:
                captura = self._fabrica_captura(
                    indice=self.indice,
                    ao_previa=self._ao_previa,
                    ao_falha=self._captura_falhou,
                    qualidade=self.qualidade,
                )
            except TypeError:  # fabrica antiga (testes): sem o parametro qualidade
                captura = self._fabrica_captura(
                    indice=self.indice,
                    ao_previa=self._ao_previa,
                    ao_falha=self._captura_falhou,
                )
            ok, mensagem = captura.iniciar()
            self._captura = captura if ok else None
            return ok, mensagem

    def _parar_captura(self) -> None:
        with self._trava:
            captura, self._captura = self._captura, None
        if captura is not None:
            captura.parar()
        if self._ao_previa is not None:
            try:
                self._ao_previa("")
            except Exception:  # noqa: BLE001
                logger.debug("falha ao limpar a previa da camera", exc_info=True)

    def _captura_falhou(self, mensagem: str) -> None:
        """A camera parou sozinha no meio da sessao: avisa e limpa a previa."""
        with self._trava:
            self._captura = None
        if self._ao_previa is not None:
            try:
                self._ao_previa("")
            except Exception:  # noqa: BLE001
                logger.debug("falha ao limpar a previa da camera", exc_info=True)
        self._avisar_estado(False, mensagem)

    def _salvar_preferencia(self, ligado: bool) -> None:
        try:
            if not self._salvar(ligado):
                logger.warning("nao consegui salvar a preferencia da camera")
        except Exception:  # noqa: BLE001 - salvar nunca derruba o botao
            logger.warning("falha ao salvar a preferencia da camera", exc_info=True)

    def _avisar_estado(self, ativa: bool, mensagem: str) -> None:
        if self._ao_estado is None:
            return
        try:
            self._ao_estado(ativa, mensagem)
        except Exception:  # noqa: BLE001 - a janela nunca derruba a camera
            logger.debug("falha ao avisar estado da camera", exc_info=True)


def _salvar_preferencia_padrao(ligado: bool) -> bool:
    from jarvis.ui import preferencias

    return preferencias.atualizar({preferencias.CHAVE_CAMERA: ligado})


def _carregar_preferencia_padrao() -> bool:
    from jarvis.ui import preferencias

    return preferencias.carregar().get(preferencias.CHAVE_CAMERA) is True
