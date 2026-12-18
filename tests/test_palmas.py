"""Testes do acordar com duas palmas, bandeja, prontidao e iniciar com o Windows.

Tudo com audio sintetico e pecas falsas: sem microfone, sem Windows de verdade,
sem display e sem rede. O detector e puro; bandeja/autostart/prontidao recebem
fabrica/registro falsos.
"""

from __future__ import annotations

import array
import math
import random
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from jarvis import palmas
from jarvis.bandeja import Bandeja
from jarvis.config import Settings
from jarvis.os_integration import inicializacao
from jarvis.palmas import TAXA, DetectorPalmas, EscutaPalmas
from jarvis.prontidao import Prontidao
from jarvis.ui import preferencias
from jarvis.ui.api_config import ApiJs

# --------------------------------------------------------------- audio sintetico
_RNG = random.Random(7)


def _pcm(amostras: list[float]) -> bytes:
    return array.array("h", [max(-32767, min(32767, int(s))) for s in amostras]).tobytes()


def _silencio(segundos: float) -> list[float]:
    return [_RNG.gauss(0, 60) for _ in range(int(segundos * TAXA))]


def _palma(amp: float = 9000, dur: float = 0.09) -> list[float]:
    return [_RNG.gauss(0, 1) * amp * math.exp(-i / (TAXA * 0.018)) for i in range(int(dur * TAXA))]


def _fala(segundos: float = 2.0, amp: float = 9000) -> list[float]:
    saida = []
    for i in range(int(segundos * TAXA)):
        t = i / TAXA
        envelope = 0.6 + 0.4 * math.sin(2 * math.pi * 3 * t)
        saida.append(
            amp
            * envelope
            * (
                0.7 * math.sin(2 * math.pi * 160 * t)
                + 0.3 * math.sin(2 * math.pi * 320 * t)
                + 0.15 * math.sin(2 * math.pi * 480 * t)
            )
        )
    return saida


def _tecla() -> list[float]:
    return [
        _RNG.gauss(0, 1) * 1000 * math.exp(-i / (TAXA * 0.006)) for i in range(int(0.03 * TAXA))
    ]


def _porta() -> list[float]:
    return [
        24000 * math.exp(-i / (TAXA * 0.09)) * math.sin(2 * math.pi * 65 * i / TAXA)
        for i in range(int(0.4 * TAXA))
    ]


def _ruido(segundos: float, amp: float = 900) -> list[float]:
    return [_RNG.gauss(0, amp) for _ in range(int(segundos * TAXA))]


def _detecta(audio: list[float], sensibilidade: str = "media") -> bool:
    detector = DetectorPalmas(sensibilidade)
    dados = _pcm(audio)
    acordou = False
    for inicio in range(0, len(dados), 2048):  # blocos como os da escuta real
        acordou = detector.alimentar(dados[inicio : inicio + 2048]) or acordou
    return acordou


# --------------------------------------------------------------- detector
@pytest.mark.parametrize("intervalo", [0.11, 0.26, 0.51, 0.81])
def test_duas_palmas_acordam(intervalo: float) -> None:
    audio = _silencio(0.5) + _palma() + _silencio(intervalo) + _palma() + _silencio(0.6)
    assert _detecta(audio) is True


def test_uma_palma_so_nao_acorda() -> None:
    assert _detecta(_silencio(0.5) + _palma() + _silencio(1.2)) is False


def test_palmas_longe_demais_nao_acordam() -> None:
    audio = _silencio(0.5) + _palma() + _silencio(1.51) + _palma() + _silencio(0.6)
    assert _detecta(audio) is False


@pytest.mark.parametrize("amp", [9000, 16000])
def test_fala_nao_acorda(amp: float) -> None:
    assert _detecta(_silencio(0.3) + _fala(amp=amp) + _silencio(0.5)) is False
    assert _detecta(_silencio(0.3) + _fala(amp=amp) + _silencio(0.5), "alta") is False


def test_teclado_porta_e_ruido_nao_acordam() -> None:
    teclas = _silencio(0.3) + (_tecla() + _silencio(0.12)) * 8 + _silencio(0.5)
    portas = _silencio(0.3) + _porta() + _silencio(0.2) + _porta() + _silencio(0.6)
    for sensibilidade in palmas.SENSIBILIDADES:
        assert _detecta(teclas, sensibilidade) is False
        assert _detecta(portas, sensibilidade) is False
        assert _detecta(_ruido(3.0), sensibilidade) is False


def test_palmas_no_ruido_do_quarto_acordam() -> None:
    audio = _ruido(0.6, 700) + _palma() + _ruido(0.26, 700) + _palma() + _ruido(0.6, 700)
    assert _detecta(audio) is True


def test_sensibilidade_muda_o_limiar() -> None:
    fracas = _silencio(0.5) + _palma(2600) + _silencio(0.26) + _palma(2600) + _silencio(0.6)
    assert _detecta(fracas, "alta") is True
    assert _detecta(fracas, "baixa") is False


def test_sensibilidade_invalida_usa_media() -> None:
    audio = _silencio(0.5) + _palma() + _silencio(0.26) + _palma() + _silencio(0.6)
    assert _detecta(audio, "inventada") is True
    assert palmas.sensibilidade_valida("media") is True
    assert palmas.sensibilidade_valida("MEDIA") is False
    assert palmas.sensibilidade_valida(None) is False


# --------------------------------------------------------------- escuta (microfone falso)
class _StreamFalso:
    def __init__(self, blocos: list[bytes]) -> None:
        self._blocos = list(blocos)
        self.fechado = False

    def read(self, _n: int, exception_on_overflow: bool = True) -> bytes:
        if self._blocos:
            return self._blocos.pop(0)
        time.sleep(0.01)
        return _pcm(_silencio(1024 / TAXA))

    def stop_stream(self) -> None:
        pass

    def close(self) -> None:
        self.fechado = True


class _PyAudioFalso:
    paInt16 = 8

    def __init__(self, stream: _StreamFalso) -> None:
        self._stream = stream
        self.terminou = False

    def PyAudio(self) -> _PyAudioFalso:  # noqa: N802 - nome da API do PyAudio
        return self

    def open(self, **_kwargs: Any) -> _StreamFalso:
        return self._stream

    def terminate(self) -> None:
        self.terminou = True


def test_escuta_chama_ao_acordar_e_para() -> None:
    audio = _pcm(_silencio(0.4) + _palma() + _silencio(0.26) + _palma() + _silencio(0.6))
    blocos = [audio[i : i + 2048] for i in range(0, len(audio), 2048)]
    stream = _StreamFalso(blocos)
    acordou = threading.Event()
    escuta = EscutaPalmas(acordou.set, modulo_pyaudio=lambda: _PyAudioFalso(stream))
    assert escuta.iniciar() is True
    assert acordou.wait(5.0)
    assert escuta.parar() is True
    assert stream.fechado is True


def test_escuta_sem_microfone_nao_quebra() -> None:
    def sem_pyaudio() -> Any:
        raise ImportError("sem pyaudio")

    escuta = EscutaPalmas(lambda: None, modulo_pyaudio=sem_pyaudio)
    assert escuta.iniciar() is False
    assert escuta.ativo is False
    assert escuta.parar() is True


# --------------------------------------------------------------- iniciar com o Windows
class _RegistroFalso:
    def __init__(self) -> None:
        self.valores: dict[str, str] = {}

    def ler(self, nome: str) -> str | None:
        return self.valores.get(nome)

    def gravar(self, nome: str, valor: str) -> bool:
        self.valores[nome] = valor
        return True

    def apagar(self, nome: str) -> bool:
        self.valores.pop(nome, None)
        return True


def test_autostart_liga_e_desliga_no_registro() -> None:
    registro = _RegistroFalso()
    assert inicializacao.ligado(registro) is False
    assert inicializacao.definir(True, registro=registro) is True
    assert inicializacao.ligado(registro) is True
    assert registro.valores[inicializacao.NOME_VALOR].endswith("--bandeja")
    assert inicializacao.definir(False, registro=registro) is True
    assert inicializacao.ligado(registro) is False
    assert registro.valores == {}


def test_comando_inicializacao_congelado_e_codigo() -> None:
    congelado = inicializacao.comando_inicializacao(
        r"C:\Users\Theo\AppData\Local\Programs\Vertice\Vertice.exe", congelado=True
    )
    assert congelado == r'"C:\Users\Theo\AppData\Local\Programs\Vertice\Vertice.exe" --bandeja'
    codigo = inicializacao.comando_inicializacao(r"C:\Python312\python.exe", congelado=False)
    assert codigo == r'"C:\Python312\pythonw.exe" -m jarvis --bandeja'


# --------------------------------------------------------------- bandeja (pystray falso)
class _IconeFalso:
    def __init__(self) -> None:
        self.rodando = False
        self.titulo = ""
        self.atualizou = 0

    @property
    def title(self) -> str:
        return self.titulo

    @title.setter
    def title(self, valor: str) -> None:
        self.titulo = valor

    def run_detached(self) -> None:
        self.rodando = True

    def stop(self) -> None:
        self.rodando = False

    def update_menu(self) -> None:
        self.atualizou += 1


def test_bandeja_inicia_atualiza_e_para() -> None:
    icone = _IconeFalso()
    ligado = {"valor": True}
    bandeja = Bandeja(
        ao_abrir=lambda: None,
        ao_alternar_palmas=lambda _v: None,
        ao_sair=lambda: None,
        palmas_ligado=lambda: ligado["valor"],
        fabrica_icone=lambda _b: icone,
    )
    assert bandeja.iniciar() is True
    assert bandeja.ativa is True and icone.rodando is True
    bandeja.atualizar()
    assert "prontidão" in icone.titulo
    ligado["valor"] = False
    bandeja.atualizar()
    assert icone.titulo == "Jarvis"
    bandeja.parar()
    assert bandeja.ativa is False and icone.rodando is False


def test_bandeja_sem_pystray_devolve_false(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("jarvis.bandeja.sys.platform", "linux")
    bandeja = Bandeja(
        ao_abrir=lambda: None,
        ao_alternar_palmas=lambda _v: None,
        ao_sair=lambda: None,
        palmas_ligado=lambda: True,
    )
    assert bandeja.iniciar() is False
    assert bandeja.ativa is False


# --------------------------------------------------------------- prontidao
class _JanelaFalsa:
    def __init__(self) -> None:
        self.oculta = False
        self.fechou = False
        self.mostrou = 0

    def esconder(self) -> None:
        self.oculta = True

    def mostrar(self) -> None:
        self.oculta = False
        self.mostrou += 1

    def fechar(self) -> None:
        self.fechou = True


class _ControladorFalso:
    def __init__(self) -> None:
        self.iniciou = 0
        self.parou = 0

    def iniciar(self) -> bool:
        self.iniciou += 1
        return True

    def parar(self, espera_s: float = 5.0) -> bool:
        self.parou += 1
        return True


class _EscutaFalsa:
    def __init__(self, ao_acordar: Any, sensibilidade: str) -> None:
        self.ao_acordar = ao_acordar
        self.sensibilidade = sensibilidade
        self.ativo = False

    def iniciar(self) -> bool:
        self.ativo = True
        return True

    def parar(self) -> bool:
        self.ativo = False
        return True


class _BandejaFalsa:
    def __init__(self, **callbacks: Any) -> None:
        self.callbacks = callbacks
        self.ativa = False

    def iniciar(self) -> bool:
        self.ativa = True
        return True

    def parar(self) -> None:
        self.ativa = False

    def atualizar(self) -> None:
        pass


def _prontidao(palmas_ligado: bool) -> tuple[Prontidao, _JanelaFalsa, _ControladorFalso, dict]:
    janela = _JanelaFalsa()
    controlador = _ControladorFalso()
    estado: dict[str, Any] = {"palmas": palmas_ligado, "escuta": None, "bandeja": None}

    def fabrica_escuta(ao_acordar: Any, sensibilidade: str) -> _EscutaFalsa:
        estado["escuta"] = _EscutaFalsa(ao_acordar, sensibilidade)
        return estado["escuta"]

    def fabrica_bandeja(**callbacks: Any) -> _BandejaFalsa:
        estado["bandeja"] = _BandejaFalsa(**callbacks)
        return estado["bandeja"]

    prontidao = Prontidao(
        janela=janela,
        controlador=controlador,
        carregar_settings=lambda: Settings(api_key="x", palmas=estado["palmas"]),
        fabrica_escuta=fabrica_escuta,
        fabrica_bandeja=fabrica_bandeja,
        salvar_palmas=lambda ligado: estado.update(palmas=ligado) or True,
    )
    return prontidao, janela, controlador, estado


def test_x_com_palmas_esconde_e_duas_palmas_acordam() -> None:
    prontidao, janela, controlador, estado = _prontidao(True)
    prontidao.comecar(escondido=False)
    assert controlador.iniciou == 1
    assert prontidao.ao_fechar_janela() is False  # X nao fecha: esconde
    assert janela.oculta is True
    assert controlador.parou == 1  # assistente para escondido (privacidade)
    assert estado["escuta"].ativo is True
    estado["escuta"].ao_acordar()  # duas palmas!
    assert janela.oculta is False
    assert controlador.iniciou == 2  # voz ja comeca ouvindo
    assert estado["escuta"].ativo is False


def test_x_sem_palmas_fecha_como_sempre() -> None:
    prontidao, janela, controlador, estado = _prontidao(False)
    prontidao.comecar(escondido=False)
    assert estado["bandeja"] is None
    assert prontidao.ao_fechar_janela() is True
    assert janela.oculta is False


def test_comecar_escondido_fica_de_prontidao() -> None:
    prontidao, janela, controlador, estado = _prontidao(True)
    prontidao.comecar(escondido=True)
    assert janela.oculta is True
    assert controlador.iniciou == 0  # voz nao comeca escondido
    assert estado["escuta"].ativo is True
    prontidao.abrir()  # menu da bandeja
    assert janela.oculta is False and controlador.iniciou == 1


def test_alternar_palmas_pela_bandeja_e_sair() -> None:
    prontidao, janela, controlador, estado = _prontidao(True)
    prontidao.comecar(escondido=True)
    prontidao.alternar_palmas(False)
    assert estado["palmas"] is False
    assert janela.oculta is False  # sem palmas, volta para a tela
    assert estado["bandeja"].ativa is False
    prontidao.alternar_palmas(True)
    assert estado["palmas"] is True
    assert prontidao.ao_fechar_janela() is False
    prontidao.sair()
    assert janela.fechou is True
    assert prontidao.ao_fechar_janela() is True  # saindo: fecha de verdade


# --------------------------------------------------------------- preferencias e ponte
def test_preferencias_padrao_desligado() -> None:
    settings = Settings.from_env(exigir_chave=False)
    assert settings.palmas is False
    assert settings.palmas_sensibilidade == "media"
    assert settings.iniciar_com_windows is False


def test_salvar_preferencias_palmas_e_autostart() -> None:
    autostart: list[bool] = []
    avisos: list[str] = []
    api = ApiJs(
        carregar_settings=lambda: Settings.from_env(exigir_chave=False),
        definir_autostart_fn=lambda ligado: autostart.append(ligado) or True,
    )
    api._ligar(ao_mudar_prontidao=lambda: avisos.append("mudou"))
    resultado = api.salvar_preferencias(
        {"palmas": True, "palmas_sensibilidade": "alta", "iniciar_com_windows": True}
    )
    assert resultado["ok"] is True
    assert autostart == [True]
    assert avisos == ["mudou"]
    estado = api.estado_config()
    assert estado["palmas"] is True
    assert estado["palmas_sensibilidade"] == "alta"
    assert estado["iniciar_com_windows"] is True
    salvo = preferencias.carregar()
    assert salvo[preferencias.CHAVE_PALMAS] is True


@pytest.mark.parametrize(
    "dados",
    [
        {"palmas": "sim"},
        {"palmas_sensibilidade": "muita"},
        {"palmas_sensibilidade": None},
        {"iniciar_com_windows": 1},
    ],
)
def test_salvar_preferencias_recusa_palmas_invalidas(dados: dict[str, Any]) -> None:
    api = ApiJs(
        carregar_settings=lambda: Settings(api_key=""),
        definir_autostart_fn=lambda _ligado: True,
    )
    assert api.salvar_preferencias(dados)["ok"] is False


def test_autostart_recusado_nao_salva_nada() -> None:
    api = ApiJs(
        carregar_settings=lambda: Settings.from_env(exigir_chave=False),
        definir_autostart_fn=lambda _ligado: False,
    )
    resultado = api.salvar_preferencias({"iniciar_com_windows": True, "palmas": True})
    assert resultado["ok"] is False
    assert preferencias.carregar().get(preferencias.CHAVE_PALMAS) is None


def test_orb_tem_os_interruptores_das_palmas() -> None:
    html = (Path(__file__).parents[1] / "src/jarvis/ui/orb.html").read_text(encoding="utf-8")
    for trecho in (
        'id="cfg-palmas"',
        'id="cfg-palmas-sensibilidade"',
        'id="cfg-iniciar-com-windows"',
        "Acordar com duas palmas",
        "Iniciar com o sistema",
        "Nada é gravado, salvo ou enviado",
    ):
        assert trecho in html


# --------------------------------------------------------------- regressao 0.13.3
def test_bandeja_que_nao_aparece_devolve_false_com_motivo() -> None:
    class _IconeInvisivel(_IconeFalso):
        visible = False

    bandeja = Bandeja(
        ao_abrir=lambda: None,
        ao_alternar_palmas=lambda _v: None,
        ao_sair=lambda: None,
        palmas_ligado=lambda: True,
        fabrica_icone=lambda _b: _IconeInvisivel(),
    )
    assert bandeja.iniciar() is False
    assert bandeja.ativa is False
    assert "nao apareceu" in bandeja.motivo_falha


def test_bandeja_run_detached_quebrando_devolve_false_com_motivo() -> None:
    class _IconeQuebrado(_IconeFalso):
        def run_detached(self) -> None:
            raise RuntimeError("sem bandeja neste PC")

    bandeja = Bandeja(
        ao_abrir=lambda: None,
        ao_alternar_palmas=lambda _v: None,
        ao_sair=lambda: None,
        palmas_ligado=lambda: True,
        fabrica_icone=lambda _b: _IconeQuebrado(),
    )
    assert bandeja.iniciar() is False
    assert "sem bandeja neste PC" in bandeja.motivo_falha


def test_ligar_interruptor_sobe_bandeja_na_hora_sem_reiniciar() -> None:
    prontidao, janela, controlador, estado = _prontidao(False)
    prontidao.comecar(escondido=False)
    assert estado["bandeja"] is None
    estado["palmas"] = True  # engrenagem salvou o interruptor ligado
    resultado = prontidao.config_mudou()
    assert resultado["palmas"] is True
    assert resultado["bandeja"] is True
    assert estado["bandeja"].ativa is True
    assert prontidao.ao_fechar_janela() is False  # X esconde, nao encerra


def test_salvar_palmas_confirma_pronto_na_resposta() -> None:
    api = ApiJs(carregar_settings=lambda: Settings.from_env(exigir_chave=False))
    api._ligar(
        ao_mudar_prontidao=lambda: {"palmas": True, "bandeja": True, "escuta": False, "motivo": ""}
    )
    resultado = api.salvar_preferencias({"palmas": True})
    assert resultado["ok"] is True
    assert resultado["palmas_pronto"] is True
    assert "Pronto!" in resultado["mensagem"]


def test_salvar_palmas_sem_bandeja_avisa_o_motivo() -> None:
    api = ApiJs(carregar_settings=lambda: Settings.from_env(exigir_chave=False))
    api._ligar(
        ao_mudar_prontidao=lambda: {
            "palmas": True,
            "bandeja": False,
            "escuta": False,
            "motivo": "RuntimeError: sem pystray",
        }
    )
    resultado = api.salvar_preferencias({"palmas": True})
    assert resultado["palmas_pronto"] is False
    assert "bandeja" in resultado["mensagem"]
    assert "palmas.log" in resultado["mensagem"]


def test_spec_inclui_backend_da_bandeja() -> None:
    spec = (Path(__file__).parents[1] / "packaging/jarvis.spec").read_text(encoding="utf-8")
    for trecho in ('"pystray._win32"', '"pystray._util.win32"', '"six"', '"PIL.IcoImagePlugin"'):
        assert trecho in spec


def test_orb_salva_palmas_na_hora_sem_botao_salvar() -> None:
    html = (Path(__file__).parents[1] / "src/jarvis/ui/orb.html").read_text(encoding="utf-8")
    assert "aplicarPalmasAgora" in html
    assert 'cx.palmas.addEventListener("change", aplicarPalmasAgora)' in html


def test_registrar_log_das_palmas(tmp_path: Path) -> None:
    from jarvis.palmas import registrar_log

    arquivo = tmp_path / "logs" / "palmas.log"
    registrar_log("bandeja criada e visivel", arquivo)
    registrar_log("duas palmas detectadas: acordando", arquivo)
    texto = arquivo.read_text(encoding="utf-8")
    assert "bandeja criada e visivel" in texto
    assert "duas palmas detectadas" in texto
