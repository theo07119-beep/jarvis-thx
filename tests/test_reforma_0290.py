"""Reforma 0.29.0: vídeo de verdade, barrinha, sem Habilidades, calendário nas config."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from jarvis import video_criacao
from jarvis.ui.orb_window import MINI_SIZE, ORB_HTML


def test_roteiro_parseia_falas() -> None:
    cenas = video_criacao.montar_roteiro("x", "Você: oi\nJarvis: olá, senhor")
    assert [(c.falante, c.texto) for c in cenas] == [("boneco", "oi"), ("robo", "olá, senhor")]
    padrao = video_criacao.montar_roteiro("Python", cta="PYTHON")
    assert len(padrao) >= 5 and "PYTHON" in padrao[-1].texto


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="sem ffmpeg")
def test_renderiza_mp4_de_verdade(tmp_path: Path) -> None:
    alvo = tmp_path / "v.mp4"
    r = video_criacao.renderizar("teste", alvo, roteiro="Você: oi\nJarvis: olá")
    assert r["ok"] and alvo.is_file() and alvo.stat().st_size > 10_000
    assert alvo.with_suffix(".roteiro.txt").is_file()
    assert Path(str(r["capa"])).is_file()


def test_janela_sem_habilidades_e_calendario_nas_config() -> None:
    html = ORB_HTML.read_text(encoding="utf-8")
    assert 'id="aba-habilidades"' not in html and 'id="painel-habilidades"' not in html
    assert 'id="aba-calendario"' not in html
    assert 'id="cfg-aba-calendario"' in html and 'id="painel-calendario"' in html
    assert 'id="btn-minimizar"' not in html
    assert MINI_SIZE == (440, 58)
    assert "mouseenter" in html and "barrinhaLigada" in html
    assert "criar_video_agora" in html and "video-baixar" in html
