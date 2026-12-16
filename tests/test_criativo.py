"""Testes das ferramentas criativas: desenho, imagem, legenda e vídeo profissional.

Pillow de verdade; ffmpeg/ffprobe mockados (comandos gerados conferidos) e
também ausentes (frase honesta de instalação, sem baixar nada).
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from jarvis.config import Settings
from jarvis.tools import criativo_tools as ct
from jarvis.tools.criativo_tools import CriativoTools

PROBE = {
    "format": {"duration": "30.0"},
    "streams": [
        {
            "codec_type": "video",
            "codec_name": "hevc",
            "width": 1080,
            "height": 1920,
            "avg_frame_rate": "30/1",
            "color_transfer": "arib-std-b67",
            "color_primaries": "bt2020",
        },
        {"codec_type": "audio", "codec_name": "aac"},
    ],
}

LOUDNORM_JSON = json.dumps(
    {
        "input_i": "-20.10",
        "input_tp": "-8.00",
        "input_lra": "4.00",
        "input_thresh": "-30.50",
        "target_offset": "0.10",
    }
)


class RunnerFalso:
    """ffmpeg/ffprobe de mentira: registra comandos e cria a saída pedida."""

    def __init__(self) -> None:
        self.comandos: list[list[str]] = []
        self.cwds: list[str | None] = []

    def __call__(
        self, comando, capture_output=True, text=True, timeout=None, check=False, cwd=None
    ):
        self.comandos.append(list(comando))
        self.cwds.append(cwd)
        junto = " ".join(comando)
        if "ffprobe" in comando[0]:
            return SimpleNamespace(returncode=0, stdout=json.dumps(PROBE), stderr="")
        if "-filters" in comando:
            return SimpleNamespace(
                returncode=0,
                stdout=" zscale tonemap subtitles sidechaincompress ",
                stderr="",
            )
        if "silencedetect" in junto:
            return SimpleNamespace(
                returncode=0,
                stdout="",
                stderr="silence_start: 5.0\nsilence_end: 7.0 | silence_duration: 2.0\n",
            )
        if "print_format=json" in junto:
            return SimpleNamespace(returncode=0, stdout="", stderr=LOUDNORM_JSON)
        destino = Path(comando[-1])
        destino.parent.mkdir(parents=True, exist_ok=True)
        if destino.suffix.lower() in (".jpg", ".jpeg", ".png"):
            Image.new("RGB", (720, 1280), (90, 60, 140)).save(destino)
        else:
            destino.write_bytes(b"video-falso")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    def textos(self) -> list[str]:
        return [" ".join(comando) for comando in self.comandos]


def _settings(tmp_path: Path) -> Settings:
    return Settings(api_key="", project_root=tmp_path)


def _ferramentas(tmp_path: Path, guard, runner=None, which=None, **kwargs) -> CriativoTools:
    return CriativoTools(
        _settings(tmp_path),
        guard,
        runner=runner if runner is not None else RunnerFalso(),
        which=which if which is not None else (lambda nome: f"/usr/bin/{nome}"),
        **kwargs,
    )


def _sem_ffmpeg(tmp_path: Path, guard) -> CriativoTools:
    return _ferramentas(tmp_path, guard, which=lambda nome: None)


def _foto(home: Path, nome: str = "foto.jpg", tamanho=(800, 1000)) -> Path:
    pasta = home / "Imagens"
    pasta.mkdir(parents=True, exist_ok=True)
    caminho = pasta / nome
    Image.new("RGB", tamanho, (200, 120, 60)).save(caminho)
    return caminho


def _video(home: Path, nome: str = "bruto.mp4") -> Path:
    pasta = home / "Videos"
    pasta.mkdir(parents=True, exist_ok=True)
    caminho = pasta / nome
    caminho.write_bytes(b"bruto-falso")
    return caminho


def test_tool_names_exatos_e_metodos() -> None:
    assert CriativoTools.TOOL_NAMES == (
        "criar_desenho",
        "gerar_imagem_ia",
        "editar_imagem",
        "paleta_para_desenho",
        "ideia_desenho_detalhada",
        "briefing_edicao_video",
        "storyboard_video",
        "variantes_gancho",
        "plano_edicao_video",
        "gerar_legenda_video",
        "editar_video",
        "editar_video_profissional",
        "criar_video_slideshow",
        "criar_video_animado",
        "info_video",
    )
    for nome in CriativoTools.TOOL_NAMES:
        assert callable(getattr(CriativoTools, nome)), nome


# ------------------------------------------------------------------ desenho
def test_criar_desenho_procedural_honesto(tmp_path: Path, guard, home: Path) -> None:
    f = _ferramentas(tmp_path, guard)
    resposta = f.criar_desenho("praia ao pôr do sol")
    assert "arte gerada por código" in resposta
    assert "não imagem fotorealista" in resposta
    arquivos = list((home / "Imagens" / "Jarvis").glob("desenho-*.png"))
    assert len(arquivos) == 1
    with Image.open(arquivos[0]) as imagem:
        assert imagem.size == (1080, 1080)
    assert "tema" in f.criar_desenho("").lower()
    # temas com elemento próprio também desenham sem erro
    for tema in ("robô na cidade", "foguete no espaço", "floresta de noite"):
        assert "Desenho criado" in f.criar_desenho(tema)


def test_paleta_e_ideia_detalhada(tmp_path: Path, guard) -> None:
    f = _ferramentas(tmp_path, guard)
    paleta = f.paleta_para_desenho("dragão de fogo")
    assert paleta.count("#") == 5
    ideia = f.ideia_desenho_detalhada("um gato astronauta", "iniciante")
    assert "7 passos" in ideia and "silhueta" in ideia and "#" in ideia


def test_gerar_imagem_ia_sem_modelo_e_honesto(tmp_path: Path, guard) -> None:
    f = _ferramentas(tmp_path, guard)
    resposta = f.gerar_imagem_ia("um robô tomando café")
    assert "não está pronto" in resposta
    assert "Não vou fingir" in resposta
    assert "desenho por código" in resposta


def test_gerar_imagem_ia_com_modelo_configurado(tmp_path: Path, guard, home: Path) -> None:
    png = home / "molde.png"
    Image.new("RGB", (64, 64), (10, 20, 30)).save(png)
    parte = SimpleNamespace(
        inline_data=SimpleNamespace(data=png.read_bytes(), mime_type="image/png")
    )
    cliente = SimpleNamespace(
        models=SimpleNamespace(
            generate_content=lambda model, contents, config: SimpleNamespace(parts=[parte])
        )
    )
    settings = SimpleNamespace(api_key="chave-teste", modelo_imagem="modelo-imagem-teste")
    f = CriativoTools(settings, guard, fabrica_gemini=lambda: cliente)
    resposta = f.gerar_imagem_ia("um robô tomando café")
    assert "Imagem gerada com IA" in resposta
    assert list((home / "Imagens" / "Jarvis").glob("imagem-ia-*.png"))


# ------------------------------------------------------------------ imagem
def test_editar_imagem_filtros_giro_tamanho_texto(tmp_path: Path, guard, home: Path) -> None:
    original = _foto(home)
    antes = original.read_bytes()
    f = _ferramentas(tmp_path, guard)
    for filtro in ("vivo", "preto_e_branco", "sepia", "blur"):
        assert "Imagem editada" in f.editar_imagem("imagens/foto.jpg", filtro=filtro)
    resposta = f.editar_imagem("imagens/foto.jpg", girar=90, largura=400, texto="olha isso")
    assert "400x" in resposta
    assert original.read_bytes() == antes  # original intacto
    assert "Consigo aplicar" in f.editar_imagem("imagens/foto.jpg", filtro="neon")
    assert "Não achei" in f.editar_imagem("imagens/nao-existe.jpg")


def test_editar_imagem_capa_com_teste_120px(tmp_path: Path, guard, home: Path) -> None:
    _foto(home)
    f = _ferramentas(tmp_path, guard)
    resposta = f.editar_imagem("imagens/foto.jpg", capa=True, titulo="erro que trava tudo agora")
    assert "1080x1920" in resposta
    assert "3 primeiras palavras" in resposta
    assert "120 px" in resposta
    assert list((home / "Imagens" / "Jarvis").glob("*-120px.png"))


def test_caminho_fora_das_pastas_pessoais_recusado(tmp_path: Path, guard) -> None:
    f = _ferramentas(tmp_path, guard)
    fora = tmp_path / "fora.jpg"
    Image.new("RGB", (10, 10)).save(fora)
    assert "Não posso abrir" in f.editar_imagem(str(fora))
    assert "Não posso abrir" in f.info_video("../../etc/video.mp4")


# ------------------------------------------------------- briefing e plano
def test_briefing_quiz_com_opcoes(tmp_path: Path, guard) -> None:
    f = _ferramentas(tmp_path, guard)
    quiz = f.briefing_edicao_video()
    for trecho in (
        "Esse vídeo é pra quê?",
        "Marca-texto amarelo (recomendado)",
        "Texto gigante atrás da cabeça",
        "1080p padrão (recomendado)",
        "não cria detalhe",
        "você escolhe",
        "nada de promessa de views",
    ):
        assert trecho in quiz, trecho
    assert "link na bio" not in quiz.lower() or "nada de" in quiz.lower()


def test_briefing_respostas_salvam_ficha_com_preset(tmp_path: Path, guard, home: Path) -> None:
    f = _ferramentas(tmp_path, guard)
    resposta = f.briefing_edicao_video("objetivo: ensinar algo; legenda: karaokê")
    assert "ensinar algo" in resposta and "karaokê" in resposta
    assert "marca-texto" not in resposta.split("legenda:")[1].split(";")[0]
    fichas = list((home / "Documents" / "Jarvis").glob("briefing-edicao-*.md"))
    assert len(fichas) == 1
    assert "1080x1920" in fichas[0].read_text(encoding="utf-8")  # preset no resto
    assert "Posso editar assim" in f.briefing_edicao_video("você escolhe")


def test_storyboard_plano_e_variantes(tmp_path: Path, guard, home: Path) -> None:
    f = _ferramentas(tmp_path, guard)
    storyboard = f.storyboard_video("erro em Python", 30, "PYTHON")
    assert "Gancho" in storyboard and "Comenta PYTHON" in storyboard
    plano = f.plano_edicao_video("erro em Python", 30, "vertical", "PYTHON")
    assert "-14 LUFS" in plano and "120 px" in plano
    conteudo = next((home / "Documents" / "Jarvis").glob("plano-edicao-*.md")).read_text(
        encoding="utf-8"
    )
    for trecho in (
        "marca-texto",
        "y=1380",
        "y=1560",
        "tonemap hable desat=0",
        "ducking sidechain",
        "Assistir mudo",
        "u2netp",
    ):
        assert trecho in conteudo, trecho
    variantes = f.variantes_gancho("erro em Python", "3 ajustes")
    assert "antes/depois" in variantes and "slider" in variantes
    assert "atrás da cabeça" in variantes and "plano B" in variantes


# ------------------------------------------------------------------ legenda
def test_legenda_do_texto_marca_texto(tmp_path: Path, guard, home: Path) -> None:
    (home / "Videos").mkdir(parents=True, exist_ok=True)
    f = _ferramentas(tmp_path, guard)
    resposta = f.gerar_legenda_video(texto="olha esse erro aqui agora", duracao_segundos=3)
    assert "Legenda pronta" in resposta
    ass = next((home / "Videos" / "Jarvis").glob("legenda-*.ass")).read_text(encoding="utf-8")
    assert "PlayResX: 1080" in ass and "MarginV" not in ass.split("Style:")[1][:0]
    assert ",492,1" in ass  # centro y=1380, nada abaixo de y=1560
    assert r"{\1c&H0000C4FF&}OLHA" in ass  # palavra falada em amarelo #FFC400
    assert list((home / "Videos" / "Jarvis").glob("legenda-*.srt"))


def test_legenda_video_sem_whisper_entrega_modelo(tmp_path: Path, guard, home: Path) -> None:
    _video(home)
    f = _ferramentas(tmp_path, guard)
    resposta = f.gerar_legenda_video(caminho_video="videos/bruto.mp4")
    assert "faster-whisper" in resposta and "pip install faster-whisper" in resposta
    assert "não baixo nada sozinho" in resposta
    assert list((home / "Videos" / "Jarvis").glob("legenda-*-modelo-*.ass"))


def test_legenda_com_transcritor_injetado(tmp_path: Path, guard, home: Path) -> None:
    _video(home)
    palavras = [
        {"w": "primeira", "s": 0.0, "e": 0.4},
        {"w": "frase.", "s": 0.4, "e": 0.8},
        {"w": "segunda", "s": 1.5, "e": 1.9},
    ]
    f = _ferramentas(tmp_path, guard, transcritor=lambda arquivo: palavras)
    assert "Legenda pronta" in f.gerar_legenda_video(caminho_video="videos/bruto.mp4")


def test_receitas_puras() -> None:
    assert "zscale=t=linear:npl=100" in ct.filtro_cor_hdr("arib-std-b67")
    assert "npl=1000" in ct.filtro_cor_hdr("smpte2084")
    assert "tonemap=tonemap=hable:desat=0" in ct.filtro_cor_hdr("arib-std-b67")
    assert ct.filtro_grade("como_gravado") == ""
    assert "saturation=1.05" in ct.filtro_grade("natural_viva")
    voz = ct.cadeia_voz()
    for trecho in ("highpass=f=75", "afftdn=nr=6", "deesser", "acompressor=threshold=0.080"):
        assert trecho in voz
    final = ct.loudnorm_final(
        {
            "input_i": "-20.1",
            "input_tp": "-8",
            "input_lra": "4",
            "input_thresh": "-30.5",
            "target_offset": "0.1",
        }
    )
    assert "measured_I=-20.1" in final and "linear=true" in final and "TP=-1.8" in final
    assert ct.segmentos_sem_pausa([(5.0, 7.0), (10.0, 10.4)], 30.0) == [
        (0.0, 5.12),
        (6.88, 30.0),
    ]
    palavras = [
        {"w": w, "s": i * 0.3, "e": i * 0.3 + 0.25}
        for i, w in enumerate("um dois tres. quatro cinco".split())
    ]
    blocos = ct.agrupar_blocos(palavras)
    assert [len(b) for b in blocos] == [3, 2]  # não atravessa a frase


# ------------------------------------------------------------------ vídeo
def test_info_video_e_sem_ffprobe(tmp_path: Path, guard, home: Path) -> None:
    _video(home)
    f = _ferramentas(tmp_path, guard)
    info = f.info_video("videos/bruto.mp4")
    assert "1080x1920" in info and "30 fps" in info and "HDR" in info
    assert "FFmpeg" in _sem_ffmpeg(tmp_path, guard).info_video("videos/bruto.mp4")


def test_editar_video_comandos_e_capa(tmp_path: Path, guard, home: Path) -> None:
    _video(home)
    runner = RunnerFalso()
    f = _ferramentas(tmp_path, guard, runner=runner)
    resposta = f.editar_video(
        "videos/bruto.mp4",
        inicio="5",
        fim="1:20",
        vertical=True,
        normalizar_audio=True,
        capa=True,
    )
    assert "Vídeo pronto" in resposta and "120 px" in resposta
    comando = runner.textos()[0]
    for trecho in (
        "-ss 5.000",
        "-t 75.000",
        "crop=1080:1920",
        "loudnorm=I=-14:TP=-1.8",
        "+faststart",
    ):
        assert trecho in comando, trecho
    assert "segundos ou como 1:30" in f.editar_video("videos/bruto.mp4", inicio="banana")


def test_editar_video_sem_ffmpeg_honesto(tmp_path: Path, guard, home: Path) -> None:
    _video(home)
    resposta = _sem_ffmpeg(tmp_path, guard).editar_video("videos/bruto.mp4", vertical=True)
    assert "não está instalado" in resposta
    assert "winget install Gyan.FFmpeg" in resposta
    assert "não baixo nada sozinho" in resposta


def test_slideshow_comandos(tmp_path: Path, guard, home: Path) -> None:
    _foto(home, "a.jpg")
    _foto(home, "b.jpg")
    runner = RunnerFalso()
    f = _ferramentas(tmp_path, guard, runner=runner)
    resposta = f.criar_video_slideshow(
        "imagens/a.jpg, imagens/b.jpg", texto="meu projeto", segundos_por_imagem=2
    )
    assert "Slideshow pronto" in resposta
    comando = runner.textos()[0]
    assert "concat=n=3" in comando  # cartão de título + 2 imagens
    assert "pad=1080:1920" in comando
    assert not list((home / "Videos" / "Jarvis").glob(".cartao-titulo-*"))


def test_editar_video_profissional_pipeline_completo(tmp_path: Path, guard, home: Path) -> None:
    _video(home)
    (home / "Videos" / "legenda.ass").write_text("[Script Info]\n", encoding="utf-8")
    (home / "Music").mkdir(parents=True, exist_ok=True)
    (home / "Music" / "trilha.mp3").write_bytes(b"musica-livre")
    runner = RunnerFalso()
    f = _ferramentas(tmp_path, guard, runner=runner)
    resposta = f.editar_video_profissional(
        "videos/bruto.mp4",
        tema="erro em Python",
        legenda="videos/legenda.ass",
        musica="musicas/trilha.mp3",
        titulo_capa="erro que trava",
        gancho="para de errar isso",
        cta="PYTHON",
        cortar_pausas=True,
    )
    assert "Edição profissional pronta" in resposta
    assert "plano B" in resposta and "u2netp" in resposta  # recorte honesto
    assert "120 px" in resposta and "Auditoria" in resposta
    textos = runner.textos()
    principal = next(t for t in textos if "filter_complex" in t)
    for trecho in (
        "trim=start=0.000:end=5.120",
        "concat=n=2",
        "zscale=t=linear:npl=100",
        "tonemap=tonemap=hable:desat=0",
        "crop=1080:1920",
        "overlay=0:0",
        "subtitles='legenda.ass'",
        "afftdn=nr=6",
        "sidechaincompress=threshold=0.05:ratio=8:attack=20:release=400",
        "amix=inputs=2:duration=first:normalize=0",
        "-color_primaries bt709",
        "-color_range tv",
    ):
        assert trecho in principal, trecho
    # legenda por último: depois do overlay do gancho
    assert principal.index("overlay=0:0") < principal.index("subtitles=")
    medida = next(t for t in textos if "print_format=json" in t)
    assert "loudnorm=I=-14:TP=-1.5" in medida
    final = next(t for t in textos if "measured_I=" in t)
    assert "linear=true" in final and "TP=-1.8" in final and "-c:v copy" in final
    assert any("tile=6x6" in t for t in textos)  # folha de contato
    saidas = home / "Videos" / "Jarvis"
    assert list(saidas.glob("*-profissional-*.mp4"))
    assert list(saidas.glob("folha-contato-*.jpg"))
    auditoria = next(saidas.glob("auditoria-*.md")).read_text(encoding="utf-8")
    assert "-14" in auditoria and "Desvios declarados" in auditoria
    assert list((home / "Documents" / "Jarvis").glob("storyboard-*.md"))
    assert not list(saidas.glob(".tmp-*")) and not list(saidas.glob(".gancho-*"))


def test_profissional_sem_ffmpeg_e_validacoes(tmp_path: Path, guard, home: Path) -> None:
    _video(home)
    resposta = _sem_ffmpeg(tmp_path, guard).editar_video_profissional("videos/bruto.mp4")
    assert "FFmpeg" in resposta and "não baixo nada sozinho" in resposta
    f = _ferramentas(tmp_path, guard)
    assert ".ass ou .srt" in f.editar_video_profissional(
        "videos/bruto.mp4", legenda="videos/bruto.mp4"
    )
    assert "áudio" in f.editar_video_profissional("videos/bruto.mp4", musica="videos/bruto.mp4")


@pytest.mark.parametrize("metodo", CriativoTools.TOOL_NAMES)
def test_nenhuma_ferramenta_levanta_com_entrada_estranha(
    metodo: str, tmp_path: Path, guard
) -> None:
    import inspect

    f = _sem_ffmpeg(tmp_path, guard)
    funcao = getattr(f, metodo)
    obrigatorios = [
        p
        for p in inspect.signature(funcao).parameters.values()
        if p.default is inspect.Parameter.empty
    ]
    resultado = funcao(*([""] * len(obrigatorios)))
    assert isinstance(resultado, str) and resultado
