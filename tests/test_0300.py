"""0.30.0: FFmpeg embutido, barrinha Kobi por padrao, pessoinha editavel."""
import os
from pathlib import Path

from jarvis.ffmpeg_bin import localizar_binario
from jarvis.ui import preferencias
from jarvis.ui.orb_window import ORB_HTML


def test_ffmpeg_resolver_acha_embutido(tmp_path, monkeypatch):
    binario = tmp_path / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    binario.write_bytes(b"x")
    monkeypatch.setenv("JARVIS_FFMPEG_DIR", str(tmp_path))
    monkeypatch.setenv("PATH", "")
    assert localizar_binario("ffmpeg") == str(binario)


def test_render_sem_ffmpeg_no_path(tmp_path, monkeypatch):
    """Render de verdade usando so o binario embutido (PATH vazio)."""
    import shutil, subprocess
    real = shutil.which("ffmpeg")
    if not real:
        import pytest; pytest.skip("sem ffmpeg na maquina de teste")
    pasta = tmp_path / "bin"; pasta.mkdir()
    nome = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    (pasta / nome).symlink_to(real)
    monkeypatch.setenv("JARVIS_FFMPEG_DIR", str(pasta))
    monkeypatch.setenv("PATH", "")
    from jarvis.video_criacao import renderizar
    r = renderizar("teste", tmp_path / "v.mp4", roteiro="Voce: oi\nJarvis: ola")
    assert r["ok"] and (tmp_path / "v.mp4").stat().st_size > 1000


def test_barrinha_ligada_por_padrao(tmp_path):
    assert preferencias.barrinha_ligada(tmp_path / "nada.json") is True
    html = ORB_HTML.read_text(encoding="utf-8")
    assert 'id="cfg-barrinha" type="checkbox" role="switch" checked' in html
    assert "barrinhaLigada = CONFIG.modoBarrinha !== false" in html


def test_pessoinha_editavel():
    assert preferencias.pessoinha_valida({"roupa_estilo": "terno", "gesto": "calmo"})["roupa_estilo"] == "terno"
    assert preferencias.pessoinha_valida({"roupa_estilo": "lixo"}) is None
    html = ORB_HTML.read_text(encoding="utf-8")
    for id_ in ("cfg-pess-roupa", "cfg-pess-cor", "cfg-pess-cabelo", "cfg-pess-pele", "cfg-pess-gesto"):
        assert id_ in html
    js = Path("src/jarvis/ui/visuais/pessoinha.js").read_text(encoding="utf-8")
    assert "JARVIS_PESSOINHA" in js and "heroi" in js and "cacheado" in js


def test_builds_baixam_ffmpeg_embutido():
    assert "baixar_ffmpeg.py" in Path("packaging/build.ps1").read_text(encoding="utf-8")
    assert "baixar_ffmpeg.py" in Path("packaging/build-linux.sh").read_text(encoding="utf-8")
    assert "ffmpeg-bin" in Path("packaging/jarvis.spec").read_text(encoding="utf-8")
