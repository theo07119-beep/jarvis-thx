"""Testes do controle do PC (0.19.0): digitar, abrir e digitar, atalhos e mouse.

Tudo com entrada/clipboard falsos: nenhum teste mexe no teclado ou mouse de verdade.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.config import Settings
from jarvis.os_integration import entrada as entrada_windows
from jarvis.tools import ToolRegistry, permissoes
from jarvis.tools.controle_tools import (
    ATALHOS,
    PROGRAMAS,
    ControleTools,
    normalizar_atalho,
)

DESLIGADO = {
    "arquivos": "nenhum",
    "apps": False,
    "internet": False,
    "email": False,
    "outros_drives": False,
}
CTRL = 0x11


class EntradaFalsa:
    """Registra tudo que o Jarvis "apertaria/clicaria" sem tocar no PC."""

    def __init__(self, janela_aparece: bool = True) -> None:
        self.teclas: list[tuple[int, ...]] = []
        self.digitado: list[str] = []
        self.movimentos: list[tuple[int, int]] = []
        self.cliques: list[tuple[str, bool]] = []
        self.rolagens: list[int] = []
        self.focos: list[tuple[tuple[str, ...], bool]] = []
        self.janela_aparece = janela_aparece
        self.falhar_teclas = False

    def pressionar_teclas(self, vks) -> bool:  # noqa: ANN001 - fake de teste
        self.teclas.append(tuple(vks))
        return not self.falhar_teclas

    def digitar_unicode(self, texto: str) -> bool:
        self.digitado.append(texto)
        return True

    def tamanho_tela(self) -> tuple[int, int]:
        return (1920, 1080)

    def mover_mouse(self, x: int, y: int) -> bool:
        self.movimentos.append((x, y))
        return True

    def clicar(self, botao: str = "esquerdo", duplo: bool = False) -> bool:
        self.cliques.append((botao, duplo))
        return True

    def rolar(self, delta: int) -> bool:
        self.rolagens.append(delta)
        return True

    def focar_janela(self, processos, clicar_centro: bool = False) -> bool:  # noqa: ANN001
        self.focos.append((tuple(processos), clicar_centro))
        return self.janela_aparece


class ClipboardFalso:
    def __init__(self, inicial: str = "texto antigo", funciona: bool = True) -> None:
        self.atual = inicial
        self.funciona = funciona
        self.copias: list[str] = []

    def copiar(self, texto: str) -> bool:
        if not self.funciona:
            return False
        self.atual = texto
        self.copias.append(texto)
        return True

    def ler(self) -> str:
        return self.atual


def _ferramentas(
    entrada: EntradaFalsa | None = None,
    clipboard: ClipboardFalso | None = None,
    abertos: list | None = None,
) -> ControleTools:
    return ControleTools(
        entrada=entrada if entrada is not None else EntradaFalsa(),
        clipboard=clipboard if clipboard is not None else ClipboardFalso(),
        abrir=(abertos.append if abertos is not None else lambda comando: None),
        dormir=lambda _s: None,
        eh_windows=True,
    )


# ------------------------------------------------------------------ digitar
def test_digitar_usa_colagem_e_restaura_clipboard() -> None:
    entrada, clip = EntradaFalsa(), ClipboardFalso("minha cópia")
    f = _ferramentas(entrada, clip)
    assert "digitei" in f.digitar_texto("Olá, senhor! Acentuação ✓")
    assert entrada.teclas == [(CTRL, ord("V"))]  # Ctrl+V
    assert entrada.digitado == []  # nao precisou tecla a tecla
    assert clip.copias == ["Olá, senhor! Acentuação ✓", "minha cópia"]  # restaurou
    assert clip.atual == "minha cópia"


def test_digitar_cai_para_tecla_a_tecla_sem_clipboard() -> None:
    entrada = EntradaFalsa()
    f = _ferramentas(entrada, ClipboardFalso(funciona=False))
    assert "digitei" in f.digitar_texto("texto com çãõ")
    assert entrada.digitado == ["texto com çãõ"]


@pytest.mark.parametrize("texto", ["", "   ", "x" * 5001])
def test_digitar_recusa_vazio_ou_gigante(texto: str) -> None:
    entrada = EntradaFalsa()
    f = _ferramentas(entrada)
    assert "me diga o texto" in f.digitar_texto(texto)
    assert entrada.teclas == [] and entrada.digitado == []


def test_fora_do_windows_responde_amigavel() -> None:
    f = ControleTools(
        entrada=EntradaFalsa(),
        clipboard=ClipboardFalso(),
        abrir=lambda c: None,
        dormir=lambda s: None,
        eh_windows=False,
        eh_linux=False,
    )
    for resposta in (
        f.digitar_texto("oi"),
        f.abrir_e_digitar("bloco de notas", "oi"),
        f.pressionar_teclas("enter"),
        f.clicar_mouse(),
        f.mover_mouse("centro"),
        f.rolar_pagina(),
    ):
        assert "xdotool" in resposta


# ----------------------------------------------------------- abrir e digitar
def test_abrir_bloco_de_notas_e_digitar_caso_do_theo() -> None:
    entrada, clip, abertos = EntradaFalsa(), ClipboardFalso(), []
    f = _ferramentas(entrada, clip, abertos)
    resposta = f.abrir_e_digitar("bloco de notas", "minha lista de compras")
    assert "abri o bloco de notas e digitei" in resposta
    assert abertos == ["notepad.exe"]
    assert entrada.focos[0] == (("notepad.exe",), True)  # foca e clica no centro
    assert entrada.teclas == [(CTRL, ord("V"))]


def test_abrir_navegador_digita_na_barra_de_endereco() -> None:
    entrada, abertos = EntradaFalsa(), []
    f = _ferramentas(entrada, ClipboardFalso(), abertos)
    assert "digitei" in f.abrir_e_digitar("navegador", "youtube.com")
    assert abertos == [None]  # navegador padrao
    assert entrada.teclas[0] == (CTRL, ord("L"))  # barra de endereco antes
    assert entrada.teclas[1] == (CTRL, ord("V"))


def test_abrir_e_digitar_espera_a_janela() -> None:
    entrada = EntradaFalsa(janela_aparece=False)
    f = _ferramentas(entrada)
    resposta = f.abrir_e_digitar("bloco de notas", "oi")
    assert "janela nao apareceu" in resposta
    assert len(entrada.focos) > 5  # tentou varias vezes antes de desistir
    assert entrada.teclas == []  # nao digitou no vazio


@pytest.mark.parametrize(
    "programa", ["cmd", "powershell", "regedit", "terminal", "C:\\Windows\\notepad.exe"]
)
def test_abrir_e_digitar_so_programas_da_lista(programa: str) -> None:
    abertos: list = []
    f = _ferramentas(abertos=abertos)
    resposta = f.abrir_e_digitar(programa, "oi")
    assert "consigo abrir e digitar nestes" in resposta
    assert abertos == []


def test_paint_e_explorador_explicam_e_sugerem_bloco_de_notas() -> None:
    f = _ferramentas()
    assert "bloco de notas" in f.abrir_e_digitar("paint", "oi")
    assert "bloco de notas" in f.abrir_e_digitar("explorador de arquivos", "oi")


def test_programas_da_lista_sao_seguros() -> None:
    for comando, _processos, _centro, _ctrl_l in PROGRAMAS.values():
        assert comando is None or "\\" not in comando and "/" not in comando


# ------------------------------------------------------------------ atalhos
@pytest.mark.parametrize(
    ("pedido", "esperado"),
    [
        ("enter", "enter"),
        ("Control + S", "ctrl+s"),
        ("CTRL+C", "ctrl+c"),
        ("windows+d", "win+d"),
        ("escape", "esc"),
        ("alt+tab", "alt+tab"),
    ],
)
def test_normalizar_atalho(pedido: str, esperado: str) -> None:
    assert normalizar_atalho(pedido) == esperado


@pytest.mark.parametrize(
    "pedido",
    ["alt+f4", "win+l", "ctrl+alt+delete", "ctrl+shift+esc", "win+r", "a", "ctrl+q", ""],
)
def test_atalhos_perigosos_fora_da_lista(pedido: str) -> None:
    assert normalizar_atalho(pedido) is None
    entrada = EntradaFalsa()
    assert "nao aperto" in _ferramentas(entrada).pressionar_teclas(pedido)
    assert entrada.teclas == []


def test_pressionar_teclas_aperta_os_vks_certos() -> None:
    entrada = EntradaFalsa()
    assert "apertei ctrl+s" in _ferramentas(entrada).pressionar_teclas("ctrl+s")
    assert entrada.teclas == [(CTRL, ord("S"))]


def test_todos_os_atalhos_tem_vk() -> None:
    from jarvis.tools.controle_tools import _VK

    for atalho in ATALHOS:
        for parte in atalho.split("+"):
            assert parte in _VK, atalho


# -------------------------------------------------------------------- mouse
def test_mover_mouse_posicoes_e_porcentagem() -> None:
    entrada = EntradaFalsa()
    f = _ferramentas(entrada)
    f.mover_mouse("centro")
    f.mover_mouse("canto inferior direito")
    f.mover_mouse("25,75")
    assert entrada.movimentos == [(960, 540), (1881, 1058), (480, 810)]


@pytest.mark.parametrize("posicao", ["perto do relogio", "200,50", "-1,0", ""])
def test_mover_mouse_recusa_posicao_estranha(posicao: str) -> None:
    entrada = EntradaFalsa()
    assert "diga a posicao" in _ferramentas(entrada).mover_mouse(posicao)
    assert entrada.movimentos == []


def test_clicar_e_rolar() -> None:
    entrada = EntradaFalsa()
    f = _ferramentas(entrada)
    f.clicar_mouse()
    f.clicar_mouse("direito", duplo=True)
    assert entrada.cliques == [("esquerdo", False), ("direito", True)]
    assert "botao pode ser" in f.clicar_mouse("roxo")
    f.rolar_pagina("baixo", 3)
    f.rolar_pagina("cima", 100)  # limita a 20 cliques
    assert entrada.rolagens == [-360, 2400]
    assert "cima ou baixo" in f.rolar_pagina("lado")


# ------------------------------------------------- permissoes e registro
def test_controle_atras_da_permissao_apps(tmp_path: Path) -> None:
    settings = Settings(api_key="teste", project_root=tmp_path / "projeto")
    reg = ToolRegistry(settings, confirm=lambda t, m: False, permissoes_atuais=lambda: DESLIGADO)
    for nome in ControleTools.TOOL_NAMES:
        assert permissoes.EXIGENCIAS[nome] == ("apps", True), nome
        assert nome in permissoes.NOMES_AMIGAVEIS, nome
        func = reg.get(nome)
        assert func is not None
        args = {
            "digitar_texto": ("oi",),
            "abrir_e_digitar": ("bloco de notas", "oi"),
            "pressionar_teclas": ("enter",),
            "clicar_mouse": (),
            "mover_mouse": ("centro",),
            "rolar_pagina": (),
        }[nome]
        assert func(*args) == permissoes.mensagem_bloqueio(nome), nome


def test_camada_windows_degrada_fora_do_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(entrada_windows.windows, "IS_WINDOWS", False)
    assert entrada_windows.pressionar_teclas((0x0D,)) is False
    assert entrada_windows.digitar_unicode("oi") is False
    assert entrada_windows.tamanho_tela() is None
    assert entrada_windows.mover_mouse(0, 0) is False
    assert entrada_windows.clicar() is False
    assert entrada_windows.rolar(-120) is False
    assert entrada_windows.focar_janela(("notepad.exe",)) is False
