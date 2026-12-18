"""Entrada e saida de audio (microfone e alto-falante) via PyAudio.

O ``pyaudio`` so e importado quando ``AudioIO`` e criado, para que o resto do pacote
(modo texto, testes) funcione mesmo sem ele instalado.
"""

from __future__ import annotations

import logging
import math
import sys
import threading
from array import array
from typing import Any

from jarvis.errors import ConfigError

logger = logging.getLogger(__name__)

CHANNELS = 1
CHUNK = 512  # chunk menor = menos atraso
MIC_RATE = 16_000
SPEAKER_RATE = 24_000
MIC_MIME_TYPE = f"audio/pcm;rate={MIC_RATE}"
# Fechar espera a leitura/escrita em andamento no maximo isso. Um driver travado (microfone
# arrancado no meio da leitura) nao pode congelar o laco do assistente nem o "parar".
CLOSE_WAIT_S = 1.0

# ---------------------------------------------------------- ganho automatico (AGC)
# Voz baixa ou fone longe chegava fraca ao Gemini e ele "nao ouvia". O AGC mira um
# RMS de fala confortavel: sobe o ganho (no maximo ~4x) para voz baixa, abaixa para
# voz alta e nao amplifica o silencio/ruido de fundo sem parar (noise gate leve).
AGC_ALVO_RMS = 6_500.0  # RMS alvo da fala (PCM16, fundo de escala 32767)
AGC_GANHO_MAX = 14.0  # mic ruim/longe: levanta MUITO (soft-limit protege)
AGC_GANHO_MIN = 0.35  # voz muito alta e atenuada, em vez de estourar
AGC_GATE_RMS = 45.0  # gate bem sensivel: voz baixinha ja conta como fala
# Suavizacao por bloco (CHUNK a 16 kHz = 32 ms). Subir o ganho e gradual para nao
# "puxar" o ruido entre palavras; baixar (voz alta chegando) e mais rapido para
# nao estourar; no silencio o ganho volta ao neutro bem devagar (pausa curta entre
# palavras nao faz o volume bombear), enquanto o gate segura o ruido.
AGC_ATAQUE = 0.4  # sobe rapido: primeira palavra ja entra forte  # fracao do caminho ate o ganho desejado ao AMPLIFICAR mais
AGC_RELEASE = 0.5  # idem ao ATENUAR (voz alta)
AGC_RETORNO_SILENCIO = 0.18  # ganho cai rapido no silencio  # idem ao voltar ao ganho neutro no silencio
AGC_GATE_ABRE = 0.4  # gate abrindo (fala comecando): rapido, nao corta o inicio
AGC_GATE_FECHA = 0.45  # gate fechando (fala acabando): mais lento, nao corta a cauda
# Soft-limiting: acima deste joelho a amostra e comprimida com tanh e nunca passa
# do fundo de escala (sem o estalo do corte seco em 32767).
AGC_JOELHO = 24_000.0
_PCM_MAX = 32_700.0  # teto do soft-limiting: nem encosta no fundo de escala (32767)


def _amostras(dados: bytes) -> array:
    """PCM16 little-endian -> array de amostras (byte impar sobrando e ignorado)."""
    amostras = array("h")
    amostras.frombytes(dados[: len(dados) - (len(dados) % 2)])
    if sys.byteorder == "big":  # pragma: no cover - PC comum e little-endian
        amostras.byteswap()
    return amostras


def rms_pcm(dados: bytes) -> float:
    """RMS (volume medio) de um bloco PCM16 mono; bloco vazio = 0."""
    amostras = _amostras(dados)
    if not amostras:
        return 0.0
    return math.sqrt(sum(amostra * amostra for amostra in amostras) / len(amostras))


def _soft_limit(valor: float) -> int:
    """Comprime ``valor`` acima do joelho; o resultado nunca estoura o PCM16."""
    magnitude = abs(valor)
    if magnitude <= AGC_JOELHO:
        return round(valor)
    folga = _PCM_MAX - AGC_JOELHO
    comprimido = AGC_JOELHO + folga * math.tanh((magnitude - AGC_JOELHO) / folga)
    return round(math.copysign(min(comprimido, _PCM_MAX), valor))


def amplificar_pcm(dados: bytes, ganho: float) -> bytes:
    """Aplica ``ganho`` a um bloco PCM16 com soft-limiting (funcao pura).

    O tamanho e preservado (um eventual byte impar no fim vai como veio) e
    nenhuma amostra passa do fundo de escala, mesmo com ganho alto.
    """
    if ganho == 1.0 or len(dados) < 2:
        return dados
    amostras = _amostras(dados)
    saida = array("h", (_soft_limit(amostra * ganho) for amostra in amostras))
    if sys.byteorder == "big":  # pragma: no cover - PC comum e little-endian
        saida.byteswap()
    resultado = saida.tobytes()
    return resultado + dados[len(resultado) :]


class GanhoAutomatico:
    """AGC adaptativo bloco a bloco (estado: ganho atual, gate e piso de ruido).

    Cada bloco de ~32 ms: mede o RMS, estima o piso de ruido do ambiente nos
    trechos quietos e move o ganho suavemente em direcao ao alvo. Abaixo do
    gate (silencio/ruido) o ganho NAO sobe: ele retorna devagar ao neutro e o
    gate atenua o fundo, para o ventilador nao virar "fala alta" entre frases.
    """

    def __init__(self) -> None:
        self.reiniciar()

    def reiniciar(self) -> None:
        """Volta ao estado inicial (microfone reaberto pode ser outro aparelho)."""
        self._ganho = 1.0
        self._gate = 1.0  # comeca aberto: a primeira fala nao e atenuada
        self._piso_ruido = 35.0

    @property
    def ganho(self) -> float:
        """Ganho atual (antes do gate); util para testes e log."""
        return self._ganho

    def processar(self, dados: bytes) -> bytes:
        """Devolve o bloco com o ganho ajustado (mesmo tamanho, PCM16)."""
        if len(dados) < 2:
            return dados
        rms = rms_pcm(dados)
        self._atualizar_piso_ruido(rms)
        gate = max(AGC_GATE_RMS, 2.0 * self._piso_ruido)
        if rms >= gate:
            desejado = min(AGC_GANHO_MAX, max(AGC_GANHO_MIN, AGC_ALVO_RMS / rms))
            passo = AGC_ATAQUE if desejado > self._ganho else AGC_RELEASE
            gate_alvo = 1.0
        else:
            # Silencio/ruido: nada de amplificar. O ganho volta ao neutro
            # devagar e o gate atenua o fundo (sem mutar de vez: cauda de
            # palavra e fala bem baixinha ainda passam, so mais discretas).
            desejado = 1.0
            passo = AGC_RETORNO_SILENCIO
            gate_alvo = 0.3 + 0.7 * (rms / gate) ** 2
        self._ganho += passo * (desejado - self._ganho)
        passo_gate = AGC_GATE_ABRE if gate_alvo > self._gate else AGC_GATE_FECHA
        self._gate += passo_gate * (gate_alvo - self._gate)
        return amplificar_pcm(dados, self._ganho * self._gate)

    def _atualizar_piso_ruido(self, rms: float) -> None:
        """Acompanha o ruido de fundo so nos trechos quietos (nunca persegue a fala)."""
        if rms < self._piso_ruido:
            self._piso_ruido += 0.5 * (rms - self._piso_ruido)  # ambiente quietou: desce rapido
        elif rms <= 300.0:
            self._piso_ruido += 0.08 * (rms - self._piso_ruido)  # calibra o fundo (ventilador etc.)


class AudioIO:
    """Encapsula o PyAudio: microfone 16 kHz e saida 24 kHz, PCM 16 bits mono."""

    def __init__(self) -> None:
        try:
            import pyaudio
        except ImportError as error:  # pragma: no cover - depende do ambiente
            raise ConfigError(
                "O modo voz precisa do PyAudio. Instale com: python -m pip install pyaudio "
                "(ou use jarvis --modo texto)."
            ) from error
        self._pyaudio = pyaudio
        self._pa = pyaudio.PyAudio()
        self._mic: Any | None = None
        self._speaker: Any | None = None
        # Fechar um stream enquanto outra thread le/escreve nele pode derrubar o PortAudio.
        # Com as travas, fechar espera a leitura/escrita em andamento (no maximo ~40 ms).
        self._mic_lock = threading.Lock()
        self._speaker_lock = threading.Lock()
        self._agc = GanhoAutomatico()

    # ----------------------------------------------------------------- microfone
    def open_mic(self) -> None:
        """Abre o microfone (16 kHz, mono, PCM16); fecha antes um que tenha ficado aberto."""
        self.close_mic()
        stream = self._pa.open(
            format=self._pyaudio.paInt16,
            channels=CHANNELS,
            rate=MIC_RATE,
            input=True,
            frames_per_buffer=CHUNK,
        )
        with self._mic_lock:
            self._mic = stream
        self._agc.reiniciar()  # microfone novo: o ganho do anterior nao vale

    def read_mic(self) -> bytes:
        """Le um bloco de CHUNK amostras do microfone (bloqueante), com AGC aplicado.

        O ganho automatico levanta voz baixa/fone longe antes de o audio ir
        para o Gemini (e para o medidor da janela: o que ele mostra e o que o
        Vértice ouve de verdade).
        """
        with self._mic_lock:
            if self._mic is None:
                raise RuntimeError("microfone nao foi aberto")
            dados = self._mic.read(CHUNK, exception_on_overflow=False)
        return self._agc.processar(dados)

    def close_mic(self) -> None:
        """Fecha o microfone, se aberto (espera a leitura atual no maximo ``CLOSE_WAIT_S``)."""
        if not self._mic_lock.acquire(timeout=CLOSE_WAIT_S):
            logger.warning("microfone preso numa leitura: deixei de fechar para nao travar")
            return
        try:
            if self._mic is not None:
                self._close_stream(self._mic)
                self._mic = None
        finally:
            self._mic_lock.release()

    # -------------------------------------------------------------- alto-falante
    def open_speaker(self) -> None:
        """Abre a saida de audio (24 kHz, mono, PCM16); fecha antes uma que tenha ficado aberta."""
        self.close_speaker()
        stream = self._pa.open(
            format=self._pyaudio.paInt16,
            channels=CHANNELS,
            rate=SPEAKER_RATE,
            output=True,
        )
        with self._speaker_lock:
            self._speaker = stream

    def write_speaker(self, data: bytes) -> None:
        """Toca um bloco de audio PCM16 (bloqueante)."""
        with self._speaker_lock:
            if self._speaker is None:
                raise RuntimeError("alto-falante nao foi aberto")
            self._speaker.write(data)

    def close_speaker(self) -> None:
        """Fecha a saida de audio, se aberta (espera a escrita atual no maximo ``CLOSE_WAIT_S``)."""
        if not self._speaker_lock.acquire(timeout=CLOSE_WAIT_S):
            logger.warning("alto-falante preso numa escrita: deixei de fechar para nao travar")
            return
        try:
            if self._speaker is not None:
                self._close_stream(self._speaker)
                self._speaker = None
        finally:
            self._speaker_lock.release()

    # --------------------------------------------------------------------- geral
    def close(self) -> None:
        """Fecha tudo e libera o PyAudio."""
        self.close_mic()
        self.close_speaker()
        try:
            self._pa.terminate()
        except Exception:  # noqa: BLE001 - fechar nunca deve quebrar o encerramento
            logger.exception("falha ao encerrar o PyAudio")

    @staticmethod
    def _close_stream(stream: Any) -> None:
        try:
            stream.close()
        except Exception:  # noqa: BLE001
            logger.exception("falha ao fechar stream de audio")
