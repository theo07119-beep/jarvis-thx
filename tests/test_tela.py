"""Testes da visao de tela leve (jarvis/tela.py + ver_tela + permissao "tela").

Nada aqui captura a tela de verdade: imagem sintetica do Pillow e capturas
falsas injetadas. O que se prova: reducao/compressao em memoria, estado
momentaneo ``vendo_tela`` com ouvintes e expiracao sem thread, permissao
desligada por padrao (com compatibilidade do modelo antigo), ferramenta
depositando o quadro e a sessao Live entregando o JPEG + aviso ANTES do
resultado da ferramenta voltar ao modelo.
"""

from __future__ import annotations

import asyncio
import io
import threading
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from jarvis import tela
from jarvis.config import Settings
from jarvis.tools import ToolRegistry, permissoes
from jarvis.tools.tela_tools import TelaTools
from jarvis.ui import preferencias

DESLIGADO = {
    "arquivos": "nenhum",
    "apps": False,
    "internet": False,
    "email": False,
    "outros_drives": False,
    "tela": False,
}
ANTIGO = {chave: valor for chave, valor in DESLIGADO.items() if chave != "tela"}


def _imagem(largura: int = 1920, altura: int = 1080, modo: str = "RGB") -> Image.Image:
    imagem = Image.new(modo, (largura, altura), (40, 90, 160) if modo == "RGB" else 128)
    for x in range(0, largura, 64):  # um pouco de detalhe, como texto numa janela
        for y in range(0, altura, 64):
            imagem.paste((230, 230, 230) if modo == "RGB" else 230, (x, y, x + 32, y + 16))
    return imagem


# ============================================================ reducao pura
def test_reduz_para_1024_e_comprime_em_memoria() -> None:
    jpeg = tela.reduzir_e_comprimir(_imagem())
    saida = Image.open(io.BytesIO(jpeg))
    assert saida.format == "JPEG"
    assert saida.size == (1024, 576)
    assert 0 < len(jpeg) < 200_000  # quadro de UI: dezenas de KB, nao MB


def test_nao_amplia_imagem_pequena_e_aceita_modos_sem_alfa() -> None:
    for modo in ("RGB", "RGBA", "L", "P"):
        jpeg = tela.reduzir_e_comprimir(_imagem(800, 600, modo))
        assert Image.open(io.BytesIO(jpeg)).size == (800, 600)


def test_parametros_estranhos_sao_limitados() -> None:
    jpeg = tela.reduzir_e_comprimir(_imagem(320, 240), largura_max=10, qualidade=999)
    assert Image.open(io.BytesIO(jpeg)).width == 64  # piso da largura


def test_capturar_tela_sem_tela_e_honesto(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tela, "_imagem_da_tela", lambda: None)
    jpeg, mensagem = tela.capturar_tela()
    assert jpeg is None
    assert "não consegui capturar" in mensagem or "não consegui" in mensagem


def test_capturar_tela_devolve_jpeg_reduzido(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tela, "_imagem_da_tela", lambda: _imagem())
    jpeg, mensagem = tela.capturar_tela()
    assert jpeg is not None and mensagem == tela.MSG_OK
    assert Image.open(io.BytesIO(jpeg)).width == 1024


# ===================================================== estado vendo_tela
class _Relogio:
    def __init__(self) -> None:
        self.agora = 100.0

    def __call__(self) -> float:
        return self.agora


def test_estado_parado_e_zero_e_sem_thread() -> None:
    visao = tela.VisaoTela(capturar=lambda: (b"jpeg", tela.MSG_OK))
    antes = threading.active_count()
    assert visao.vendo_tela is False
    assert visao.estado() == {
        "vendo_tela": False,
        "quadro_pendente": False,
        "bytes_pendentes": 0,
    }
    assert visao.pegar_quadro_pendente() is None
    assert threading.active_count() == antes  # nada residente foi criado


def test_captura_deposita_e_entrega_uma_vez_so() -> None:
    visao = tela.VisaoTela(capturar=lambda: (b"\xff\xd8quadro", tela.MSG_OK))
    transicoes: list[bool] = []
    visao.registrar_ouvinte(transicoes.append)
    ok, _ = visao.capturar_e_depositar()
    assert ok and visao.vendo_tela is True
    assert visao.estado()["bytes_pendentes"] == len(b"\xff\xd8quadro")
    assert visao.pegar_quadro_pendente() == b"\xff\xd8quadro"
    assert visao.pegar_quadro_pendente() is None  # um quadro so
    assert visao.vendo_tela is False
    assert transicoes == [True, False]


def test_falha_de_captura_nao_deixa_pendente_nem_vendo() -> None:
    visao = tela.VisaoTela(capturar=lambda: (None, tela.MSG_FALHOU))
    transicoes: list[bool] = []
    visao.registrar_ouvinte(transicoes.append)
    ok, mensagem = visao.capturar_e_depositar()
    assert not ok and mensagem == tela.MSG_FALHOU
    assert visao.estado()["quadro_pendente"] is False
    assert visao.vendo_tela is False
    assert transicoes == [True, False]


def test_quadro_expira_sem_entrega_e_avisa() -> None:
    relogio = _Relogio()
    visao = tela.VisaoTela(
        capturar=lambda: (b"jpeg", tela.MSG_OK), relogio=relogio, validade_s=30
    )
    transicoes: list[bool] = []
    visao.registrar_ouvinte(transicoes.append)
    visao.capturar_e_depositar()
    relogio.agora += 31
    assert visao.vendo_tela is False  # expiracao preguicosa, sem timer
    assert visao.pegar_quadro_pendente() is None  # tela velha nao e mostrada
    assert transicoes == [True, False]


def test_pedido_novo_substitui_quadro_antigo() -> None:
    quadros = iter([(b"velho", tela.MSG_OK), (b"novo", tela.MSG_OK)])
    visao = tela.VisaoTela(capturar=lambda: next(quadros))
    visao.capturar_e_depositar()
    visao.capturar_e_depositar()
    assert visao.pegar_quadro_pendente() == b"novo"


def test_ouvinte_que_levanta_e_cancelamento() -> None:
    visao = tela.VisaoTela(capturar=lambda: (b"jpeg", tela.MSG_OK))
    visao.registrar_ouvinte(lambda vendo: 1 / 0)  # nao pode derrubar nada
    vistos: list[bool] = []
    cancelar = visao.registrar_ouvinte(vistos.append)
    visao.capturar_e_depositar()
    cancelar()
    visao.pegar_quadro_pendente()
    assert vistos == [True]


# ============================================================ permissao
def test_tela_desligada_por_padrao() -> None:
    assert permissoes.PADRAO["tela"] is False
    assert permissoes.normalizar(None) == DESLIGADO
    assert permissoes.normalizar(ANTIGO) == DESLIGADO  # arquivo antigo
    assert permissoes.tela_ligada(None) is False
    assert permissoes.permitido("ver_tela", DESLIGADO) is False
    assert permissoes.permitido("ver_tela", {**DESLIGADO, "internet": True}) is False
    assert permissoes.permitido("ver_tela", {**DESLIGADO, "tela": True}) is True
    assert permissoes.permitido("ver_tela", {**DESLIGADO, "tela": "sim"}) is False


def test_validar_aceita_modelo_antigo_sem_tela() -> None:
    assert permissoes.validar(ANTIGO) == DESLIGADO
    assert permissoes.validar({**DESLIGADO, "tela": True}) == {**DESLIGADO, "tela": True}
    # qualquer outra falta ou sobra continua recusando tudo
    assert permissoes.validar({k: v for k, v in DESLIGADO.items() if k != "apps"}) is None
    assert permissoes.validar({**DESLIGADO, "extra": True}) is None
    assert permissoes.validar({**DESLIGADO, "tela": 1}) is None


def test_salvar_sem_tela_preserva_a_que_estava_ligada(tmp_path: Path) -> None:
    caminho = tmp_path / "preferencias.json"
    assert preferencias.salvar_permissoes({**DESLIGADO, "tela": True}, caminho)
    # pagina antiga grava sem a chave: nao desliga em silencio
    assert preferencias.salvar_permissoes({**ANTIGO, "apps": True}, caminho)
    salvas = preferencias.carregar_permissoes(caminho)
    assert salvas["tela"] is True and salvas["apps"] is True
    # pagina nova manda a chave: vale o que ela mandou
    assert preferencias.salvar_permissoes(DESLIGADO, caminho)
    assert preferencias.carregar_permissoes(caminho)["tela"] is False


def test_mensagem_de_bloqueio_explica_onde_ligar() -> None:
    mensagem = permissoes.mensagem_bloqueio("ver_tela")
    assert "engrenagem" in mensagem and "Permissões" in mensagem
    assert '"Ver a tela"' in mensagem


# ============================================================ ferramenta
def _registry(tmp_path: Path, permissoes_atuais: Any) -> ToolRegistry:
    settings = Settings(api_key="chave-teste", project_root=tmp_path)
    return ToolRegistry(
        settings, confirm=lambda t, m: False, permissoes_atuais=permissoes_atuais
    )


def test_ver_tela_registrada_e_bloqueada_sem_permissao(tmp_path: Path) -> None:
    registro = _registry(tmp_path, lambda: dict(DESLIGADO))
    assert "ver_tela" in registro.names
    resultado = registro.get("ver_tela")("o que esta aberto?")
    assert "desligado nas permissões" in resultado
    assert tela.estado_tela()["quadro_pendente"] is False  # nem capturou


def test_ver_tela_com_permissao_deposita_quadro(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tela, "_imagem_da_tela", lambda: _imagem())
    registro = _registry(tmp_path, lambda: {**DESLIGADO, "tela": True})
    try:
        resultado = registro.get("ver_tela")("que erro e esse?")
        assert "Capturei um quadro" in resultado
        assert "que erro e esse?" in resultado
        assert tela.vendo_tela() is True
        jpeg = tela.pegar_quadro_pendente()
        assert jpeg is not None and Image.open(io.BytesIO(jpeg)).width == 1024
        assert tela.vendo_tela() is False
    finally:
        tela.VISAO_TELA.descartar_pendente()


def test_ferramenta_falha_de_captura_e_honesta() -> None:
    visao = tela.VisaoTela(capturar=lambda: (None, tela.MSG_LINUX_SEM_FERRAMENTA))
    resultado = TelaTools(visao).ver_tela()
    assert resultado == tela.MSG_LINUX_SEM_FERRAMENTA
    assert visao.vendo_tela is False


# ===================================================== entrega na Live
def test_live_entrega_jpeg_e_aviso_antes_do_resultado(tmp_path: Path) -> None:
    pytest.importorskip("google.genai")
    from google.genai import types

    from jarvis.assistants.live_assistant import LiveAssistant

    settings = Settings(api_key="chave-teste", project_root=tmp_path)
    registro = _registry(tmp_path, lambda: {**DESLIGADO, "tela": True})
    assistente = LiveAssistant(settings, registro)
    eventos: list[tuple[str, Any]] = []

    class SessaoFalsa:
        async def send_realtime_input(self, video: Any = None, audio: Any = None) -> None:
            eventos.append(("realtime", video))

        async def send_client_content(self, turns: Any, turn_complete: bool) -> None:
            eventos.append(("aviso", (turns.parts[0].text, turn_complete)))

        async def send_tool_response(self, function_responses: Any) -> None:
            eventos.append(("resultado", function_responses[0].response["result"]))

    tela.depositar_quadro(b"\xff\xd8jpeg-falso")
    try:
        chamada = types.FunctionCall(id="1", name="current_time", args={})
        asyncio.run(
            assistente._handle_tool_call(
                SessaoFalsa(), types.LiveServerToolCall(function_calls=[chamada])
            )
        )
    finally:
        tela.VISAO_TELA.descartar_pendente()
    assert [nome for nome, _ in eventos] == ["realtime", "aviso", "resultado"]
    blob = eventos[0][1]
    assert blob.data == b"\xff\xd8jpeg-falso" and blob.mime_type == "image/jpeg"
    aviso, turn_complete = eventos[1][1]
    assert aviso == tela.AVISO_TELA and turn_complete is False
    assert tela.vendo_tela() is False


def test_live_sem_quadro_nao_envia_nada_de_tela(tmp_path: Path) -> None:
    pytest.importorskip("google.genai")
    from jarvis.assistants.live_assistant import LiveAssistant

    settings = Settings(api_key="chave-teste", project_root=tmp_path)
    assistente = LiveAssistant(settings, _registry(tmp_path, lambda: dict(DESLIGADO)))

    class SessaoFalsa:
        async def send_realtime_input(self, **kwargs: Any) -> None:
            raise AssertionError("nao era para enviar quadro nenhum")

        async def send_client_content(self, **kwargs: Any) -> None:
            raise AssertionError("nao era para avisar nada")

    tela.VISAO_TELA.descartar_pendente()
    asyncio.run(assistente._entregar_quadro_tela(SessaoFalsa()))  # nao levanta
