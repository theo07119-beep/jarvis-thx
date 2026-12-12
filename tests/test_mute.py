"""Testes do mute do microfone e dos visuais novos (0.15.0).

Nada aqui usa microfone, janela nem internet: a sessao Live e mockada e o
audio e sintetico.
"""

from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any

import pytest

from jarvis.mute import GerenciadorMute

RAIZ = Path(__file__).resolve().parents[1]
NOVOS_VISUAIS = ("onda", "aurora", "codigo", "aneis")


# ------------------------------------------------------------------ gerenciador
def test_mute_comeca_aberto_e_alterna() -> None:
    gerenciador = GerenciadorMute()
    assert gerenciador.mutado is False
    assert gerenciador.estado() == {"microfone_mutado": False}

    resposta = gerenciador.alternar(True)
    assert resposta["ok"] and resposta["microfone_mutado"] is True
    assert "mutado" in resposta["mensagem"]
    assert gerenciador.mutado is True

    resposta = gerenciador.alternar(False)
    assert resposta["ok"] and resposta["microfone_mutado"] is False
    assert gerenciador.mutado is False


def test_mute_log_so_eventos(tmp_path: Path) -> None:
    from jarvis import mute

    arquivo = tmp_path / "mute.log"
    mute.registrar_log("microfone mutado pelo botao", arquivo)
    texto = arquivo.read_text(encoding="utf-8")
    assert "microfone mutado pelo botao" in texto


# ------------------------------------------------------------------ sessao Live
def _assistente(tmp_path: Path) -> Any:
    pytest.importorskip("google.genai")
    from jarvis.assistants.live_assistant import LiveAssistant
    from jarvis.config import Settings
    from jarvis.tools import ToolRegistry

    settings = Settings(api_key="chave-falsa", project_root=tmp_path, headphones=True)
    return LiveAssistant(settings, ToolRegistry(settings, confirm=lambda *_: False))


def test_sessao_mutada_descarta_audio_e_desmutar_volta(tmp_path: Path) -> None:
    assistente = _assistente(tmp_path)
    gerenciador = GerenciadorMute()
    assistente.definir_fonte_mute(gerenciador)

    class AudioFalso:
        def open_mic(self) -> None:
            pass

        def read_mic(self) -> bytes:
            time.sleep(0.02)
            return b"\x01\x00" * 160

        def close_mic(self) -> None:
            pass

    assistente.audio = AudioFalso()  # type: ignore[assignment]
    enviados: list[Any] = []

    class SessaoFalsa:
        async def send_realtime_input(self, audio: Any = None, **_: Any) -> None:
            enviados.append(audio)

    async def rodar() -> None:
        tarefa = asyncio.create_task(assistente._listen(SessaoFalsa()))
        try:
            await asyncio.sleep(0.25)
            abertos = len(enviados)
            assert abertos > 0, "microfone aberto devia enviar audio"
            gerenciador.alternar(True)  # mutou no meio da sessao
            await asyncio.sleep(0.1)
            mutados = len(enviados)
            await asyncio.sleep(0.3)
            assert len(enviados) == mutados, "mutado nao pode enviar quadro nenhum"
            gerenciador.alternar(False)  # desmutou: volta a ouvir na hora
            await asyncio.sleep(0.25)
            assert len(enviados) > mutados, "desmutado devia voltar a enviar"
        finally:
            tarefa.cancel()
            with pytest.raises(asyncio.CancelledError):
                await tarefa

    asyncio.run(rodar())


def test_sessao_avisa_modelo_em_silencio_ao_mutar_e_desmutar(tmp_path: Path) -> None:
    assistente = _assistente(tmp_path)
    gerenciador = GerenciadorMute()
    assistente.definir_fonte_mute(gerenciador)
    avisos: list[str] = []

    class SessaoFalsa:
        async def send_client_content(self, turns: Any = None, turn_complete: bool = True) -> None:
            avisos.append(turns.parts[0].text)
            assert turn_complete is False  # aviso silencioso, sem disparar resposta

    async def rodar() -> None:
        tarefa = asyncio.create_task(assistente._avisar_mute(SessaoFalsa()))
        try:
            await asyncio.sleep(0.15)
            assert avisos == []  # aberto desde o inicio: nada a avisar
            gerenciador.alternar(True)
            await asyncio.sleep(0.6)
            gerenciador.alternar(False)
            await asyncio.sleep(0.6)
        finally:
            tarefa.cancel()
            with pytest.raises(asyncio.CancelledError):
                await tarefa

    asyncio.run(rodar())
    assert any("mutou o microfone" in aviso for aviso in avisos)
    assert any("desmutou o microfone" in aviso for aviso in avisos)


def test_persona_sabe_do_mute_sem_fingir() -> None:
    from jarvis.persona import build_system_prompt

    texto = build_system_prompt({"area de trabalho": Path.home()}, ["calculadora"])
    assert "MICROFONE MUTADO" in texto
    assert "nunca finja que ouviu" in texto
    assert "Ctrl+M" in texto


# ------------------------------------------------------------------------ ponte
def test_ponte_microfone_mutar_e_estado() -> None:
    from jarvis.ui.api_config import METODOS_PUBLICOS, ApiJs

    assert "microfone_mutar" in METODOS_PUBLICOS
    gerenciador = GerenciadorMute()
    api = ApiJs(mute=gerenciador)

    assert api.estado_config()["microfone_mutado"] is False
    resposta = api.microfone_mutar(True)
    assert resposta["ok"] and resposta["microfone_mutado"] is True
    assert api.estado_config()["microfone_mutado"] is True
    resposta = api.microfone_mutar(False)
    assert resposta["ok"] and resposta["microfone_mutado"] is False
    assert api.microfone_mutar("sim")["ok"] is False  # tipo invalido nao muda nada
    assert gerenciador.mutado is False


def test_orb_tem_botao_mute_e_ctrl_m_sem_urls_externas() -> None:
    orb = (RAIZ / "src" / "jarvis" / "ui" / "orb.html").read_text(encoding="utf-8")
    assert 'id="btn-mute"' in orb
    assert "microfone_mutar" in orb
    assert "Ctrl+M" in orb
    assert "http://" not in orb and "https://" not in orb


# ------------------------------------------------------------------ visuais novos
def test_visuais_novos_declarados_e_selecionaveis() -> None:
    from jarvis.ui import preferencias

    orb = (RAIZ / "src" / "jarvis" / "ui" / "orb.html").read_text(encoding="utf-8")
    for id_visual in NOVOS_VISUAIS:
        assert id_visual in preferencias.VISUAIS
        assert preferencias.visual_valido(id_visual)
        arquivo = RAIZ / "src" / "jarvis" / "ui" / "visuais" / f"{id_visual}.js"
        codigo = arquivo.read_text(encoding="utf-8")
        assert f'id: "{id_visual}"' in codigo
        assert "descricao:" in codigo
        assert "desenhar" in codigo
        assert "http://" not in codigo and "https://" not in codigo
        assert f'"{id_visual}"' in orb  # na ORDEM da tela de escolha
