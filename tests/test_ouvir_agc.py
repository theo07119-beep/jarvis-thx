"""Ouvido do Jarvis: ganho automatico (AGC), VAD sensivel e silencio padrao.

Tudo com audio sintetico (senoide PCM16), sem microfone e sem internet: voz
baixa tem que subir, voz alta nao pode estourar e silencio/ruido de fundo nao
pode virar ruido alto entre as frases.
"""

from __future__ import annotations

import math
import struct
import sys
import types as tipos_python
import warnings
from pathlib import Path
from typing import Any

import pytest

from jarvis.assistants.audio import (
    AGC_ALVO_RMS,
    AGC_GANHO_MAX,
    GanhoAutomatico,
    amplificar_pcm,
    rms_pcm,
)
from jarvis.config import Settings


def _bloco(amplitude: int, amostras: int = 512, frequencia: int = 200) -> bytes:
    """Um bloco de "voz" senoidal PCM16 (512 amostras = 32 ms a 16 kHz)."""
    valores = [
        int(amplitude * math.sin(2 * math.pi * frequencia * i / 16_000)) for i in range(amostras)
    ]
    return struct.pack(f"<{amostras}h", *valores)


def _pico(dados: bytes) -> int:
    valores = struct.unpack(f"<{len(dados) // 2}h", dados)
    return max(abs(valor) for valor in valores) if valores else 0


def _processar(agc: GanhoAutomatico, bloco: bytes, vezes: int) -> list[bytes]:
    return [agc.processar(bloco) for _ in range(vezes)]


# ---------------------------------------------------------------- amplificar
def test_amplificar_dobra_voz_baixa() -> None:
    bloco = _bloco(1_000)
    assert rms_pcm(amplificar_pcm(bloco, 2.0)) == pytest.approx(2 * rms_pcm(bloco), rel=0.01)


def test_amplificar_nao_estoura_soft_limiting() -> None:
    bloco = _bloco(30_000)
    saida = amplificar_pcm(bloco, 4.0)  # sem soft-limiting iria a 120 mil (corte seco)
    assert _pico(saida) < 32_767  # nunca encosta no fundo de escala
    assert _pico(saida) > 24_000  # mas continua alto: comprime, nao abaixa tudo


def test_amplificar_preserva_tamanho_e_byte_impar() -> None:
    bloco = _bloco(500) + b"\x07"
    saida = amplificar_pcm(bloco, 3.0)
    assert len(saida) == len(bloco)
    assert saida[-1:] == b"\x07"
    assert amplificar_pcm(bloco, 1.0) == bloco
    assert amplificar_pcm(b"", 4.0) == b""


def test_rms_pcm() -> None:
    assert rms_pcm(b"") == 0.0
    assert rms_pcm(_bloco(0)) == 0.0
    assert rms_pcm(_bloco(1_414)) == pytest.approx(1_000, rel=0.02)


# ------------------------------------------------------------------------ AGC
def test_agc_voz_baixa_sobe_ate_o_teto() -> None:
    agc = GanhoAutomatico()
    bloco = _bloco(700)  # voz baixa/fone longe: RMS ~500
    saidas = _processar(agc, bloco, 60)  # ~2 s de fala
    assert rms_pcm(saidas[-1]) > 3 * rms_pcm(bloco)
    assert agc.ganho <= AGC_GANHO_MAX  # teto de ~4x respeitado
    assert agc.ganho > 10  # mic ruim: ganho bem alto


def test_agc_ataque_suave_sem_salto() -> None:
    agc = GanhoAutomatico()
    bloco = _bloco(700)
    saidas = _processar(agc, bloco, 10)
    volumes = [rms_pcm(saida) for saida in saidas]
    assert volumes[0] > rms_pcm(bloco)  # ja ajuda na primeira silaba
    assert volumes[0] < 8 * rms_pcm(bloco)  # sobe rapido, sem estourar
    assert volumes == sorted(volumes)  # sobe de forma continua, sem bombear


def test_agc_voz_media_fica_perto_do_alvo() -> None:
    agc = GanhoAutomatico()
    saidas = _processar(agc, _bloco(6_000), 60)
    assert rms_pcm(saidas[-1]) == pytest.approx(AGC_ALVO_RMS, rel=0.1)


def test_agc_voz_alta_atenuada_sem_estourar() -> None:
    agc = GanhoAutomatico()
    bloco = _bloco(30_000)  # gritando perto do microfone
    saidas = _processar(agc, bloco, 60)
    assert all(_pico(saida) < 32_767 for saida in saidas)
    assert rms_pcm(saidas[-1]) < rms_pcm(bloco) / 2
    assert agc.ganho < 1.0


def test_agc_silencio_continua_silencio() -> None:
    agc = GanhoAutomatico()
    saidas = _processar(agc, _bloco(0), 100)
    assert all(saida == _bloco(0) for saida in saidas)
    assert agc.ganho == pytest.approx(1.0)  # ganho nao sobe no silencio


def test_agc_ruido_de_fundo_nao_e_amplificado() -> None:
    agc = GanhoAutomatico()
    ruido = _bloco(140)  # ventilador ao fundo: RMS ~100, abaixo do gate
    saidas = _processar(agc, ruido, 100)  # ~3 s so de ruido
    assert rms_pcm(saidas[-1]) < rms_pcm(ruido)  # gate atenua, nao amplifica
    assert rms_pcm(saidas[-1]) < 2 * rms_pcm(ruido)  # calibrado: fundo nao vira fala


def test_agc_ruido_apos_fala_baixa_nao_fica_alto() -> None:
    agc = GanhoAutomatico()
    _processar(agc, _bloco(700), 60)  # ganho sobe ao teto com a voz baixa
    assert agc.ganho > 3.5
    ruido = _bloco(140)
    saidas = _processar(agc, ruido, 60)  # parou de falar: so o fundo
    # O gate segura o ruido e o ganho volta ao neutro: nada de fundo alto sem parar.
    assert rms_pcm(saidas[-1]) <= rms_pcm(ruido)
    assert agc.ganho < 1.6


def test_agc_reiniciar_volta_ao_neutro() -> None:
    agc = GanhoAutomatico()
    _processar(agc, _bloco(700), 60)
    agc.reiniciar()
    assert agc.ganho == 1.0


# ------------------------------------------------------------------ AudioIO
def test_read_mic_aplica_agc_e_reabrir_reinicia(monkeypatch: pytest.MonkeyPatch) -> None:
    bloco = _bloco(700)

    class Fluxo:
        def read(self, _frames: int, exception_on_overflow: bool = True) -> bytes:
            return bloco

        def close(self) -> None:
            pass

    class PA:
        def open(self, **_kwargs: Any) -> Fluxo:
            return Fluxo()

        def terminate(self) -> None:
            pass

    falso = tipos_python.ModuleType("pyaudio")
    falso.PyAudio = PA  # type: ignore[attr-defined]
    falso.paInt16 = 8  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "pyaudio", falso)

    from jarvis.assistants.audio import AudioIO

    audio = AudioIO()
    audio.open_mic()
    saidas = [audio.read_mic() for _ in range(60)]
    assert rms_pcm(saidas[-1]) > 3 * rms_pcm(bloco)  # o que vai ao Gemini ja vem alto
    audio.open_mic()  # microfone reaberto: ganho do anterior nao vaza
    primeira = audio.read_mic()
    assert rms_pcm(primeira) < 8 * rms_pcm(bloco)
    audio.close()


# ------------------------------------------------------------- config / VAD
def test_silencio_padrao_750(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JARVIS_SILENCIO_MS", raising=False)
    assert Settings(api_key="x").silence_ms == 750
    env = tmp_path / ".env"
    env.write_text("GEMINI_API_KEY=abc123\n", encoding="utf-8")
    assert Settings.from_env(env).silence_ms == 750


def test_silencio_env_mantem_faixa(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env = tmp_path / ".env"
    env.write_text("GEMINI_API_KEY=abc123\n", encoding="utf-8")
    monkeypatch.setenv("JARVIS_SILENCIO_MS", "900")
    assert Settings.from_env(env).silence_ms == 900
    monkeypatch.setenv("JARVIS_SILENCIO_MS", "99999")
    assert Settings.from_env(env).silence_ms == 2000  # teto da faixa
    monkeypatch.setenv("JARVIS_SILENCIO_MS", "50")
    assert Settings.from_env(env).silence_ms == 200  # piso da faixa
    monkeypatch.setenv("JARVIS_SILENCIO_MS", "abc")
    assert Settings.from_env(env).silence_ms == 750  # invalido: volta ao padrao


def test_vad_inicio_sensivel_com_prefixo(tmp_path: Path) -> None:
    pytest.importorskip("google.genai")
    from google.genai import types

    from jarvis.assistants import live_assistant
    from jarvis.assistants.live_assistant import LiveAssistant

    class RegistroFalso:
        app_names: list[str] = []
        functions: list[Any] = []

        class guard:  # noqa: N801 - imita o atributo do ToolRegistry
            @staticmethod
            def user_folders() -> dict[str, Path]:
                return {}

    settings = Settings(api_key="chave-de-teste", project_root=tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        assistente = LiveAssistant(settings, RegistroFalso())  # type: ignore[arg-type]
    deteccao = assistente.config.realtime_input_config.automatic_activity_detection
    assert deteccao.start_of_speech_sensitivity == types.StartSensitivity.START_SENSITIVITY_HIGH
    assert deteccao.end_of_speech_sensitivity == types.EndSensitivity.END_SENSITIVITY_LOW
    assert deteccao.prefix_padding_ms == 600  # primeira silaba nao se perde
    assert deteccao.silence_duration_ms == 750  # pausa no meio da frase nao corta
    assert live_assistant.MIC_LEVEL_FACTOR == 1.0  # orb mostra o volume real do mic
