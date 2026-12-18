"""Acordar com duas palmas: deteccao local do padrao, sem gravar nada.

Privacidade: o audio do microfone e analisado em pedacinhos de 10 ms, na hora, e
descartado em seguida. Nada e gravado, salvo ou enviado para lugar nenhum: o
detector so reconhece o padrao "explosao curta e forte, silencio, outra explosao
curta e forte" (duas palmas) e avisa. Quem liga/desliga e a pessoa, nas
configuracoes (engrenagem > Geral > "Acordar com duas palmas", desligado por
padrao); a escuta so roda com a janela escondida na bandeja.

Como o detector separa palma de fala/teclado/porta:
- palma e um transiente de banda larga: pico muito alto, com muita energia em
  frequencias altas (o "estalo"), e decai em menos de ~150 ms;
- fala e sustentada e concentrada em frequencias baixas/medias: nao decai rapido
  nem tem o mesmo estalo;
- tecla e parecida, mas bem mais fraca que uma palma (o limiar absoluto barra);
- porta/batida e grave (pouca energia aguda) e costuma durar mais;
- ruido continuo (ventilador, TV) vira o "chao" adaptativo: o limiar sobe junto.

O detector e puro (sem microfone): ``alimentar(bytes_pcm16)`` devolve True no
instante em que a segunda palma e confirmada. Quem abre o microfone de verdade e
``EscutaPalmas`` (thread propria, mesmo padrao do teste de microfone).
"""

from __future__ import annotations

import array
import logging
import math
import sys
import threading
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

LOG_NOME = "palmas.log"
_LOG_MAX_BYTES = 512 * 1024


def caminho_log() -> Path:
    """``palmas.log`` na pasta de logs (``%APPDATA%\\Jarvis\\logs`` no instalado)."""
    from jarvis.config import pasta_logs

    return pasta_logs() / LOG_NOME


def registrar_log(mensagem: str, caminho: Path | None = None) -> None:
    """Anota um evento das palmas/bandeja em ``palmas.log`` (diagnostico).

    Sem isso, quando a bandeja nao aparece no PC da pessoa, nao ha como saber o
    motivo: a falha era engolida em silencio. Nunca levanta excecao e o arquivo
    e limitado (passou do teto, recomeca) para nao crescer para sempre.
    """
    try:
        arquivo = caminho or caminho_log()
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        if arquivo.exists() and arquivo.stat().st_size > _LOG_MAX_BYTES:
            arquivo.write_text("", encoding="utf-8")
        linha = f"{datetime.now():%Y-%m-%d %H:%M:%S} {mensagem}\n"
        with arquivo.open("a", encoding="utf-8") as saida:
            saida.write(linha)
    except Exception:  # noqa: BLE001 - log nunca derruba o Vértice
        logger.debug("nao consegui gravar o palmas.log", exc_info=True)


TAXA = 16_000  # Hz, PCM16 mono (o mesmo formato do assistente de voz)
QUADRO = 160  # amostras por quadro: 10 ms
SENSIBILIDADES: tuple[str, ...] = ("baixa", "media", "alta")
SENSIBILIDADE_PADRAO = "media"

# (pico minimo absoluto, quantas vezes acima do chao de ruido) por sensibilidade.
# Pico de PCM16 vai ate 32767; uma palma em quarto comum passa de 8000 com folga,
# uma tecla fica bem abaixo de 4000.
_LIMIARES: dict[str, tuple[float, float]] = {
    "baixa": (11_000.0, 16.0),
    "media": (7_000.0, 11.0),
    "alta": (4_500.0, 7.0),
}
_CREST_MIN = 2.0  # pico / RMS do quadro: palma "estala", som sustentado nao
_AGUDO_MIN = 0.5  # fracao de energia aguda (diferenca entre amostras vizinhas)
_INTERVALO_MIN_S = 0.15  # entre as duas palmas
_INTERVALO_MAX_S = 1.0
_DECAIMENTO_MAX_S = 0.25  # a palma tem que calar dentro disso, senao nao era palma
_ESPERA_S = 1.5  # depois de acordar, ignora palmas por um tempo (eco, comemoracao)


def sensibilidade_valida(valor: object) -> bool:
    """True se ``valor`` e uma das sensibilidades aceitas."""
    return isinstance(valor, str) and valor in SENSIBILIDADES


class DetectorPalmas:
    """Reconhece duas palmas em audio PCM16 mono de 16 kHz, quadro a quadro.

    Nao guarda audio: cada quadro vira tres numeros (RMS, pico, energia aguda) e o
    som e esquecido. O relogio e a contagem de amostras, entao funciona igual com
    audio ao vivo ou sintetico (testes).
    """

    def __init__(self, sensibilidade: str = SENSIBILIDADE_PADRAO) -> None:
        self._pico_min, self._fator = _LIMIARES.get(sensibilidade, _LIMIARES[SENSIBILIDADE_PADRAO])
        self._resto = b""
        self._amostras = 0  # relogio: total de amostras ja vistas
        self._chao = 80.0  # RMS tipico do silencio do quarto (adaptativo)
        self._primeira_em: float | None = None  # instante da primeira palma
        self._primeira_pico = 0.0
        self._aguardando_silencio_ate: float | None = None  # prazo para a palma calar
        self._silencio_desde: float | None = None
        self._calou_entre = False  # houve silencio de verdade depois da primeira
        self._segunda_em: float | None = None  # segunda palma esperando confirmar o silencio
        self._ignorar_ate = 0.0

    def reiniciar(self) -> None:
        """Esquece qualquer palma pela metade (ex.: ao comecar a escutar de novo)."""
        self._primeira_em = None
        self._primeira_pico = 0.0
        self._aguardando_silencio_ate = None
        self._silencio_desde = None
        self._calou_entre = False
        self._segunda_em = None
        self._resto = b""

    def alimentar(self, dados: bytes) -> bool:
        """Analisa um pedaco de PCM16; True so no instante das duas palmas confirmadas."""
        bruto = self._resto + dados
        util = len(bruto) - (len(bruto) % (2 * QUADRO))
        self._resto = bruto[util:]
        amostras = array.array("h")
        amostras.frombytes(bruto[:util])
        if sys.byteorder == "big":  # pragma: no cover - so em maquinas big-endian
            amostras.byteswap()
        acordou = False
        for inicio in range(0, len(amostras), QUADRO):
            quadro = amostras[inicio : inicio + QUADRO]
            self._amostras += len(quadro)
            if self._quadro(quadro):
                acordou = True
        return acordou

    # ------------------------------------------------------------------ interno
    def _quadro(self, quadro: array.array) -> bool:
        agora = self._amostras / TAXA
        rms = math.sqrt(sum(s * s for s in quadro) / len(quadro))
        pico = max(max(quadro), -min(quadro))
        # Energia aguda: diferenca entre vizinhas realca frequencia alta (o estalo).
        dif = math.sqrt(
            sum((quadro[i] - quadro[i - 1]) ** 2 for i in range(1, len(quadro))) / (len(quadro) - 1)
        )
        agudo = dif / (rms * math.sqrt(2)) if rms > 0 else 0.0

        limiar_pico = max(self._pico_min, self._chao * self._fator)
        eh_estalo = (
            pico >= limiar_pico and rms > 0 and pico / rms >= _CREST_MIN and agudo >= _AGUDO_MIN
        )
        # "Silencio" relativo: bem abaixo de uma palma, perto do chao do quarto.
        # Depois da primeira palma, vale tambem cair para uma fracao do pico dela
        # (o eco do quarto demora um pouco para sumir de vez).
        teto_silencio = max(self._chao * 3.0, 350.0)
        if self._primeira_em is not None:
            teto_silencio = max(teto_silencio, self._primeira_pico * 0.035)
        silencio = rms <= teto_silencio
        if silencio and self._primeira_em is not None and self._segunda_em is None:
            self._calou_entre = True
        if silencio:
            # Chao adaptativo: aprende o ruido do quarto devagar, so no silencio.
            self._chao = min(2_000.0, max(30.0, 0.98 * self._chao + 0.02 * rms))
            if self._silencio_desde is None:
                self._silencio_desde = agora
        else:
            self._silencio_desde = None

        if agora < self._ignorar_ate:
            return False

        # Segunda palma ja ouvida: so confirma se o som calar rapido (era palma mesmo,
        # nao o comeco de uma fala/grito). Se continuar barulhento, cancela tudo.
        if self._segunda_em is not None:
            if silencio:
                self.reiniciar()
                self._ignorar_ate = agora + _ESPERA_S
                logger.info("duas palmas detectadas: acordando")
                registrar_log("duas palmas detectadas: acordando")
                return True
            if agora - self._segunda_em > _DECAIMENTO_MAX_S:
                self.reiniciar()
            return False

        # Primeira palma ouvida, esperando ela calar e a segunda chegar a tempo.
        if self._primeira_em is not None:
            intervalo = agora - self._primeira_em
            if intervalo > _INTERVALO_MAX_S:
                self.reiniciar()  # demorou demais: recomeca do zero (abaixo pode ser a 1a)
            elif eh_estalo and intervalo >= _INTERVALO_MIN_S and self._calou_entre:
                self._segunda_em = agora
                return False
            elif (
                self._aguardando_silencio_ate is not None
                and not self._calou_entre
                and agora > self._aguardando_silencio_ate
            ):
                self.reiniciar()  # nao calou: era fala, musica, porta...
                return False
            else:
                return False

        if eh_estalo:
            self._primeira_em = agora
            self._primeira_pico = float(pico)
            self._calou_entre = False
            self._aguardando_silencio_ate = agora + _DECAIMENTO_MAX_S
        return False


def _pyaudio_padrao() -> Any:
    import pyaudio

    return pyaudio


class EscutaPalmas:
    """Ouve o microfone numa thread e chama ``ao_acordar`` ao detectar duas palmas.

    O audio nunca sai daqui: cada bloco vai direto para o ``DetectorPalmas`` e e
    descartado. Se o microfone falhar, a escuta para e registra no log (a janela
    continua na bandeja; abrir pelo icone sempre funciona).
    """

    BLOCO = 1024  # amostras por leitura (~64 ms): leve para a CPU

    def __init__(
        self,
        ao_acordar: Callable[[], None],
        sensibilidade: str = SENSIBILIDADE_PADRAO,
        modulo_pyaudio: Callable[[], Any] | None = None,
    ) -> None:
        self._ao_acordar = ao_acordar
        self._sensibilidade = sensibilidade
        self._modulo = modulo_pyaudio or _pyaudio_padrao
        self._trava = threading.Lock()
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def ativo(self) -> bool:
        thread = self._thread
        return thread is not None and thread.is_alive()

    TENTATIVAS = 6  # a sessao de voz pode levar um instante para soltar o microfone
    ESPERA_TENTATIVA_S = 0.6

    def iniciar(self) -> bool:
        """Comeca a escutar. True se esta escutando (ja estava ou comecou agora)."""
        with self._trava:
            if self.ativo:
                return True
            pa = stream = None
            ultimo_erro: Exception | None = None
            for tentativa in range(self.TENTATIVAS):
                try:
                    pyaudio = self._modulo()
                    pa = pyaudio.PyAudio()
                    stream = pa.open(
                        format=pyaudio.paInt16,
                        channels=1,
                        rate=TAXA,
                        input=True,
                        frames_per_buffer=self.BLOCO,
                    )
                    break
                except Exception as erro:  # noqa: BLE001 - tenta de novo ja ja
                    ultimo_erro = erro
                    if pa is not None:
                        try:
                            pa.terminate()
                        except Exception:  # noqa: BLE001
                            pass
                        pa = stream = None
                    if tentativa + 1 < self.TENTATIVAS:
                        time.sleep(self.ESPERA_TENTATIVA_S)
            if stream is None:
                logger.warning(
                    "nao consegui abrir o microfone para ouvir palmas", exc_info=ultimo_erro
                )
                registrar_log(f"escuta NAO comecou: microfone indisponivel ({ultimo_erro})")
                return False
            self._parar = threading.Event()
            self._thread = threading.Thread(
                target=self._escutar,
                args=(pa, stream, self._parar),
                name="jarvis-palmas",
                daemon=True,
            )
            self._thread.start()
            logger.info("ouvindo duas palmas (sensibilidade %s)", self._sensibilidade)
            registrar_log(f"escuta iniciada (sensibilidade {self._sensibilidade})")
            return True

    def parar(self, espera_s: float = 1.0) -> bool:
        """Para de escutar e fecha o microfone. Sempre True."""
        with self._trava:
            self._parar.set()
            thread, self._thread = self._thread, None
        if thread is not None and thread is not threading.current_thread():
            thread.join(espera_s)
        return True

    def _escutar(self, pa: Any, stream: Any, parar: threading.Event) -> None:
        detector = DetectorPalmas(self._sensibilidade)
        try:
            while not parar.is_set():
                try:
                    dados = stream.read(self.BLOCO, exception_on_overflow=False)
                except Exception:  # noqa: BLE001 - microfone desconectado no meio
                    logger.warning("o microfone parou de responder (palmas)", exc_info=True)
                    break
                if detector.alimentar(dados):
                    try:
                        self._ao_acordar()
                    except Exception:  # noqa: BLE001 - acordar nunca derruba a escuta
                        logger.warning("falha ao acordar com as palmas", exc_info=True)
                    # Quem acordou (prontidao) para esta escuta; se nao parar, o
                    # detector ja tem o tempo de espera pos-acordar.
        finally:
            for acao in (
                (lambda: stream.stop_stream()),
                (lambda: stream.close()),
                pa.terminate,
            ):
                try:
                    acao()
                except Exception:  # noqa: BLE001
                    logger.debug("falha ao fechar o microfone das palmas", exc_info=True)
            logger.info("escuta de palmas encerrada")
            registrar_log("escuta encerrada")
