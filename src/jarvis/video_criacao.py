"""Criação de vídeo animado DE VERDADE: roteiro -> voz -> cenas -> MP4.

Boneco + robozinho conversando (desenho original por código, Pillow), legenda
marca-texto palavra a palavra, música gerada local baixinha sob a voz e
arquivo leve 720x1280/30fps com faststart. A voz vem do TTS do Gemini com a
chave do próprio usuário (frase a frase, timing real); sem chave/internet o
vídeo sai com legenda e música, avisando honestamente que ficou sem narração.
Usa o FFmpeg embutido no Vértice (sem instalar nada) + Pillow do pacote.
"""

from __future__ import annotations

import io
import logging
import math
import re
import shutil
import subprocess
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)
LARGURA, ALTURA, FPS = 720, 1280, 30
AMARELO = (255, 196, 0)
TINTA = (12, 12, 16)


@dataclass
class Cena:
    falante: str  # "boneco" | "robo"
    texto: str
    inicio: float = 0.0
    duracao: float = 2.5
    wav: bytes | None = None


def montar_roteiro(tema: str, roteiro: str = "", cta: str = "") -> list[Cena]:
    """Roteiro dado (linhas 'Nome: fala') ou diálogo padrão sobre o tema."""
    cenas: list[Cena] = []
    for linha in str(roteiro or "").splitlines():
        linha = linha.strip().lstrip("-•* ")
        if not linha:
            continue
        m = re.match(r"^([^:]{1,24}):\s*(.+)$", linha)
        if m:
            nome = m.group(1).strip().lower()
            falante = "robo" if any(k in nome for k in ("jarvis", "rob", "ia")) else "boneco"
            cenas.append(Cena(falante, m.group(2).strip()))
        else:
            cenas.append(Cena("boneco" if len(cenas) % 2 == 0 else "robo", linha))
    if cenas:
        return cenas[:14]
    assunto = " ".join(str(tema or "esse assunto").split()) or "esse assunto"
    palavra = " ".join(str(cta or "").split()).upper()
    falas = [
        ("boneco", f"Vértice, me explica {assunto} de um jeito simples?"),
        ("robo", f"Claro, senhor. {assunto.capitalize()} é mais simples do que parece."),
        ("boneco", "Sério? Todo mundo fala que é difícil..."),
        ("robo", "O segredo é começar pelo básico e praticar um pouquinho por dia."),
        ("boneco", "Então eu consigo aprender também?"),
        ("robo", "Consegue, senhor. Um passo de cada vez, sem pressa e sem desistir."),
        ("boneco", f"Boa! {('Comenta ' + palavra + ' que eu te mostro o caminho!') if palavra else 'Bora começar hoje mesmo!'}"),
    ]
    return [Cena(f, t) for f, t in falas]


def _fonte(tamanho: int) -> Any:
    from PIL import ImageFont

    for caminho in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\segoeuib.ttf",
    ):
        if Path(caminho).is_file():
            try:
                return ImageFont.truetype(caminho, tamanho)
            except Exception:  # noqa: BLE001
                continue
    try:
        return ImageFont.load_default(size=tamanho)
    except TypeError:
        return ImageFont.load_default()


def _quebrar(desenho: Any, texto: str, fonte: Any, largura: int) -> list[str]:
    linhas, atual = [], ""
    for palavra in texto.split():
        teste = f"{atual} {palavra}".strip()
        if desenho.textbbox((0, 0), teste, font=fonte)[2] > largura and atual:
            linhas.append(atual)
            atual = palavra
        else:
            atual = teste
    if atual:
        linhas.append(atual)
    return linhas


def _boneco(d: Any, cx: int, base: int, escala: float, boca: float, t: float) -> None:
    """Boneco original: cabeça quadrada arredondada, cabelo espetado, moletom."""
    s = escala
    pulo = int(math.sin(t * 6) * 6 * s)
    base += pulo
    # pernas/tênis
    d.rounded_rectangle([cx - 52 * s, base - 150 * s, cx - 8 * s, base - 18 * s], 14 * s, fill=(43, 72, 140))
    d.rounded_rectangle([cx + 8 * s, base - 150 * s, cx + 52 * s, base - 18 * s], 14 * s, fill=(43, 72, 140))
    d.rounded_rectangle([cx - 62 * s, base - 26 * s, cx - 2 * s, base], 10 * s, fill=(245, 245, 245))
    d.rounded_rectangle([cx + 2 * s, base - 26 * s, cx + 62 * s, base], 10 * s, fill=(225, 45, 60))
    # moletom azul com </> 
    d.rounded_rectangle([cx - 78 * s, base - 320 * s, cx + 78 * s, base - 140 * s], 34 * s, fill=(35, 99, 235))
    fonte = _fonte(max(18, int(44 * s)))
    txt = "</>"
    caixa = d.textbbox((0, 0), txt, font=fonte)
    d.text((cx - (caixa[2] - caixa[0]) / 2, base - 265 * s), txt, font=fonte, fill=(255, 255, 255))
    # braços
    balanco = int(math.sin(t * 6) * 14 * s)
    d.line([cx - 74 * s, base - 300 * s, cx - 112 * s, base - 190 * s + balanco], fill=(35, 99, 235), width=max(6, int(30 * s)))
    d.line([cx + 74 * s, base - 300 * s, cx + 112 * s, base - 190 * s - balanco], fill=(35, 99, 235), width=max(6, int(30 * s)))
    d.ellipse([cx - 128 * s, base - 208 * s + balanco, cx - 96 * s, base - 176 * s + balanco], fill=(242, 194, 155))
    d.ellipse([cx + 96 * s, base - 208 * s - balanco, cx + 128 * s, base - 176 * s - balanco], fill=(242, 194, 155))
    # cabeça
    topo = base - 520 * s
    d.rounded_rectangle([cx - 88 * s, topo, cx + 88 * s, topo + 190 * s], 42 * s, fill=(242, 194, 155))
    # cabelo espetado marrom
    for i in range(7):
        x = cx - 78 * s + i * 26 * s
        d.polygon([(x, topo + 34 * s), (x + 14 * s, topo - 42 * s), (x + 30 * s, topo + 34 * s)], fill=(92, 58, 32))
    d.rounded_rectangle([cx - 88 * s, topo, cx + 88 * s, topo + 46 * s], 22 * s, fill=(92, 58, 32))
    # olhos piscando
    pisca = (t % 3.4) < 0.12
    for dx in (-38, 38):
        if pisca:
            d.line([cx + (dx - 16) * s, topo + 102 * s, cx + (dx + 16) * s, topo + 102 * s], fill=TINTA, width=max(3, int(6 * s)))
        else:
            d.ellipse([cx + (dx - 17) * s, topo + 84 * s, cx + (dx + 17) * s, topo + 120 * s], fill=(255, 255, 255))
            d.ellipse([cx + (dx - 8) * s, topo + 92 * s, cx + (dx + 8) * s, topo + 114 * s], fill=(40, 30, 25))
            d.ellipse([cx + (dx + 1) * s, topo + 95 * s, cx + (dx + 7) * s, topo + 102 * s], fill=(255, 255, 255))
    # boca que mexe
    abertura = 6 + boca * 30
    d.ellipse([cx - 30 * s, topo + 140 * s, cx + 30 * s, topo + (140 + abertura) * s], fill=(120, 45, 45))
    d.rectangle([cx - 26 * s, topo + 140 * s, cx + 26 * s, topo + 150 * s], fill=(255, 255, 255))


def _robo(d: Any, cx: int, base: int, escala: float, boca: float, t: float) -> None:
    """Robozinho original: cubo branco/ciano, tela de rosto, antena."""
    s = escala
    flutua = int(math.sin(t * 3.2) * 10 * s)
    base += flutua
    d.ellipse([cx - 80 * s, base + 8 * s, cx + 80 * s, base + 34 * s], fill=(0, 0, 0, 70))
    # corpo
    d.rounded_rectangle([cx - 72 * s, base - 300 * s, cx + 72 * s, base - 120 * s], 36 * s, fill=(238, 246, 252), outline=(56, 189, 248), width=max(3, int(6 * s)))
    d.ellipse([cx - 26 * s, base - 262 * s, cx + 26 * s, base - 210 * s], outline=(56, 189, 248), width=max(3, int(7 * s)))
    d.ellipse([cx - 10 * s, base - 246 * s, cx + 10 * s, base - 226 * s], fill=(125, 211, 252))
    balanco = int(math.sin(t * 5) * 12 * s)
    d.line([cx - 70 * s, base - 280 * s, cx - 108 * s, base - 190 * s - balanco], fill=(203, 225, 240), width=max(6, int(26 * s)))
    d.line([cx + 70 * s, base - 280 * s, cx + 108 * s, base - 190 * s + balanco], fill=(203, 225, 240), width=max(6, int(26 * s)))
    # cabeça cubo
    topo = base - 520 * s
    d.rounded_rectangle([cx - 92 * s, topo, cx + 92 * s, topo + 200 * s], 40 * s, fill=(248, 252, 255), outline=(56, 189, 248), width=max(3, int(6 * s)))
    d.line([cx, topo, cx, topo - 52 * s], fill=(148, 197, 228), width=max(3, int(8 * s)))
    brilho = 200 + int(55 * math.sin(t * 8))
    d.ellipse([cx - 16 * s, topo - 84 * s, cx + 16 * s, topo - 52 * s], fill=(56, 189, 248), outline=(brilho, 240, 255), width=3)
    # tela do rosto
    d.rounded_rectangle([cx - 72 * s, topo + 34 * s, cx + 72 * s, topo + 172 * s], 30 * s, fill=(10, 26, 42))
    for dx in (-34, 34):
        d.rounded_rectangle([cx + (dx - 15) * s, topo + 74 * s, cx + (dx + 15) * s, topo + 104 * s], 12 * s, fill=(103, 232, 249))
    # boca: barrinhas equalizador
    for i in range(5):
        altura = (8 + boca * 34 * abs(math.sin(t * 14 + i))) * s
        x = cx + (-36 + i * 18) * s
        d.rounded_rectangle([x - 6 * s, topo + 140 * s - altura / 2, x + 6 * s, topo + 140 * s + altura / 2], 2, fill=(103, 232, 249))


_FUNDO = None


def _fundo() -> Any:
    global _FUNDO
    if _FUNDO is None:
        from PIL import Image, ImageDraw

        img = Image.new("RGB", (LARGURA, ALTURA), (24, 18, 38))
        d = ImageDraw.Draw(img, "RGBA")
        for y in range(0, ALTURA, 8):
            k = y / ALTURA
            d.rectangle([0, y, LARGURA, y + 8], fill=(int(52 + 90 * k), int(32 + 52 * k), int(72 - 20 * k)))
        for i, (x, y, r) in enumerate([(90, 210, 46), (620, 180, 58), (540, 330, 30), (150, 380, 26)]):
            d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 196, 0, 34 + (i * 7) % 30))
        d.rectangle([0, 900, LARGURA, ALTURA], fill=(38, 24, 30))
        d.rectangle([0, 900, LARGURA, 912], fill=(255, 196, 0, 160))
        _FUNDO = img
    return _FUNDO


def _quadro(cena: Cena, t_global: float, progresso: float, titulo: str) -> Any:
    from PIL import Image, ImageDraw

    img = _fundo().copy()
    d = ImageDraw.Draw(img, "RGBA")
    # título
    fonte_t = _fonte(46)
    linhas = _quebrar(d, titulo.upper()[:60], fonte_t, 640)[:2]
    y = 56
    for linha in linhas:
        caixa = d.textbbox((0, 0), linha, font=fonte_t, stroke_width=6)
        d.text(((LARGURA - caixa[2] + caixa[0]) / 2, y), linha, font=fonte_t, fill=(255, 255, 255), stroke_width=6, stroke_fill=TINTA)
        y += 56
    # personagens: quem fala cresce e boca mexe
    t_cena = t_global - cena.inicio
    boca = abs(math.sin(t_global * 16)) if t_cena < cena.duracao - 0.15 else 0.05
    ativo_boneco = cena.falante == "boneco"
    _boneco(d, 185, 905, 1.02 if ativo_boneco else 0.86, boca if ativo_boneco else 0.04, t_global)
    _robo(d, 540, 905, 1.02 if not ativo_boneco else 0.86, boca if not ativo_boneco else 0.04, t_global)
    # etiquetas
    for cx, nome, cor in ((185, "EU", AMARELO), (540, "JARVIS", (125, 211, 252))):
        fonte = _fonte(30)
        caixa = d.textbbox((0, 0), nome, font=fonte)
        larg = caixa[2] - caixa[0] + 28
        d.rounded_rectangle([cx - larg / 2, 918, cx + larg / 2, 962], 12, fill=cor)
        d.text((cx - (caixa[2] - caixa[0]) / 2, 924), nome, font=fonte, fill=TINTA)
    # legenda marca-texto palavra a palavra
    palavras = cena.texto.split()
    if palavras:
        fracao = min(1.0, max(0.0, t_cena / max(0.1, cena.duracao)))
        atual = min(len(palavras) - 1, int(fracao * len(palavras)))
        fonte = _fonte(44)
        # bloco de até 6 palavras ao redor da atual
        ini = max(0, min(atual - 2, len(palavras) - 6))
        bloco = palavras[ini:ini + 6]
        linhas = _quebrar(d, " ".join(bloco).upper(), fonte, 620)
        y = 1010
        indice = ini
        for linha in linhas[:3]:
            larg_total = d.textbbox((0, 0), linha, font=fonte, stroke_width=7)[2]
            x = (LARGURA - larg_total) / 2
            for palavra in linha.split():
                larg = d.textbbox((0, 0), palavra, font=fonte, stroke_width=7)[2]
                if indice == atual:
                    d.rounded_rectangle([x - 8, y - 4, x + larg + 8, y + 56], 10, fill=AMARELO)
                    d.text((x, y), palavra, font=fonte, fill=TINTA)
                else:
                    d.text((x, y), palavra, font=fonte, fill=(255, 255, 255), stroke_width=7, stroke_fill=TINTA)
                x += larg + d.textbbox((0, 0), " ", font=fonte)[2]
                indice += 1
            y += 62
    # barra de progresso
    d.rectangle([0, ALTURA - 10, LARGURA, ALTURA], fill=(0, 0, 0, 120))
    d.rectangle([0, ALTURA - 10, int(LARGURA * progresso), ALTURA], fill=AMARELO)
    return img


def _duracao_wav(dados: bytes) -> float:
    try:
        with wave.open(io.BytesIO(dados), "rb") as w:
            return w.getnframes() / max(1, w.getframerate())
    except Exception:  # noqa: BLE001
        return 0.0


def _audio_total(cenas: list[Cena], destino: Path) -> bool:
    """Concatena narrações (ou silêncio) num WAV 24kHz mono. True se há voz."""
    taxa, pausa = 24000, int(24000 * 0.28)
    tem_voz = any(c.wav for c in cenas)
    with wave.open(str(destino), "wb") as saida:
        saida.setnchannels(1)
        saida.setsampwidth(2)
        saida.setframerate(taxa)
        for cena in cenas:
            quadros = b""
            if cena.wav:
                try:
                    with wave.open(io.BytesIO(cena.wav), "rb") as w:
                        quadros = w.readframes(w.getnframes())
                        if w.getframerate() != taxa or w.getnchannels() != 1:
                            quadros = b""
                except Exception:  # noqa: BLE001
                    quadros = b""
            esperado = int(cena.duracao * taxa) * 2
            quadros = quadros[:esperado].ljust(esperado, b"\x00")
            saida.writeframes(quadros)
            saida.writeframes(b"\x00\x00" * pausa)
    return tem_voz


def renderizar(
    tema: str,
    destino_mp4: Path,
    *,
    roteiro: str = "",
    cta: str = "",
    chave: str = "",
    fabrica_gemini: Any = None,
    progresso: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Renderiza o vídeo animado e devolve {ok, mensagem, roteiro, duracao, tem_voz, capa}."""
    from jarvis.ffmpeg_bin import localizar_binario

    ffmpeg = localizar_binario("ffmpeg")
    if not ffmpeg:
        return {"ok": False, "mensagem": "Não achei o FFmpeg do Vértice para renderizar. Atualize o Vértice e tente de novo."}
    cenas = montar_roteiro(tema, roteiro, cta)
    titulo = " ".join(str(tema or "Vídeo novo").split())[:60] or "Vídeo novo"
    vozes = {
        "boneco": ("Puck", "jovem animado e natural, falando português do Brasil, ritmo de vídeo curto"),
        "robo": ("Charon", "mordomo britânico elegante, grave e calmo, falando português do Brasil"),
    }
    if chave:
        from jarvis import vozes as modulo_vozes

        for cena in cenas:
            if progresso:
                progresso(f"Gravando a voz: {cena.texto[:40]}…")
            voz, estilo = vozes[cena.falante]
            cena.wav = modulo_vozes.gerar_fala(cena.texto, voz, estilo, chave, fabrica_gemini)
    relogio = 0.0
    for cena in cenas:
        real = _duracao_wav(cena.wav) if cena.wav else 0.0
        cena.duracao = real if real > 0.4 else max(1.8, len(cena.texto.split()) / 2.4)
        cena.inicio = relogio
        relogio += cena.duracao + 0.28
    total = relogio
    destino_mp4.parent.mkdir(parents=True, exist_ok=True)
    audio = destino_mp4.with_suffix(".voz.wav")
    tem_voz = _audio_total(cenas, audio)
    if progresso:
        progresso("Renderizando as cenas…")
    # música gerada local: acorde suave em loop, bem baixo sob a voz
    musica = "aevalsrc=0.05*sin(2*PI*220*t)+0.04*sin(2*PI*277*t)+0.035*sin(2*PI*330*t):s=48000"
    comando = [
        ffmpeg, "-v", "error", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{LARGURA}x{ALTURA}", "-r", str(FPS), "-i", "-",
        "-i", str(audio),
        "-f", "lavfi", "-t", f"{total:.2f}", "-i", musica,
        "-filter_complex",
        "[1:a]aresample=48000,asplit=2[voz][vozsc];[2:a]volume=0.35[mus];"
        "[mus][vozsc]sidechaincompress=threshold=0.02:ratio=8:attack=20:release=300[musd];"
        "[voz][musd]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]",
        "-map", "0:v", "-map", "[a]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "128k", "-ar", "48000",
        "-t", f"{total:.2f}", "-movflags", "+faststart", str(destino_mp4),
    ]
    processo = subprocess.Popen(comando, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        assert processo.stdin is not None
        quadros = int(total * FPS)
        for n in range(quadros):
            t = n / FPS
            cena = next((c for c in cenas if c.inicio <= t < c.inicio + c.duracao + 0.28), cenas[-1])
            img = _quadro(cena, t, t / total, titulo)
            processo.stdin.write(img.tobytes())
        processo.stdin.close()
        erro = processo.stderr.read().decode("utf-8", "ignore") if processo.stderr else ""
        processo.wait(timeout=600)
    except Exception:  # noqa: BLE001
        logger.warning("render do vídeo falhou", exc_info=True)
        processo.kill()
        return {"ok": False, "mensagem": "O render falhou no meio. Tente de novo."}
    finally:
        audio.unlink(missing_ok=True)
    if processo.returncode != 0 or not destino_mp4.is_file():
        logger.warning("ffmpeg do vídeo criado: %s", erro[-500:])
        return {"ok": False, "mensagem": "O FFmpeg não conseguiu terminar o vídeo."}
    capa = destino_mp4.with_name(destino_mp4.stem + "-capa.jpg")
    try:
        _quadro(cenas[0], 0.4, 0.02, titulo).save(capa, quality=88)
    except Exception:  # noqa: BLE001
        capa = Path("")
    roteiro_texto = "\n".join(
        f"{'Vértice' if c.falante == 'robo' else 'Você'}: {c.texto}" for c in cenas
    )
    destino_mp4.with_suffix(".roteiro.txt").write_text(
        f"Tema: {titulo}\n\n{roteiro_texto}\n", encoding="utf-8"
    )
    return {
        "ok": True,
        "mensagem": "Vídeo pronto" + ("" if tem_voz else " (sem narração: faltou chave/internet do TTS)"),
        "roteiro": roteiro_texto,
        "duracao": round(total, 1),
        "tem_voz": tem_voz,
        "capa": str(capa) if str(capa) else "",
    }
