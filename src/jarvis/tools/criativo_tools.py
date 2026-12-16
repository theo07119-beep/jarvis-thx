"""Ferramentas criativas: desenho, imagem e edição de vídeo profissional.

Conhecimento interno de edição (método original, genérico): briefing por quiz
antes de editar, storyboard antes do render, legenda palavra a palavra com
destaque marca-texto, elemento preso na fala, cor viva natural com conversão
HDR (HLG/PQ) para SDR via ``zscale`` + ``tonemap=hable:desat=0``, voz tratada
com mix final em -14 LUFS (loudnorm em 2 passadas, TP interno -1,8 para AAC),
música livre fornecida pelo usuário com ducking sidechain (quase zero sob a
voz, presente sem voz), capa com rosto + até 3 palavras testada em 120 px e
auditoria final (folha de contato + revisão mudo/áudio/completo).

Honestidade de limites: desenho procedural é arte gerada por código (Pillow),
não imagem fotorealista de IA; imagem de IA só roda se houver chave do Google
E um modelo de imagem configurado (``modelo_imagem``/``image_model`` nas
configurações — o provedor de texto não gera imagem); vídeo usa o FFmpeg já
instalado no sistema (nada é baixado ou instalado sozinho); transcrição usa
faster-whisper local se estiver instalado; texto atrás da cabeça exige
onnxruntime + modelo de recorte (u2netp) — sem isso, o plano B é texto
cinético no topo, dito com todas as letras. Música nunca é baixada: só entra
arquivo que o usuário já tem, e a licença é responsabilidade dele conferir.

Segurança: todo caminho passa pelo ``PathGuard`` (atalhos imagens/videos/
documentos, pasta protegida recusada, leitura só das pastas pessoais);
comandos externos são listas fechadas (sem shell) só para ffmpeg/ffprobe já
instalados; nenhum código desconhecido é executado. Nenhuma ferramenta
levanta exceção: erro vira frase simples em pt-BR.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import logging
import math
import random
import re
import shutil
import subprocess
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from jarvis.config import Settings
    from jarvis.tools.security import PathGuard

logger = logging.getLogger(__name__)

# ------------------------------------------------------------------ mensagens
MSG_TEMA_VAZIO = "Sobre qual tema, senhor? Diga algo como: desenha uma praia ao pôr do sol."
MSG_DESENHO_FALHOU = "Senhor, não consegui criar o desenho agora. Tente de novo."
MSG_SEM_MODELO_IMAGEM = (
    "Senhor, para gerar imagem com IA eu preciso da chave do Google e de um modelo "
    "de imagem configurado, e isso não está pronto aqui. Não vou fingir que gerei. "
    "Posso criar agora um desenho por código, grátis e local: é só pedir "
    "'cria um desenho de ...'."
)
MSG_IMAGEM_IA_FALHOU = (
    "Senhor, o modelo de imagem não respondeu agora. Posso criar um desenho por "
    "código enquanto isso, é só pedir."
)
MSG_QUAL_IMAGEM = "Qual imagem, senhor? Diga onde ela está, ex.: imagens/foto.jpg."
MSG_QUAL_VIDEO = "Qual vídeo, senhor? Diga onde ele está, ex.: videos/video.mp4."
MSG_CAMINHO_RECUSADO = (
    "Não posso abrir esse caminho, senhor. Use uma pasta pessoal, ex.: imagens/foto.jpg."
)
MSG_NAO_ACHEI = "Não achei esse arquivo, senhor. Confira o nome e a pasta."
MSG_EXT_IMAGEM = "Isso não parece uma imagem, senhor. Aceito JPG, PNG, WebP, GIF e BMP."
MSG_EXT_VIDEO = "Isso não parece um vídeo, senhor. Aceito MP4, MOV, MKV, WebM e AVI."
MSG_EXT_AUDIO = "Isso não parece um áudio, senhor. Aceito MP3, WAV, M4A, AAC, FLAC e OGG."
MSG_GRANDE = "Esse arquivo é grande demais para mim, senhor."
MSG_EDITAR_FALHOU = "Senhor, não consegui editar agora. Tente de novo em instantes."
MSG_FILTRO = (
    "Consigo aplicar vivo, preto_e_branco, sepia ou blur, senhor; também giro, "
    "redimensiono, escrevo texto e monto capa com título grande."
)
MSG_SEM_FFMPEG = (
    "Senhor, para mexer em vídeo eu uso o FFmpeg, que é gratuito, mas ele não está "
    "instalado neste computador e eu não baixo nada sozinho. Para instalar: no "
    "Windows, abra o terminal e rode 'winget install Gyan.FFmpeg'; no Linux, "
    "'sudo apt install ffmpeg' (ou o gerenciador da sua distribuição). Depois me "
    "peça de novo. Enquanto isso, posso montar o plano de edição e o storyboard."
)
MSG_VIDEO_FALHOU = "Senhor, o FFmpeg não conseguiu terminar esse vídeo. Tente outro arquivo."
MSG_TEXTO_LEGENDA_VAZIO = (
    "Senhor, me diga o texto falado (e a duração, se souber) ou o caminho do vídeo "
    "para eu gerar a legenda."
)

EXT_IMAGEM = frozenset({".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"})
EXT_VIDEO = frozenset({".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi"})
EXT_AUDIO = frozenset({".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus"})
EXT_LEGENDA = frozenset({".ass", ".srt"})
IMAGEM_MAX_BYTES = 25 * 1024 * 1024
IMAGEM_MAX_PIXELS = 40_000_000
VIDEO_MAX_BYTES = 4 * 1024 * 1024 * 1024

# Identidade visual padrão do editor (genérica): um acento forte por vez.
AMARELO = "#FFC400"
TINTA = "#0C0C10"
BRANCO = "#FFFFFF"
VERMELHO_ALERTA = "#E11D2A"
VERDE_OK = "#22C55E"
BRANCO_RGB = (255, 255, 255)

# ------------------------------------------------------- quiz de briefing
# Uma pergunta por vez, opções curtas; a recomendada é o preset padrão.
# Nada de termo técnico que o usuário não precisa saber (codec/fps/HDR o
# editor mede no arquivo), nada de preço/idade/link na bio como opção.
PERGUNTAS_BRIEFING: tuple[dict[str, Any], ...] = (
    {
        "id": "objetivo",
        "pergunta": "Esse vídeo é pra quê?",
        "opcoes": ("Crescer o canal", "Ensinar algo", "Mostrar um projeto", "Outro (eu explico)"),
    },
    {
        "id": "cta",
        "pergunta": "No final, peço pra comentar qual palavra?",
        "opcoes": ("Comenta a palavra que eu disser", "Sem CTA, só o conteúdo"),
    },
    {
        "id": "legenda",
        "pergunta": "Legenda como?",
        "opcoes": (
            "Marca-texto amarelo (recomendado)",
            "Karaokê",
            "Bloco limpo",
            "Sem legenda",
        ),
    },
    {
        "id": "motion",
        "pergunta": "Quanto de elemento animado na tela?",
        "opcoes": (
            "Nível referência (recomendado)",
            "Leve",
            "Máximo viral",
            "Só corte limpo",
        ),
    },
    {
        "id": "gancho",
        "pergunta": "Gancho dos primeiros segundos?",
        "opcoes": (
            "Texto gigante atrás da cabeça (recomendado)",
            "Antes/depois (slider)",
            "Número tela cheia contando",
            "Palavra riscada e trocada",
            "Texto cinético no topo",
        ),
    },
    {
        "id": "ritmo",
        "pergunta": "Ritmo da edição?",
        "opcoes": ("Viral rápido (recomendado)", "Meio-termo", "Natural"),
    },
    {
        "id": "cor",
        "pergunta": "Cor do vídeo?",
        "opcoes": ("Natural viva (recomendado)", "Como gravado", "Cinema suave"),
    },
    {
        "id": "musica",
        "pergunta": "Música de fundo?",
        "opcoes": (
            "Livre, quase zero na voz (recomendado)",
            "Livre, um pouco mais presente",
            "Só abertura e final",
            "Sem música",
        ),
    },
    {
        "id": "qualidade",
        "pergunta": "Qualidade do arquivo final?",
        "opcoes": ("1080p padrão (recomendado)", "Leve pro celular", "4K mesmo assim"),
        "aviso": (
            "4K demora bem mais, fica pesado no celular e não cria detalhe se o "
            "bruto não for 4K de verdade."
        ),
    },
    {
        "id": "capa",
        "pergunta": "Faço a capa do vídeo também?",
        "opcoes": (
            "Sim, rosto + até 3 palavras (recomendado)",
            "Sim, só texto forte",
            "Não precisa de capa",
        ),
    },
    {
        "id": "prazo",
        "pergunta": "Pra quando?",
        "opcoes": ("Hoje, o quanto antes", "Sem pressa, capricha"),
    },
)

PRESET_REFERENCIA: dict[str, str] = {
    "objetivo": "crescer o canal",
    "cta": "comenta a palavra combinada",
    "legenda": "marca-texto amarelo, palavra a palavra, bloco de 2 a 4 palavras",
    "motion": "nível referência: elemento preso na palavra falada, 100 a 250 ms",
    "gancho": "texto gigante atrás da cabeça (plano B: texto no topo)",
    "ritmo": "viral rápido: pausa apertada, mudança visual a cada 1,5 a 2,5 s",
    "cor": "natural viva; HDR convertido pra SDR sem lavar",
    "musica": "livre, quase zero sob a voz (ducking), boa sem voz",
    "qualidade": "1080x1920, 30 fps, arquivo leve com faststart",
    "capa": "rosto + até 3 palavras, testada em 120 px",
    "prazo": "hoje, o quanto antes, com estimativa dita antes",
}

_PALETAS: dict[str, tuple[tuple[str, str], ...]] = {
    "por do sol": (
        ("#2B1055", "céu profundo"),
        ("#7597DE", "céu claro"),
        ("#FF7E5F", "laranja do horizonte"),
        ("#FEB47B", "luz quente"),
        ("#1A1A2E", "silhueta"),
    ),
    "oceano": (
        ("#012A4A", "mar fundo"),
        ("#01497C", "azul médio"),
        ("#2A9D8F", "verde-água"),
        ("#A9D6E5", "espuma"),
        ("#F4F1DE", "areia clara"),
    ),
    "floresta": (
        ("#1B4332", "sombra da mata"),
        ("#2D6A4F", "verde folha"),
        ("#74C69D", "folha clara"),
        ("#D8F3DC", "luz entre árvores"),
        ("#6F4518", "tronco"),
    ),
    "galaxia": (
        ("#0B0C2A", "espaço"),
        ("#3A0CA3", "nebulosa roxa"),
        ("#7209B7", "nebulosa viva"),
        ("#4CC9F0", "estrela fria"),
        ("#F72585", "acento"),
    ),
    "tecnologia": (
        ("#0C0C10", "fundo grafite"),
        ("#1F2937", "painel"),
        ("#FFC400", "destaque"),
        ("#FFFFFF", "texto"),
        ("#38BDF8", "detalhe frio"),
    ),
    "doce": (
        ("#FFF1F2", "fundo claro"),
        ("#F9A8D4", "rosa"),
        ("#F472B6", "rosa forte"),
        ("#A78BFA", "lilás"),
        ("#312E81", "contorno"),
    ),
    "fogo": (
        ("#1A0505", "fundo escuro"),
        ("#7F1D1D", "vermelho fundo"),
        ("#DC2626", "chama"),
        ("#F97316", "laranja"),
        ("#FDE68A", "núcleo claro"),
    ),
    "gelo": (
        ("#082F49", "azul noite"),
        ("#0369A1", "azul gelo"),
        ("#7DD3FC", "gelo claro"),
        ("#E0F2FE", "neve"),
        ("#FFFFFF", "brilho"),
    ),
}


def _normalizar(texto: object) -> str:
    bruto = unicodedata.normalize("NFKD", str(texto or ""))
    sem_acento = "".join(c for c in bruto if not unicodedata.combining(c))
    return " ".join(sem_acento.lower().split())


def _slug(texto: str, limite: int = 40) -> str:
    limpo = re.sub(r"[^a-z0-9]+", "-", _normalizar(texto)).strip("-")
    return limpo[:limite].strip("-") or "sem-titulo"


def _hex_para_rgb(cor: str) -> tuple[int, int, int]:
    valor = cor.lstrip("#")
    return int(valor[0:2], 16), int(valor[2:4], 16), int(valor[4:6], 16)


def _misturar(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))  # type: ignore[return-value]


def _paleta_do_tema(tema: str, paleta: str = "") -> tuple[tuple[str, str], ...]:
    """Paleta nomeada, ou a que combina com o tema, ou gerada da semente do tema."""
    pedido = _normalizar(paleta)
    if pedido in _PALETAS:
        return _PALETAS[pedido]
    texto = _normalizar(tema)
    regras = (
        (("praia", "mar", "oceano", "onda", "peixe"), "oceano"),
        (("floresta", "arvore", "mata", "selva", "jardim"), "floresta"),
        (("espaco", "galaxia", "estrela", "planeta", "foguete", "lua"), "galaxia"),
        (("robo", "computador", "tecnologia", "circuito", "game", "jogo"), "tecnologia"),
        (("fogo", "dragao", "vulcao", "chama"), "fogo"),
        (("neve", "gelo", "inverno", "pinguim"), "gelo"),
        (("doce", "bolo", "sorvete", "unicornio"), "doce"),
        (("sol", "por do sol", "montanha", "deserto", "campo"), "por do sol"),
    )
    for palavras, nome in regras:
        if any(p in texto for p in palavras):
            return _PALETAS[nome]
    # Paleta gerada: matiz da semente do tema, sempre as mesmas 5 funções.
    import colorsys

    semente = int(hashlib.sha256(texto.encode("utf-8")).hexdigest()[:8], 16)
    matiz = (semente % 360) / 360.0
    papeis = (
        ("fundo", 0.0, 0.55, 0.18),
        ("cor principal", 0.0, 0.75, 0.45),
        ("cor de apoio", 0.08, 0.70, 0.60),
        ("luz", 0.14, 0.55, 0.85),
        ("acento", 0.5, 0.85, 0.55),
    )
    resultado = []
    for papel, desloc, sat, luz in papeis:
        r, g, b = colorsys.hls_to_rgb((matiz + desloc) % 1.0, luz, sat)
        resultado.append((f"#{round(r * 255):02X}{round(g * 255):02X}{round(b * 255):02X}", papel))
    return tuple(resultado)


def _tempo_segundos(valor: object) -> float | None:
    """Aceita 90, 90.5, "90", "1:30" e "00:01:30"; None se não entender."""
    if isinstance(valor, int | float) and not isinstance(valor, bool):
        return float(valor) if math.isfinite(float(valor)) and float(valor) >= 0 else None
    texto = str(valor or "").strip().replace(",", ".")
    if not texto:
        return None
    if re.fullmatch(r"\d+(?:\.\d+)?", texto):
        return float(texto)
    partes = texto.split(":")
    if len(partes) in (2, 3) and all(re.fullmatch(r"\d+(?:\.\d+)?", p) for p in partes):
        numeros = [float(p) for p in partes]
        if len(numeros) == 2:
            return numeros[0] * 60 + numeros[1]
        return numeros[0] * 3600 + numeros[1] * 60 + numeros[2]
    return None


def _fmt_tempo(segundos: float) -> str:
    total = max(0.0, float(segundos))
    minutos, resto = divmod(total, 60)
    if minutos >= 60:
        horas, minutos = divmod(minutos, 60)
        return f"{int(horas)}:{int(minutos):02d}:{resto:05.2f}".replace(".", ",")
    return f"{int(minutos)}:{resto:05.2f}".replace(".", ",")


def _fmt_numero(valor: float, casas: int = 1) -> str:
    return f"{valor:.{casas}f}".replace(".", ",")


# ------------------------------------------- receitas de vídeo (puras)
def filtro_cor_hdr(transfer: str) -> str:
    """Cadeia HDR->SDR BT.709: linearizar, tonemap hable sem dessaturar, etiquetar.

    HLG usa pico nominal 100; PQ de celular costuma mirar 1000 nits.
    Tirar o ``format=gbrpf32le`` ou o ``zscale=p=bt709`` volta o lavado.
    """
    npl = 1000 if _normalizar(transfer) in ("smpte2084", "pq") else 100
    return (
        f"zscale=t=linear:npl={npl},format=gbrpf32le,zscale=p=bt709,"
        "tonemap=tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv"
    )


def filtro_grade(cor: str = "natural_viva") -> str:
    """Grade leve depois da conversão; saturação contida pra pele não laranjar."""
    pedido = _normalizar(cor).replace(" ", "_")
    if pedido in ("como_gravado", "nenhuma", "sem_grade"):
        return ""
    if pedido in ("cinema_suave", "cinema"):
        return "eq=contrast=1.10:saturation=1.03:brightness=0.00,vibrance=intensity=0.10"
    # natural viva (padrão): um ajuste só, sem somar saturação duas vezes.
    return "eq=contrast=1.06:saturation=1.05:brightness=0.01,vibrance=intensity=0.18"


def cadeia_voz(threshold: float = 0.08) -> str:
    """Voz limpa e natural, nesta ordem: rumble, denoise leve, lama, de-esser,
    presença, ar e compressão suave. ``threshold`` calibra pelo pico do bruto
    (pico - 10 dB em linear); 0,08 é o ponto de partida."""
    limiar = min(0.9, max(0.005, float(threshold)))
    return (
        "aresample=48000,highpass=f=75:poles=2,afftdn=nr=6:nf=-35:tn=1,"
        "equalizer=f=250:width_type=o:width=1.2:g=-2,"
        "deesser=i=0.35:m=0.5:f=0.5,"
        "equalizer=f=3000:width_type=o:width=1.5:g=2.5,"
        "equalizer=f=6500:width_type=o:width=1.2:g=1.5,"
        f"acompressor=threshold={limiar:.3f}:ratio=2.5:attack=8:release=180:"
        "makeup=1:knee=2.828:detection=rms"
    )


def filtro_ducking(volume_bed: float = 0.25, ratio: int = 8) -> str:
    """Música abaixa sozinha quando a voz entra (sidechain); amix sem normalizar,
    senão a voz abaixa junto — erro clássico."""
    return f"aresample=48000,volume={volume_bed:.2f},equalizer=f=2500:width_type=o:width=1.5:g=-4"


def loudnorm_medida() -> str:
    """Passada 1: medir a mix já tratada (não o bruto)."""
    return "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json"


def loudnorm_final(medidos: dict[str, Any] | None) -> str:
    """Passada 2 linear com os valores medidos; TP interno -1,8 porque o AAC
    sobe o pico ~0,14 dB (entrega perto de -1,67, dentro do teto -1,5)."""
    if not medidos:
        return "loudnorm=I=-14:TP=-1.8:LRA=11,aresample=48000"
    return (
        "loudnorm=I=-14:TP=-1.8:LRA=11"
        f":measured_I={medidos['input_i']}:measured_TP={medidos['input_tp']}"
        f":measured_LRA={medidos['input_lra']}:measured_thresh={medidos['input_thresh']}"
        f":offset={medidos['target_offset']}:linear=true,aresample=48000"
    )


def segmentos_sem_pausa(
    silencios: list[tuple[float, float]], duracao: float, folga: float = 0.12
) -> list[tuple[float, float]]:
    """Trechos que ficam ao apertar pausas mortas, com folga nas bordas pra não
    comer consoante. Pausa curta (respiro) não vira corte: só silêncio > 0,8 s."""
    if duracao <= 0:
        return []
    cortes = sorted(
        (max(0.0, ini + folga), min(duracao, fim - folga))
        for ini, fim in silencios
        if fim - ini > 0.8 and fim - folga > ini + folga
    )
    segmentos: list[tuple[float, float]] = []
    cursor = 0.0
    for ini, fim in cortes:
        if ini > cursor + 0.05:
            segmentos.append((cursor, ini))
        cursor = max(cursor, fim)
    if cursor < duracao - 0.05:
        segmentos.append((cursor, duracao))
    return segmentos or [(0.0, duracao)]


def agrupar_blocos(palavras: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Blocos de legenda por sentido: 2 a 4 palavras, nunca atravessa fronteira
    de frase, pausa > 0,45 s quebra, palavra gigante ganha bloco próprio."""
    blocos: list[list[dict[str, Any]]] = []
    atual: list[dict[str, Any]] = []

    def fechar() -> None:
        nonlocal atual
        if atual:
            blocos.append(atual)
            atual = []

    for indice, palavra in enumerate(palavras):
        texto = str(palavra.get("w", "")).strip()
        if not texto:
            continue
        if atual:
            pausa = float(palavra["s"]) - float(atual[-1]["e"])
            frase_anterior = str(atual[-1].get("w", "")).rstrip().endswith((".", "!", "?", ";"))
            if pausa > 0.45 or frase_anterior or len(atual) >= 4:
                fechar()
        if len(texto.strip(".,!?;:")) >= 11 and atual:
            fechar()
        atual.append(palavra)
        if len(texto.strip(".,!?;:")) >= 11:
            fechar()
        elif indice == len(palavras) - 1:
            fechar()
    fechar()
    return blocos


def _tempo_ass(segundos: float) -> str:
    total = max(0.0, float(segundos))
    horas = int(total // 3600)
    minutos = int((total % 3600) // 60)
    resto = total % 60
    return f"{horas}:{minutos:02d}:{resto:05.2f}"


def _tempo_srt(segundos: float) -> str:
    total = max(0.0, float(segundos))
    horas = int(total // 3600)
    minutos = int((total % 3600) // 60)
    resto = total % 60
    return f"{horas:02d}:{minutos:02d}:{resto:06.3f}".replace(".", ",")


def gerar_ass(palavras: list[dict[str, Any]]) -> str:
    """Legenda .ass marca-texto palavra a palavra (1080x1920).

    Bloco de 2 a 4 palavras em caixa alta, centro em y=1380 (MarginV=492),
    nada abaixo de y=1560; a palavra falada agora acende em amarelo
    #FFC400 com contorno preto grosso. A caixa inclinada com pop elástico
    do sistema completo pede render quadro a quadro; no .ass queimado pelo
    FFmpeg o destaque é a cor da palavra — aproximação honesta, sincronia
    real palavra a palavra.
    """
    cabecalho = (
        "[Script Info]\n"
        "Title: Legenda marca-texto\n"
        "ScriptType: v4.00+\n"
        "PlayResX: 1080\n"
        "PlayResY: 1920\n"
        "WrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, "
        "ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding\n"
        # ASS usa &HAABBGGRR: branco, amarelo #FFC400, contorno preto tinta.
        "Style: MarcaTexto,Montserrat Black,96,&H00FFFFFF,&H0000C4FF,&H00100C0C,"
        "&H96000000,-1,0,0,0,100,100,0,0,1,11,3,2,90,90,492,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    linhas: list[str] = []
    for bloco in agrupar_blocos(palavras):
        for destaque, palavra in enumerate(bloco):
            inicio = float(palavra["s"])
            fim = float(palavra["e"])
            if destaque == 0:
                inicio = max(0.0, inicio - 0.08)  # lead-in: olho chega antes
            if fim <= inicio:
                fim = inicio + 0.08
            partes = []
            for posicao, item in enumerate(bloco):
                texto = str(item["w"]).strip().upper().replace("{", "(").replace("}", ")")
                if posicao == destaque:
                    partes.append(r"{\1c&H0000C4FF&}" + texto + r"{\1c&H00FFFFFF&}")
                else:
                    partes.append(texto)
            linhas.append(
                f"Dialogue: 0,{_tempo_ass(inicio)},{_tempo_ass(fim)},MarcaTexto,,0,0,0,,"
                + " ".join(partes)
            )
    return cabecalho + "\n".join(linhas) + "\n"


def gerar_srt(palavras: list[dict[str, Any]]) -> str:
    """Mesmos blocos em .srt (sem destaque de palavra; serve de modelo/manual)."""
    linhas: list[str] = []
    for numero, bloco in enumerate(agrupar_blocos(palavras), start=1):
        texto = " ".join(str(p["w"]).strip() for p in bloco)
        linhas.append(
            f"{numero}\n{_tempo_srt(float(bloco[0]['s']))} --> "
            f"{_tempo_srt(float(bloco[-1]['e']))}\n{texto}\n"
        )
    return "\n".join(linhas)


class CriativoTools:
    """Desenho procedural, imagem, legenda e edição de vídeo nível referência."""

    TOOL_NAMES: tuple[str, ...] = (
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

    def __init__(
        self,
        settings: Settings,
        guard: PathGuard | None = None,
        pasta: Path | None = None,
        fabrica_gemini: Any | None = None,
        runner: Any | None = None,
        which: Any | None = None,
        transcritor: Any | None = None,
    ) -> None:
        """Cria as ferramentas criativas.

        Args:
            settings: configurações (chave do Google; modelo de imagem opcional
                em ``modelo_imagem``/``image_model``, se um dia existir).
            guard: guarda de caminhos (atalhos imagens/videos/documentos);
                None usa a pasta pessoal padrão.
            pasta: pasta base alternativa para saídas (testes); com ``guard``
                dado, o guard manda.
            fabrica_gemini: cria o cliente Gemini (injetável em testes).
            runner: executa ffmpeg/ffprobe (injetável; padrão subprocess.run).
            which: localiza ffmpeg/ffprobe (injetável; padrão shutil.which).
            transcritor: transcreve vídeo em palavras com tempo (injetável;
                padrão faster-whisper local, se instalado).
        """
        self._settings = settings
        self._guard = guard
        self._pasta = pasta
        self._fabrica_gemini = fabrica_gemini
        self._runner = runner
        self._which = which
        self._transcritor = transcritor

    # ------------------------------------------------------------- caminhos
    def _destino(self, atalho: str, nome_arquivo: str, pasta_padrao: str) -> Path:
        """Caminho final: guard manda; senão pasta injetada; senão pasta pessoal."""
        if self._guard is not None:
            return self._guard.resolve(atalho)
        if self._pasta is not None:
            return Path(self._pasta) / nome_arquivo
        return Path.home() / pasta_padrao / "Jarvis" / nome_arquivo

    def _preparar_saida(self, alvo: Path) -> bool:
        if self._guard is not None and self._guard.is_protected(alvo):
            return False
        alvo.parent.mkdir(parents=True, exist_ok=True)
        return True

    def _entrada(
        self, caminho: object, extensoes: frozenset[str], msg_ext: str, msg_vazio: str
    ) -> Path | str:
        """Arquivo de entrada validado, ou a frase de erro para falar."""
        pedido = str(caminho or "").strip().strip('"')
        if not pedido:
            return msg_vazio
        try:
            if self._guard is not None:
                arquivo = self._guard.resolve(pedido)
                if self._guard.is_protected(arquivo) or not self._guard.is_personal(arquivo):
                    return MSG_CAMINHO_RECUSADO
            elif self._pasta is not None:
                bruto = Path(pedido).expanduser()
                arquivo = bruto if bruto.is_absolute() else Path(self._pasta) / bruto
                if not arquivo.resolve().is_relative_to(Path(self._pasta).resolve()):
                    return MSG_CAMINHO_RECUSADO
            else:
                arquivo = Path(pedido).expanduser()
                if not arquivo.resolve().is_relative_to(Path.home().resolve()):
                    return MSG_CAMINHO_RECUSADO
        except Exception:  # noqa: BLE001 - caminho recusado vira frase simples
            logger.info("caminho recusado: %s", pedido[:80])
            return MSG_CAMINHO_RECUSADO
        if arquivo.suffix.lower() not in extensoes:
            return msg_ext
        try:
            if not arquivo.is_file():
                return MSG_NAO_ACHEI
            if arquivo.stat().st_size > VIDEO_MAX_BYTES:
                return MSG_GRANDE
        except OSError:
            return MSG_NAO_ACHEI
        return arquivo

    def _salvar_texto(self, atalho: str, nome: str, pasta: str, conteudo: str) -> Path | None:
        try:
            alvo = self._destino(atalho, nome, pasta)
            if not self._preparar_saida(alvo):
                return None
            alvo.write_text(conteudo, encoding="utf-8")
            return alvo
        except Exception:  # noqa: BLE001 - a ferramenta nunca levanta
            logger.warning("falha ao salvar %s", nome, exc_info=True)
            return None

    @staticmethod
    def _carimbo() -> str:
        return datetime.now().strftime("%Y-%m-%d-%H%M%S")

    # ------------------------------------------------------------- fontes
    @staticmethod
    def _fonte(tamanho: int) -> Any:
        """Fonte pesada do sistema quando existe; senão a padrão do Pillow."""
        from PIL import ImageFont

        candidatas = (
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            r"C:\Windows\Fonts\arialbd.ttf",
            r"C:\Windows\Fonts\segoeuib.ttf",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        )
        for caminho in candidatas:
            if Path(caminho).is_file():
                try:
                    return ImageFont.truetype(caminho, tamanho)
                except Exception:  # noqa: BLE001 - tenta a próxima
                    continue
        try:
            return ImageFont.load_default(size=tamanho)
        except TypeError:  # Pillow antigo sem size
            return ImageFont.load_default()

    def _texto_que_cabe(self, desenho: Any, texto: str, largura_max: int, tamanho: int) -> Any:
        """Maior fonte (até ``tamanho``) em que ``texto`` cabe em ``largura_max``."""
        atual = tamanho
        while atual > 24:
            fonte = self._fonte(atual)
            caixa = desenho.textbbox((0, 0), texto, font=fonte, stroke_width=max(2, atual // 14))
            if caixa[2] - caixa[0] <= largura_max:
                return fonte
            atual = int(atual * 0.88)
        return self._fonte(24)

    # ------------------------------------------------------------- desenho
    def criar_desenho(self, tema: str, paleta: str = "", estilo: str = "") -> str:
        """Cria um desenho por código (arte procedural) e salva PNG em Imagens/Jarvis.

        É ilustração gerada com formas, gradiente e paleta — não é imagem
        fotorealista de IA, e eu digo isso ao entregar.

        Args:
            tema: o que desenhar, ex.: "praia ao pôr do sol", "robô na cidade".
            paleta: nome opcional (oceano, floresta, galaxia, tecnologia,
                por do sol, fogo, gelo, doce); vazio escolhe pelo tema.
            estilo: opcional, ex.: "geometrico" (formas) ou "paisagem".
        """
        assunto = " ".join(str(tema or "").split())
        if not assunto:
            return MSG_TEMA_VAZIO
        try:
            imagem = self._desenhar(assunto, paleta, estilo)
            nome = f"desenho-{_slug(assunto)}-{self._carimbo()}.png"
            alvo = self._destino(f"imagens/Jarvis/{nome}", nome, "Pictures")
            if not self._preparar_saida(alvo):
                return MSG_DESENHO_FALHOU
            imagem.save(alvo, format="PNG")
        except Exception:  # noqa: BLE001 - a ferramenta nunca levanta
            logger.warning("falha ao criar desenho", exc_info=True)
            return MSG_DESENHO_FALHOU
        return (
            f"Desenho criado, senhor: Imagens/Jarvis/{nome}. É arte gerada por "
            "código aqui no computador (formas e paleta), não imagem fotorealista "
            "de IA. Se quiser outra paleta ou estilo, é só pedir."
        )

    def _desenhar(self, tema: str, paleta: str, estilo: str) -> Any:
        from PIL import Image, ImageDraw, ImageFilter

        cores = [_hex_para_rgb(c) for c, _ in _paleta_do_tema(tema, paleta)]
        fundo, principal, apoio, luz, acento = (cores + cores)[:5]
        semente = int(hashlib.sha256(_normalizar(tema).encode()).hexdigest()[:8], 16)
        rng = random.Random(semente)
        largura = altura = 1080
        imagem = Image.new("RGB", (largura, altura), fundo)
        desenho = ImageDraw.Draw(imagem, "RGBA")
        # Céu em gradiente vertical (fundo -> principal -> luz no horizonte).
        for y in range(altura):
            t = y / altura
            cor = (
                _misturar(fundo, principal, min(1.0, t * 1.6))
                if t < 0.62
                else _misturar(principal, luz, (t - 0.62) / 0.38)
            )
            desenho.line([(0, y), (largura, y)], fill=cor)
        texto = _normalizar(tema)
        geometrico = _normalizar(estilo) in ("geometrico", "abstrato", "formas")
        if geometrico:
            for _ in range(46):
                cx, cy = rng.randint(-80, largura), rng.randint(-80, altura)
                raio = rng.randint(24, 190)
                cor = rng.choice([principal, apoio, luz, acento])
                alfa = rng.randint(45, 150)
                forma = rng.randint(0, 2)
                if forma == 0:
                    desenho.ellipse([cx - raio, cy - raio, cx + raio, cy + raio], fill=(*cor, alfa))
                elif forma == 1:
                    desenho.polygon(
                        [(cx, cy - raio), (cx + raio, cy + raio), (cx - raio, cy + raio)],
                        fill=(*cor, alfa),
                    )
                else:
                    desenho.rounded_rectangle(
                        [cx - raio, cy - raio // 2, cx + raio, cy + raio // 2],
                        radius=raio // 3,
                        fill=(*cor, alfa),
                    )
            imagem = imagem.filter(ImageFilter.GaussianBlur(1.2))
            desenho = ImageDraw.Draw(imagem, "RGBA")
        # Astros e partículas.
        if any(p in texto for p in ("lua", "noite", "espaco", "galaxia", "estrela")):
            for _ in range(180):
                x, y = rng.randint(0, largura), rng.randint(0, int(altura * 0.75))
                r = rng.choice([1, 1, 2, 3])
                desenho.ellipse(
                    [x - r, y - r, x + r, y + r], fill=(*BRANCO_RGB, rng.randint(90, 255))
                )
            desenho.ellipse([760, 110, 940, 290], fill=(*luz, 255))
            desenho.ellipse([805, 85, 975, 275], fill=(*_misturar(fundo, principal, 0.35), 255))
        else:
            desenho.ellipse([690, 120, 930, 360], fill=(*acento, 70))
            desenho.ellipse([725, 155, 895, 325], fill=(*luz, 255))
        # Montanhas / colinas em camadas (profundidade por silhueta).
        for camada, (base, cor, alfa) in enumerate(
            ((620, apoio, 150), (720, principal, 205), (840, fundo, 255))
        ):
            pontos = [(0, altura)]
            x = 0
            while x < largura:
                passo = rng.randint(140, 280)
                pico = base - rng.randint(60, 230 - camada * 45)
                pontos += [(x + passo // 2, pico), (min(largura, x + passo), base)]
                x += passo
            pontos.append((largura, altura))
            desenho.polygon(pontos, fill=(*cor, alfa))
        # Elemento do tema, em silhueta simples e legível.
        silhueta = _misturar(fundo, (0, 0, 0), 0.45)
        if any(p in texto for p in ("praia", "mar", "oceano", "onda")):
            for onda in range(5):
                y = 880 + onda * 42
                desenho.arc([-120, y - 60, 420, y + 90], 0, 180, fill=(*luz, 170), width=7)
                desenho.arc([380, y - 60, 920, y + 90], 0, 180, fill=(*luz, 140), width=7)
                desenho.arc([760, y - 60, 1240, y + 90], 0, 180, fill=(*luz, 170), width=7)
        elif any(p in texto for p in ("cidade", "predio", "urbano")):
            x = 40
            while x < largura - 60:
                w = rng.randint(90, 170)
                topo = rng.randint(430, 700)
                desenho.rectangle([x, topo, x + w, altura], fill=(*silhueta, 255))
                for janela_x in range(x + 16, x + w - 16, 34):
                    for janela_y in range(topo + 24, altura - 40, 48):
                        if rng.random() < 0.55:
                            desenho.rectangle(
                                [janela_x, janela_y, janela_x + 16, janela_y + 22],
                                fill=(*acento, 235),
                            )
                x += w + rng.randint(8, 30)
        elif any(p in texto for p in ("floresta", "arvore", "mata", "jardim")):
            for _ in range(16):
                x = rng.randint(30, largura - 30)
                base_y = rng.randint(830, 1040)
                tronco = rng.randint(90, 190)
                desenho.rectangle([x - 9, base_y - tronco, x + 9, base_y], fill=(*silhueta, 255))
                for nivel in range(3):
                    largura_copa = 120 - nivel * 30
                    topo = base_y - tronco - nivel * 62
                    desenho.polygon(
                        [
                            (x - largura_copa // 2, topo),
                            (x + largura_copa // 2, topo),
                            (x, topo - 120),
                        ],
                        fill=(*_misturar(principal, silhueta, 0.35), 255),
                    )
        elif any(p in texto for p in ("robo", "tecnologia", "computador")):
            desenho.rounded_rectangle([390, 430, 690, 700], radius=70, fill=(*apoio, 255))
            desenho.rounded_rectangle([450, 700, 630, 930], radius=50, fill=(*principal, 255))
            desenho.line([(540, 430), (540, 340)], fill=(*luz, 255), width=14)
            desenho.ellipse([512, 292, 568, 348], fill=(*acento, 255))
            desenho.ellipse([455, 520, 515, 580], fill=(*luz, 255))
            desenho.ellipse([565, 520, 625, 580], fill=(*luz, 255))
            desenho.rounded_rectangle([480, 620, 600, 645], radius=12, fill=(*luz, 255))
            desenho.ellipse([505, 770, 575, 840], fill=(*acento, 255))
        elif any(p in texto for p in ("foguete", "espaco", "planeta")):
            desenho.polygon([(540, 210), (650, 560), (430, 560)], fill=(*luz, 255))
            desenho.ellipse([492, 380, 588, 476], fill=(*apoio, 255))
            desenho.polygon([(430, 560), (330, 760), (470, 680)], fill=(*acento, 255))
            desenho.polygon([(650, 560), (750, 760), (610, 680)], fill=(*acento, 255))
            desenho.polygon([(490, 580), (590, 580), (540, 830)], fill=(*acento, 220))
            desenho.ellipse([120, 760, 420, 900], fill=(*principal, 255))
            desenho.arc([60, 720, 500, 940], 15, 165, fill=(*luz, 255), width=16)
        elif any(p in texto for p in ("casa", "lar", "cabana")):
            desenho.rectangle([360, 620, 720, 940], fill=(*silhueta, 255))
            desenho.polygon([(320, 630), (760, 630), (540, 430)], fill=(*acento, 255))
            desenho.rectangle([500, 760, 580, 940], fill=(*luz, 255))
            desenho.rectangle([405, 690, 475, 760], fill=(*luz, 235))
            desenho.rectangle([605, 690, 675, 760], fill=(*luz, 235))
        # Título discreto no rodapé, dentro da margem.
        titulo = tema[:48].upper()
        fonte = self._texto_que_cabe(desenho, titulo, 900, 54)
        caixa = desenho.textbbox((0, 0), titulo, font=fonte, stroke_width=4)
        desenho.text(
            ((largura - (caixa[2] - caixa[0])) / 2, altura - 96),
            titulo,
            font=fonte,
            fill=(*BRANCO_RGB, 255),
            stroke_width=4,
            stroke_fill=(*_hex_para_rgb(TINTA), 255),
        )
        return imagem

    def paleta_para_desenho(self, tema: str) -> str:
        """Sugere uma paleta de 5 cores (hex) para desenhar um tema, com o uso de cada cor.

        Args:
            tema: assunto do desenho, ex.: "dragão", "praia", "robô".
        """
        assunto = " ".join(str(tema or "").split())
        if not assunto:
            return MSG_TEMA_VAZIO
        cores = _paleta_do_tema(assunto)
        lista = "; ".join(f"{cor} ({uso})" for cor, uso in cores)
        return (
            f"Paleta pra {assunto}, senhor: {lista}. Use a primeira como fundo, "
            "a última só no detalhe que precisa chamar o olho — um destaque por vez."
        )

    def ideia_desenho_detalhada(self, tema: str, nivel: str = "") -> str:
        """Passo a passo detalhado para desenhar um tema à mão ou no digital.

        Args:
            tema: o que desenhar, ex.: "um gato astronauta".
            nivel: opcional: "iniciante", "intermediario" ou "avancado".
        """
        assunto = " ".join(str(tema or "").split())
        if not assunto:
            return MSG_TEMA_VAZIO
        cores = "; ".join(f"{cor} ({uso})" for cor, uso in _paleta_do_tema(assunto))
        pedido = _normalizar(nivel)
        extra = (
            " Como você já tem prática, trabalhe valores (claro/escuro) antes da cor "
            "e confira a silhueta reduzindo a imagem a 10% do tamanho."
            if pedido in ("avancado", "intermediario")
            else " Sem pressa no contorno: forma grande certa vale mais que detalhe cedo."
        )
        return (
            f"Vamos desenhar {assunto}, senhor, em 7 passos. "
            "1) Miniatura: 3 rascunhos bem pequenos (2 minutos cada) e escolha o de "
            "silhueta mais clara — um ponto focal só. "
            "2) Formas grandes: monte com círculos, caixas e triângulos leves, sem "
            "apertar o lápis; confira proporções comparando alturas com o dedo na tela. "
            "3) Linha de ação e olhar: incline levemente o eixo principal e deixe o "
            "olhar/gesto apontar pro ponto focal. "
            f"4) Cores chapadas primeiro, nesta paleta: {cores}. Fundo antes do assunto. "
            "5) Luz e sombra: escolha de onde a luz vem (um canto só) e pinte a sombra "
            "com a cor do fundo escurecida, nunca preto puro. "
            "6) Detalhe só onde o olho vai: rosto/elemento principal ganha detalhe; o "
            "resto fica simples pra não competir. "
            "7) Revisão final: afaste, vire de cabeça pra baixo e reduza o tamanho — "
            "se ainda lê, está pronto; corrija só o pior problema." + extra
        )

    # ------------------------------------------------------------- imagem IA
    def gerar_imagem_ia(self, descricao: str) -> str:
        """Gera imagem com IA se houver chave do Google e modelo de imagem configurado.

        Sem modelo de imagem configurado, digo isso com honestidade e ofereço
        o desenho por código — nunca finjo que gerei.

        Args:
            descricao: o que a imagem deve mostrar, ex.: "um robô tomando café".
        """
        pedido = " ".join(str(descricao or "").split())
        if not pedido:
            return MSG_TEMA_VAZIO
        modelo = str(
            getattr(self._settings, "modelo_imagem", "")
            or getattr(self._settings, "image_model", "")
            or ""
        ).strip()
        chave = str(getattr(self._settings, "api_key", "") or "").strip()
        if not modelo or (not chave and self._fabrica_gemini is None):
            return MSG_SEM_MODELO_IMAGEM
        try:
            if self._fabrica_gemini is not None:
                cliente = self._fabrica_gemini()
            else:
                from google import genai
                from google.genai import types

                cliente = genai.Client(
                    api_key=chave,
                    http_options=types.HttpOptions(
                        timeout=60_000,
                        retry_options=types.HttpRetryOptions(attempts=1),
                    ),
                )
            try:
                from google.genai import types as genai_types

                config: Any = genai_types.GenerateContentConfig(response_modalities=["IMAGE"])
            except Exception:  # noqa: BLE001 - cliente injetado aceita dict
                config = {"response_modalities": ["IMAGE"]}
            resposta = cliente.models.generate_content(model=modelo, contents=pedido, config=config)
            dados, mime = self._extrair_imagem_resposta(resposta)
            if not dados:
                return MSG_IMAGEM_IA_FALHOU
            extensao = ".jpg" if "jpeg" in mime or "jpg" in mime else ".png"
            nome = f"imagem-ia-{_slug(pedido)}-{self._carimbo()}{extensao}"
            alvo = self._destino(f"imagens/Jarvis/{nome}", nome, "Pictures")
            if not self._preparar_saida(alvo):
                return MSG_IMAGEM_IA_FALHOU
            alvo.write_bytes(dados)
        except Exception:  # noqa: BLE001 - a ferramenta nunca levanta
            logger.warning("falha ao gerar imagem de IA", exc_info=True)
            return MSG_IMAGEM_IA_FALHOU
        return f"Imagem gerada com IA, senhor: Imagens/Jarvis/{nome}."

    @staticmethod
    def _extrair_imagem_resposta(resposta: Any) -> tuple[bytes, str]:
        partes: list[Any] = list(getattr(resposta, "parts", None) or [])
        for candidato in getattr(resposta, "candidates", None) or []:
            conteudo = getattr(candidato, "content", None)
            partes.extend(getattr(conteudo, "parts", None) or [])
        for parte in partes:
            inline = getattr(parte, "inline_data", None)
            dados = getattr(inline, "data", None) if inline is not None else None
            if isinstance(dados, bytes) and dados:
                return dados, str(getattr(inline, "mime_type", "") or "")
        return b"", ""

    # ------------------------------------------------------------- editar imagem
    def editar_imagem(
        self,
        caminho: str,
        filtro: str = "",
        girar: float = 0,
        largura: int = 0,
        altura: int = 0,
        texto: str = "",
        capa: bool = False,
        titulo: str = "",
    ) -> str:
        """Edita uma imagem e salva uma cópia nova em Imagens/Jarvis (original intacto).

        Args:
            caminho: onde a imagem está, ex.: "imagens/foto.jpg".
            filtro: "vivo", "preto_e_branco", "sepia" ou "blur" (vazio = nenhum).
            girar: graus para girar (ex.: 90, -90, 180).
            largura: nova largura em pixels (0 = manter; com altura 0, proporcional).
            altura: nova altura em pixels (0 = manter; com largura 0, proporcional).
            texto: frase para escrever na parte de baixo da imagem.
            capa: True monta capa vertical 1080x1920 com título grande.
            titulo: título da capa (até 3 palavras lê melhor; uso as 3 primeiras).
        """
        arquivo = self._entrada(caminho, EXT_IMAGEM, MSG_EXT_IMAGEM, MSG_QUAL_IMAGEM)
        if isinstance(arquivo, str):
            return arquivo
        pedido_filtro = _normalizar(filtro).replace(" ", "_")
        if pedido_filtro and pedido_filtro not in (
            "vivo",
            "preto_e_branco",
            "pb",
            "sepia",
            "blur",
            "desfoque",
        ):
            return MSG_FILTRO
        try:
            from PIL import Image, ImageEnhance, ImageFilter, ImageOps

            if arquivo.stat().st_size > IMAGEM_MAX_BYTES:
                return MSG_GRANDE
            with Image.open(arquivo) as original:
                if original.width * original.height > IMAGEM_MAX_PIXELS:
                    return MSG_GRANDE
                imagem = ImageOps.exif_transpose(original).convert("RGB")
            if pedido_filtro == "vivo":
                imagem = ImageEnhance.Color(imagem).enhance(1.25)
                imagem = ImageEnhance.Contrast(imagem).enhance(1.08)
                imagem = ImageEnhance.Sharpness(imagem).enhance(1.3)
            elif pedido_filtro in ("preto_e_branco", "pb"):
                imagem = ImageOps.grayscale(imagem).convert("RGB")
                imagem = ImageEnhance.Contrast(imagem).enhance(1.1)
            elif pedido_filtro == "sepia":
                cinza = ImageOps.grayscale(imagem)
                imagem = ImageOps.colorize(cinza, black="#2B1A0E", white="#F5E0C0")
            elif pedido_filtro in ("blur", "desfoque"):
                imagem = imagem.filter(ImageFilter.GaussianBlur(6))
            try:
                graus = float(girar or 0)
            except (TypeError, ValueError):
                graus = 0.0
            if graus % 360:
                imagem = imagem.rotate(-graus, expand=True, fillcolor=(0, 0, 0))
            nova_largura = self._inteiro(largura)
            nova_altura = self._inteiro(altura)
            if nova_largura or nova_altura:
                if nova_largura and not nova_altura:
                    nova_altura = max(1, round(imagem.height * nova_largura / imagem.width))
                elif nova_altura and not nova_largura:
                    nova_largura = max(1, round(imagem.width * nova_altura / imagem.height))
                nova_largura = min(8000, max(16, nova_largura))
                nova_altura = min(8000, max(16, nova_altura))
                imagem = imagem.resize((nova_largura, nova_altura), Image.LANCZOS)
            aviso_capa = ""
            if capa:
                imagem, aviso_capa = self._montar_capa(imagem, titulo or texto)
            elif str(texto or "").strip():
                imagem = self._escrever_na_imagem(imagem, str(texto).strip())
            nome = f"{_slug(arquivo.stem)}-editada-{self._carimbo()}.png"
            alvo = self._destino(f"imagens/Jarvis/{nome}", nome, "Pictures")
            if not self._preparar_saida(alvo):
                return MSG_EDITAR_FALHOU
            imagem.save(alvo, format="PNG")
            extra = ""
            if capa:
                mini = imagem.resize((120, 213), Image.LANCZOS)
                nome_mini = nome.replace(".png", "-120px.png")
                alvo_mini = self._destino(f"imagens/Jarvis/{nome_mini}", nome_mini, "Pictures")
                if self._preparar_saida(alvo_mini):
                    mini.save(alvo_mini, format="PNG")
                    extra = f" Também salvei o teste de 120 px ({nome_mini}) pra conferir na grade."
        except Exception:  # noqa: BLE001 - a ferramenta nunca levanta
            logger.warning("falha ao editar imagem", exc_info=True)
            return MSG_EDITAR_FALHOU
        return (
            f"Imagem editada, senhor: Imagens/Jarvis/{nome} "
            f"({imagem.width}x{imagem.height}). O original ficou intacto.{aviso_capa}{extra}"
        )

    @staticmethod
    def _inteiro(valor: object) -> int:
        try:
            numero = int(float(str(valor).replace(",", ".")))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return 0
        return numero if numero > 0 else 0

    def _escrever_na_imagem(self, imagem: Any, texto: str) -> Any:
        from PIL import ImageDraw

        desenho = ImageDraw.Draw(imagem, "RGBA")
        tamanho = max(28, imagem.width // 14)
        fonte = self._texto_que_cabe(desenho, texto.upper(), int(imagem.width * 0.88), tamanho)
        caixa = desenho.textbbox((0, 0), texto.upper(), font=fonte, stroke_width=5)
        largura_texto = caixa[2] - caixa[0]
        altura_texto = caixa[3] - caixa[1]
        y = imagem.height - altura_texto - max(24, imagem.height // 24)
        desenho.rounded_rectangle(
            [
                (imagem.width - largura_texto) / 2 - 28,
                y - 18,
                (imagem.width + largura_texto) / 2 + 28,
                y + altura_texto + 22,
            ],
            radius=24,
            fill=(*_hex_para_rgb(TINTA), 190),
        )
        desenho.text(
            ((imagem.width - largura_texto) / 2, y),
            texto.upper(),
            font=fonte,
            fill=(*BRANCO_RGB, 255),
            stroke_width=3,
            stroke_fill=(*_hex_para_rgb(TINTA), 255),
        )
        return imagem

    def _montar_capa(self, imagem: Any, titulo: str) -> tuple[Any, str]:
        """Capa vertical: rosto/foto como ponto focal + até 3 palavras grandes,
        palavra-chave em amarelo sobre faixa escura; legível em 120 px."""
        from PIL import Image, ImageDraw, ImageEnhance

        alvo_largura, alvo_altura = 1080, 1920
        escala = max(alvo_largura / imagem.width, alvo_altura / imagem.height)
        redimensionada = imagem.resize(
            (round(imagem.width * escala), round(imagem.height * escala)), Image.LANCZOS
        )
        esquerda = (redimensionada.width - alvo_largura) // 2
        topo = max(0, (redimensionada.height - alvo_altura) // 3)
        capa = redimensionada.crop((esquerda, topo, esquerda + alvo_largura, topo + alvo_altura))
        capa = ImageEnhance.Color(capa).enhance(1.12)
        capa = ImageEnhance.Contrast(capa).enhance(1.06)
        palavras = " ".join(str(titulo or "").split()).upper().split()
        aviso = ""
        if len(palavras) > 3:
            aviso = " Usei só as 3 primeiras palavras do título, que é o que lê na grade."
            palavras = palavras[:3]
        if not palavras:
            palavras = ["NOVO", "VÍDEO"]
        desenho = ImageDraw.Draw(capa, "RGBA")
        # Faixa escura embaixo (gradiente) pra o título ler sobre qualquer foto.
        for y in range(1180, alvo_altura):
            alfa = int(215 * (y - 1180) / (alvo_altura - 1180))
            desenho.line([(0, y), (alvo_largura, y)], fill=(*_hex_para_rgb(TINTA), alfa))
        linhas = palavras if len(palavras) <= 3 else [" ".join(palavras[:2]), palavras[2]]
        y = 1330
        for indice, linha in enumerate(linhas):
            fonte = self._texto_que_cabe(desenho, linha, 920, 190)
            caixa = desenho.textbbox((0, 0), linha, font=fonte, stroke_width=10)
            largura_texto = caixa[2] - caixa[0]
            altura_texto = caixa[3] - caixa[1]
            cor = _hex_para_rgb(AMARELO) if indice == len(linhas) - 1 else BRANCO_RGB
            desenho.text(
                ((alvo_largura - largura_texto) / 2, y),
                linha,
                font=fonte,
                fill=(*cor, 255),
                stroke_width=10,
                stroke_fill=(*_hex_para_rgb(TINTA), 255),
            )
            y += altura_texto + 36
        return capa, aviso

    # ------------------------------------------------- briefing / storyboard
    def briefing_edicao_video(self, respostas: str = "") -> str:
        """Quiz de briefing antes de editar: perguntas com opções, uma por vez.

        Sem respostas, devolvo o quiz inteiro pra conduzir pergunta a pergunta
        (a opção marcada como recomendada é o preset padrão). Com as respostas
        (ex.: "objetivo: crescer o canal; legenda: marca-texto; capa: sim"),
        aplico o preset no que faltar, salvo a ficha em Documentos/Jarvis e
        devolvo a confirmação pra aprovar antes de renderizar. Dizer "você
        escolhe" pula o quiz e aplica o preset inteiro.

        Args:
            respostas: respostas do quiz em texto livre; vazio = mostrar o quiz.
        """
        texto = " ".join(str(respostas or "").split())
        if not texto:
            linhas = [
                "Quiz rapidinho antes de editar, senhor — uma pergunta por vez, "
                "é só responder com a opção (a recomendada é o padrão aprovado):"
            ]
            for numero, item in enumerate(PERGUNTAS_BRIEFING, start=1):
                opcoes = " | ".join(item["opcoes"])
                linhas.append(f"{numero}) {item['pergunta']} Opções: {opcoes}.")
                if item.get("aviso"):
                    linhas.append(f"Aviso honesto: {item['aviso']}")
            linhas.append(
                "Se preferir, diga 'você escolhe' que eu aplico o preset nível "
                "referência inteiro. Depois eu confirmo o resumo e a estimativa "
                "antes de renderizar — nada de promessa de views, é ferramenta "
                "pra editar melhor."
            )
            return " ".join(linhas)
        ficha = dict(PRESET_REFERENCIA)
        if _normalizar(texto) not in ("voce escolhe", "voce escolhe tudo", "faz do seu jeito"):
            for trecho in re.split(r"[;\n]", texto):
                if ":" not in trecho:
                    continue
                chave, valor = trecho.split(":", 1)
                chave_limpa = _normalizar(chave).replace(" ", "_")
                valor_limpo = valor.strip()
                if chave_limpa in ficha and valor_limpo:
                    ficha[chave_limpa] = valor_limpo
        nome = f"briefing-edicao-{self._carimbo()}.md"
        conteudo = (
            "# Ficha de briefing da edição\n\n"
            + "\n".join(f"- **{item['id']}**: {ficha[item['id']]}" for item in PERGUNTAS_BRIEFING)
            + (
                "\n\nPreset aplicado no que não foi respondido. Escolha deste vídeo "
                "não vira regra permanente sem o senhor dizer 'sempre assim'.\n"
            )
        )
        salvo = self._salvar_texto(f"documentos/Jarvis/{nome}", nome, "Documents", conteudo)
        resumo = "; ".join(f"{item['id']}: {ficha[item['id']]}" for item in PERGUNTAS_BRIEFING)
        onde = f" Ficha salva em Documentos/Jarvis/{nome}." if salvo else ""
        return (
            f"Fechado assim, senhor: {resumo}.{onde} Posso editar assim, ou quer "
            "mudar uma coisa? A estimativa de término eu digo com a duração do "
            "bruto na mão, sem chutar."
        )

    def _beats(self, tema: str, duracao: float, cta: str) -> list[tuple[str, str, str, str]]:
        """Beat map: (tempo, fala, visual, elemento/SFX) com gancho, re-gancho e CTA."""
        total = max(3.0, float(duracao or 30))
        palavra = " ".join(str(cta or "").split()).upper() or "PALAVRA"
        assunto = tema or "o assunto do vídeo"
        gancho_fim = min(3.0, total * 0.15)
        pagamento = min(total - 1.0, max(total * 0.68 + 0.5, total - 3.0))
        marcos = [
            (0.0, gancho_fim),
            (gancho_fim, total * 0.32),
            (total * 0.32, total * 0.54),
            (total * 0.54, total * 0.68),
            (total * 0.68, pagamento),
            (pagamento, total),
        ]
        textos = [
            (
                f"Gancho: promessa/pergunta sobre {assunto}, loop aberto",
                "Frame 1 forte: rosto/resultado + texto do gancho já na tela",
                "Palavra gigante atrás da cabeça ou no topo; pop baixinho",
            ),
            (
                "Problema/erro comum, mostrado de verdade",
                "Rosto com punch-in leve; ícone preso na palavra citada",
                "Selo ou ícone entra na palavra; música quase zero sob a voz",
            ),
            (
                "Desenvolvimento em beats curtos, 1 ideia por beat",
                "Mudança visual a cada 1,5 a 2,5 s: corte, gráfico, B-roll",
                "Legenda marca-texto palavra a palavra; whoosh só em transição",
            ),
            (
                "Re-gancho: 'mas tem um detalhe que muda tudo'",
                "Silêncio curto de 150 a 300 ms antes da revelação",
                "Contador ou palavra-herói; riser baixinho",
            ),
            (
                "Pagamento do loop: resposta/resultado provado em câmera",
                "Resultado na tela; antes/depois se for honesto",
                "Ding no acerto; música sobe onde não há voz",
            ),
            (
                f"CTA único falado e escrito: Comenta {palavra}",
                "Palavra do CTA em caixa amarela, dentro da zona segura",
                "Pop + ding; final emenda no começo se der",
            ),
        ]
        beats = []
        for (inicio, fim), (fala, visual, elemento) in zip(marcos, textos, strict=True):
            beats.append((f"{_fmt_tempo(inicio)} a {_fmt_tempo(fim)}", fala, visual, elemento))
        return beats

    def storyboard_video(self, tema: str = "", duracao_segundos: float = 30, cta: str = "") -> str:
        """Monta o storyboard (beat map) antes do render e salva em Documentos/Jarvis.

        Args:
            tema: assunto do vídeo, ex.: "erro comum em Python".
            duracao_segundos: duração alvo (padrão 30).
            cta: palavra do CTA final, ex.: "PYTHON" (vazio usa PALAVRA).
        """
        assunto = " ".join(str(tema or "").split()) or "o assunto do vídeo"
        try:
            duracao = float(duracao_segundos or 30)
        except (TypeError, ValueError):
            duracao = 30.0
        beats = self._beats(assunto, duracao, cta)
        linhas = [
            f"# Storyboard — {assunto} (duração alvo: {_fmt_numero(duracao, 0)} s)",
            "",
            "| # | Tempo | Fala | Visual | Legenda/elemento/SFX |",
            "|---|---|---|---|---|",
        ]
        for numero, (tempo, fala, visual, elemento) in enumerate(beats, start=1):
            linhas.append(f"| {numero} | {tempo} | {fala} | {visual} | {elemento} |")
        linhas += [
            "",
            "Regras do storyboard: gancho em até 3 s com texto desde o frame 1; "
            "mudança visual a cada 1,5 a 2,5 s sem metrônomo; legenda marca-texto "
            "centro em y=1380 e nada abaixo de y=1560 (1080x1920); elemento entra "
            "na palavra falada e sai quando o assunto muda; um CTA só, falado e "
            "escrito; fato só com prova em câmera (sem número inventado).",
            "Storyboard aprovado antes do render caro; auditoria de frames depois.",
        ]
        nome = f"storyboard-{_slug(assunto)}-{self._carimbo()}.md"
        salvo = self._salvar_texto(
            f"documentos/Jarvis/{nome}", nome, "Documents", "\n".join(linhas) + "\n"
        )
        resumo = "; ".join(f"{tempo}: {fala}" for tempo, fala, _, _ in beats)
        onde = f" Salvei em Documentos/Jarvis/{nome}." if salvo else ""
        return f"Storyboard de {assunto}, senhor: {resumo}.{onde} Aprova assim ou mudo um beat?"

    def variantes_gancho(self, tema: str, palavra_chave: str = "") -> str:
        """Três variantes de gancho pro mesmo vídeo, pra testar sem reeditar o resto.

        Args:
            tema: assunto do vídeo.
            palavra_chave: número ou palavra forte do gancho, ex.: "3 ajustes".
        """
        assunto = " ".join(str(tema or "").split())
        if not assunto:
            return MSG_TEMA_VAZIO
        chave = " ".join(str(palavra_chave or "").split()).upper() or assunto.upper()[:24]
        conteudo = (
            f"# Variantes de gancho — {assunto}\n\n"
            f"## A) Antes/depois (slider)\n"
            f'- Frame 1: resultado/"depois" já na tela, slider varre pro "antes".\n'
            f'- Fala: "Olha a diferença em {assunto} — e o ajuste é um só."\n'
            "- Honestidade: mesmo enquadramento nos dois lados, ou declarar o corte.\n\n"
            f"## B) Número tela cheia contando\n"
            f'- Frame 1: "{chave}" gigante contando até o valor real, cor de destaque.\n'
            "- Fala: o número só entra se for contável no vídeo (nada inventado).\n"
            "- Legenda marca-texto continua por cima; contador dura ~1,1 s.\n\n"
            f"## C) Palavra riscada e trocada atrás da cabeça\n"
            f"- Frame 1: palavra do erro atrás da cabeça, risco desenhado, troca pela certa.\n"
            "- Exige recorte limpo (onnxruntime + modelo leve u2netp); se a borda "
            "reprovar, plano B é o mesmo texto cinético no topo, sem fingir o efeito.\n"
            "- Texto mais largo que a cabeça, senão some atrás do rosto.\n\n"
            "Teste barato: renderizar só os 3 primeiros segundos de cada variante "
            "e escolher pelo teste do mudo (entendeu assunto + por que ficar?).\n"
        )
        nome = f"ganchos-{_slug(assunto)}-{self._carimbo()}.md"
        salvo = self._salvar_texto(f"documentos/Jarvis/{nome}", nome, "Documents", conteudo)
        onde = f" Detalhe salvo em Documentos/Jarvis/{nome}." if salvo else ""
        return (
            f"Três ganchos pra {assunto}, senhor: A) antes/depois com slider e o "
            f"resultado já no frame 1; B) número tela cheia contando ({chave}), só "
            "se o número for real e contável; C) palavra riscada e trocada atrás "
            "da cabeça, com plano B de texto no topo se o recorte não ficar limpo."
            f"{onde} Qual o senhor quer testar primeiro?"
        )

    def plano_edicao_video(
        self, tema: str = "", duracao_segundos: float = 30, formato: str = "vertical", cta: str = ""
    ) -> str:
        """Plano completo de edição (briefing + storyboard + pipeline) salvo em .md.

        Args:
            tema: assunto/objetivo do vídeo.
            duracao_segundos: duração alvo (padrão 30).
            formato: "vertical" (1080x1920) ou "horizontal" (1920x1080).
            cta: palavra do CTA final, ex.: "PYTHON".
        """
        assunto = " ".join(str(tema or "").split()) or "vídeo novo"
        try:
            duracao = float(duracao_segundos or 30)
        except (TypeError, ValueError):
            duracao = 30.0
        horizontal = _normalizar(formato) in ("horizontal", "16:9", "youtube")
        resolucao = "1920x1080" if horizontal else "1080x1920"
        beats = self._beats(assunto, duracao, cta)
        linhas = [
            f"# Plano de edição — {assunto}",
            "",
            f"Formato: {resolucao}, 30 fps, arquivo leve com faststart. "
            f"Duração alvo: {_fmt_numero(duracao, 0)} s.",
            "",
            "## 1) Briefing (quiz antes de editar)",
            "",
        ]
        for item in PERGUNTAS_BRIEFING:
            linhas.append(
                f"- {item['pergunta']} Recomendado: {item['opcoes'][0]} "
                f"(preset: {PRESET_REFERENCIA[item['id']]})"
            )
        linhas += [
            "",
            "## 2) Storyboard (aprovar antes do render)",
            "",
            "| # | Tempo | Fala | Visual | Elemento/SFX |",
            "|---|---|---|---|---|",
        ]
        for numero, (tempo, fala, visual, elemento) in enumerate(beats, start=1):
            linhas.append(f"| {numero} | {tempo} | {fala} | {visual} | {elemento} |")
        linhas += [
            "",
            "## 3) Pipeline de edição",
            "",
            "1. Medir o bruto (ffprobe): resolução, fps, cor (HDR HLG/PQ ou SDR), "
            "áudio. Medir, não chutar.",
            "2. Transcrever palavra a palavra (faster-whisper local, grátis) e "
            "revisar nomes/números em pt-BR antes de renderizar.",
            "3. Melhores takes e pausa apertada sem cortar no meio da fala; "
            "respiro natural fica (0,12 a 0,25 s), sobra morta sai.",
            "4. Legenda marca-texto: bloco de 2 a 4 palavras por sentido, palavra "
            "falada em caixa amarela #FFC400, centro y=1380, nada abaixo de y=1560.",
            "5. Motion preso na palavra: elemento entra quando é citado, 100 a "
            "250 ms com overshoot leve, mudança visual a cada 1,5 a 2,5 s, "
            "1 herói + 1 apoio por quadro, sem neon.",
            "6. Gancho: texto gigante atrás da cabeça se o recorte ficar limpo "
            "(onnxruntime + u2netp, máscara conferida); senão texto no topo.",
            "7. Voz: denoise leve, EQ de presença, de-esser, compressão suave; "
            "mix final -14 LUFS com loudnorm em 2 passadas, TP até -1,5.",
            "8. Música livre/gerada (nunca biblioteca com direitos autorais): "
            "ducking sidechain, quase zero sob a voz, volume bom sem voz; "
            "licença de cada trilha registrada.",
            "9. Cor viva natural: HDR HLG/PQ convertido pra SDR BT.709 com "
            "zscale + tonemap hable desat=0 (senão lava/cinza); grade leve, "
            "pele com cor de pele, saída etiquetada bt709/tv.",
            "10. Capa: rosto + até 3 palavras, palavra-chave em amarelo, teste "
            "reduzindo a 120 px de largura; mesma promessa do gancho.",
            "",
            "## 4) Revisão final (antes de entregar)",
            "",
            "- Assistir mudo: gancho e legenda contam a história?",
            "- Ouvir só o áudio: voz natural, música sob a voz quase zero, sem clique?",
            "- Assistir completo no celular: ritmo, loop pago, CTA único, sem travar?",
            "- Auditoria de frames/folha de contato + números do arquivo final "
            "(resolução, duração, LUFS, TP, peso, faststart).",
            "- Limite honesto dito na entrega, com alternativa — sem promessa de views.",
        ]
        nome = f"plano-edicao-{_slug(assunto)}-{self._carimbo()}.md"
        salvo = self._salvar_texto(
            f"documentos/Jarvis/{nome}", nome, "Documents", "\n".join(linhas) + "\n"
        )
        onde = f" Salvei o plano completo em Documentos/Jarvis/{nome}." if salvo else ""
        return (
            f"Plano de edição de {assunto}, senhor ({resolucao}, "
            f"{_fmt_numero(duracao, 0)} s): quiz de briefing primeiro, storyboard "
            "aprovado antes do render, legenda marca-texto palavra a palavra, "
            "motion preso na fala, voz em -14 LUFS, música livre baixinha sob a "
            "voz, cor viva com HDR convertido sem lavar, capa rosto + até 3 "
            f"palavras testada em 120 px e revisão mudo/áudio/completo.{onde}"
        )

    # ------------------------------------------------------------- legenda
    def gerar_legenda_video(
        self, caminho_video: str = "", texto: str = "", duracao_segundos: float = 0
    ) -> str:
        """Gera legenda .ass marca-texto palavra a palavra (+ .srt) em Vídeos/Jarvis.

        Com ``texto`` e duração, distribuo as palavras no tempo. Com
        ``caminho_video``, transcrevo local com faster-whisper se ele estiver
        instalado; sem ele, entrego o modelo manual e explico a instalação
        gratuita — não baixo nada sozinho.

        Args:
            caminho_video: vídeo pra transcrever, ex.: "videos/video.mp4".
            texto: texto falado, se já souber a transcrição.
            duracao_segundos: duração da fala (0 = estimar por 2,5 palavras/s).
        """
        fala = " ".join(str(texto or "").split())
        if fala:
            try:
                duracao = float(duracao_segundos or 0)
            except (TypeError, ValueError):
                duracao = 0.0
            palavras = self._palavras_do_texto(fala, duracao)
            return self._salvar_legenda(palavras, "texto")
        if str(caminho_video or "").strip():
            arquivo = self._entrada(caminho_video, EXT_VIDEO, MSG_EXT_VIDEO, MSG_QUAL_VIDEO)
            if isinstance(arquivo, str):
                return arquivo
            palavras = self._transcrever(arquivo)
            if palavras:
                return self._salvar_legenda(palavras, _slug(arquivo.stem))
            modelo = self._palavras_do_texto(
                "Escreva aqui a primeira frase. Depois a segunda frase.", 6.0
            )
            salvo = self._salvar_legenda(
                modelo, f"{_slug(arquivo.stem)}-modelo", apenas_arquivos=True
            )
            return (
                "Senhor, a transcrição automática usa o faster-whisper local "
                "(grátis), que não está instalado aqui, e eu não baixo nada "
                "sozinho. Pra instalar: 'pip install faster-whisper' no Python "
                "do computador. Enquanto isso, " + salvo + " É só trocar o texto "
                "do modelo pelos tempos reais, ou me passar o texto falado que "
                "eu gero a legenda na hora."
            )
        return MSG_TEXTO_LEGENDA_VAZIO

    @staticmethod
    def _palavras_do_texto(texto: str, duracao: float) -> list[dict[str, Any]]:
        tokens = texto.split()
        total = duracao if duracao > 0 else max(2.0, len(tokens) / 2.5)
        passo = total / max(1, len(tokens))
        return [
            {"w": token, "s": round(i * passo, 3), "e": round((i + 1) * passo, 3)}
            for i, token in enumerate(tokens)
        ]

    def _salvar_legenda(
        self, palavras: list[dict[str, Any]], rotulo: str, apenas_arquivos: bool = False
    ) -> str:
        carimbo = self._carimbo()
        nome_ass = f"legenda-{rotulo}-{carimbo}.ass"
        nome_srt = f"legenda-{rotulo}-{carimbo}.srt"
        salvo_ass = self._salvar_texto(
            f"videos/Jarvis/{nome_ass}", nome_ass, "Videos", gerar_ass(palavras)
        )
        salvo_srt = self._salvar_texto(
            f"videos/Jarvis/{nome_srt}", nome_srt, "Videos", gerar_srt(palavras)
        )
        if not salvo_ass and not salvo_srt:
            return MSG_EDITAR_FALHOU
        arquivos = f"Vídeos/Jarvis/{nome_ass} e Vídeos/Jarvis/{nome_srt}"
        if apenas_arquivos:
            return f"salvei um modelo de legenda em {arquivos}."
        return (
            f"Legenda pronta, senhor: {arquivos}. Marca-texto palavra a palavra, "
            "bloco de 2 a 4 palavras, centro em y=1380 e nada abaixo de y=1560. "
            "Confira nomes e números antes de queimar no vídeo."
        )

    def _transcrever(self, arquivo: Path) -> list[dict[str, Any]] | None:
        """Palavras com tempo via transcritor injetado ou faster-whisper local."""
        if self._transcritor is not None:
            try:
                resultado = self._transcritor(arquivo)
            except Exception:  # noqa: BLE001 - vira modelo manual honesto
                logger.warning("transcritor falhou", exc_info=True)
                return None
            return self._normalizar_palavras(resultado)
        if importlib.util.find_spec("faster_whisper") is None:
            return None
        ffmpeg = self._binario("ffmpeg")
        if not ffmpeg:
            return None
        import tempfile

        try:
            with tempfile.TemporaryDirectory(prefix="jarvis-legenda-") as pasta:
                wav = Path(pasta) / "audio-16k.wav"
                resultado = self._rodar(
                    [
                        ffmpeg,
                        "-v",
                        "error",
                        "-y",
                        "-i",
                        str(arquivo),
                        "-vn",
                        "-ac",
                        "1",
                        "-ar",
                        "16000",
                        str(wav),
                    ],
                    timeout=600,
                )
                if resultado is None or resultado.returncode != 0 or not wav.is_file():
                    return None
                from faster_whisper import WhisperModel

                modelo = WhisperModel("small", device="cpu", compute_type="int8")
                segmentos, _info = modelo.transcribe(
                    str(wav),
                    language="pt",
                    word_timestamps=True,
                    vad_filter=True,
                )
                palavras = [
                    {"w": palavra.word.strip(), "s": float(palavra.start), "e": float(palavra.end)}
                    for segmento in segmentos
                    for palavra in (segmento.words or [])
                    if palavra.word.strip()
                ]
                return palavras or None
        except Exception:  # noqa: BLE001 - vira modelo manual honesto
            logger.warning("transcricao local falhou", exc_info=True)
            return None

    @staticmethod
    def _normalizar_palavras(resultado: Any) -> list[dict[str, Any]] | None:
        palavras: list[dict[str, Any]] = []
        for item in resultado or []:
            try:
                if isinstance(item, dict):
                    texto = str(item.get("w") or item.get("word") or "").strip()
                    inicio, fim = float(item["s"]), float(item["e"])
                else:
                    texto, inicio, fim = str(item[0]).strip(), float(item[1]), float(item[2])
            except (KeyError, IndexError, TypeError, ValueError):
                continue
            if texto and fim > inicio:
                palavras.append({"w": texto, "s": inicio, "e": fim})
        return palavras or None

    # ------------------------------------------------------------- ffmpeg
    def _binario(self, nome: str) -> str | None:
        localizar = self._which or shutil.which
        try:
            caminho = localizar(nome)
        except Exception:  # noqa: BLE001 - sem binário vira frase honesta
            return None
        return str(caminho) if caminho else None

    def _rodar(
        self, comando: list[str], timeout: int = 1800, cwd: Path | None = None
    ) -> Any | None:
        executar = self._runner or subprocess.run
        try:
            return executar(
                comando,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
                cwd=str(cwd) if cwd else None,
            )
        except Exception:  # noqa: BLE001 - ffmpeg ausente/erro vira frase simples
            logger.warning("comando de video falhou: %s", comando[0], exc_info=True)
            return None

    def _probe(self, arquivo: Path) -> dict[str, Any] | None:
        ffprobe = self._binario("ffprobe")
        if not ffprobe:
            return None
        resultado = self._rodar(
            [ffprobe, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(arquivo)],
            timeout=120,
        )
        if resultado is None or resultado.returncode != 0:
            return None
        try:
            dados = json.loads(resultado.stdout or "{}")
        except (TypeError, ValueError):
            return None
        return dados if isinstance(dados, dict) else None

    @staticmethod
    def _resumo_probe(dados: dict[str, Any] | None) -> dict[str, Any]:
        resumo: dict[str, Any] = {"tem_audio": False, "transfer": "", "duracao": 0.0}
        if not dados:
            return resumo
        formato = dados.get("format") or {}
        try:
            resumo["duracao"] = float(formato.get("duration") or 0)
        except (TypeError, ValueError):
            pass
        for fluxo in dados.get("streams") or []:
            if fluxo.get("codec_type") == "audio":
                resumo["tem_audio"] = True
                resumo["audio_codec"] = fluxo.get("codec_name", "")
            elif fluxo.get("codec_type") == "video" and "largura" not in resumo:
                resumo["largura"] = fluxo.get("width")
                resumo["altura"] = fluxo.get("height")
                resumo["video_codec"] = fluxo.get("codec_name", "")
                resumo["transfer"] = str(fluxo.get("color_transfer") or "")
                resumo["primaries"] = str(fluxo.get("color_primaries") or "")
                taxa = str(fluxo.get("avg_frame_rate") or "0/1")
                try:
                    num, den = taxa.split("/")
                    resumo["fps"] = float(num) / float(den) if float(den) else 0.0
                except (ValueError, ZeroDivisionError):
                    resumo["fps"] = 0.0
                if not resumo["duracao"]:
                    try:
                        resumo["duracao"] = float(fluxo.get("duration") or 0)
                    except (TypeError, ValueError):
                        pass
        return resumo

    def info_video(self, caminho: str) -> str:
        """Mostra duração, resolução, fps, codecs e cor de um vídeo (via ffprobe).

        Args:
            caminho: onde o vídeo está, ex.: "videos/video.mp4".
        """
        arquivo = self._entrada(caminho, EXT_VIDEO, MSG_EXT_VIDEO, MSG_QUAL_VIDEO)
        if isinstance(arquivo, str):
            return arquivo
        if not self._binario("ffprobe"):
            return MSG_SEM_FFMPEG
        resumo = self._resumo_probe(self._probe(arquivo))
        if not resumo.get("largura"):
            return "Senhor, não consegui ler as informações desse vídeo. Confira o arquivo."
        try:
            tamanho_mb = arquivo.stat().st_size / (1024 * 1024)
        except OSError:
            tamanho_mb = 0.0
        cor = resumo.get("transfer") or "sem etiqueta"
        hdr = (
            " (HDR: precisa converter pra SDR pra não lavar)"
            if cor in ("arib-std-b67", "smpte2084")
            else ""
        )
        audio = (
            f"áudio {resumo.get('audio_codec') or 'presente'}"
            if resumo["tem_audio"]
            else "sem áudio"
        )
        return (
            f"Vídeo {arquivo.name}, senhor: {_fmt_tempo(resumo['duracao'])} de duração, "
            f"{resumo['largura']}x{resumo['altura']}, {_fmt_numero(resumo.get('fps', 0), 0)} fps, "
            f"vídeo {resumo.get('video_codec') or '?'}, {audio}, cor {cor}{hdr}, "
            f"{_fmt_numero(tamanho_mb)} MB."
        )

    def _saida_video(self, rotulo: str) -> Path | None:
        nome = f"{rotulo}-{self._carimbo()}.mp4"
        alvo = self._destino(f"videos/Jarvis/{nome}", nome, "Videos")
        return alvo if self._preparar_saida(alvo) else None

    def editar_video(
        self,
        caminho: str,
        inicio: str = "",
        fim: str = "",
        vertical: bool = False,
        normalizar_audio: bool = False,
        capa: bool = False,
        segundo_capa: float = 1.0,
    ) -> str:
        """Edição rápida com FFmpeg: cortar trecho, vertical 9:16, áudio -14 LUFS, capa.

        Sem FFmpeg instalado, explico como instalar grátis — não baixo nada.
        Pra edição completa (legenda, cor HDR, ducking, auditoria), use
        editar_video_profissional.

        Args:
            caminho: onde o vídeo está, ex.: "videos/video.mp4".
            inicio: começo do corte em segundos ou "1:30" (vazio = do início).
            fim: fim do corte em segundos ou "1:30" (vazio = até o fim).
            vertical: True enquadra em 1080x1920 (9:16).
            normalizar_audio: True deixa o volume em -14 LUFS.
            capa: True também gera a capa de um frame (+ teste 120 px).
            segundo_capa: segundo do frame da capa.
        """
        arquivo = self._entrada(caminho, EXT_VIDEO, MSG_EXT_VIDEO, MSG_QUAL_VIDEO)
        if isinstance(arquivo, str):
            return arquivo
        ffmpeg = self._binario("ffmpeg")
        if not ffmpeg:
            return MSG_SEM_FFMPEG
        comeco = _tempo_segundos(inicio) if str(inicio or "").strip() else None
        termino = _tempo_segundos(fim) if str(fim or "").strip() else None
        if (str(inicio or "").strip() and comeco is None) or (
            str(fim or "").strip() and termino is None
        ):
            return "Senhor, diga o tempo em segundos ou como 1:30, ex.: inicio 5, fim 1:20."
        if comeco is not None and termino is not None and termino <= comeco:
            return "Senhor, o fim do corte precisa ser depois do início."
        alvo = self._saida_video(f"{_slug(arquivo.stem)}-editado")
        if alvo is None:
            return MSG_VIDEO_FALHOU
        comando = [ffmpeg, "-v", "error", "-y"]
        if comeco:
            comando += ["-ss", f"{comeco:.3f}"]
        comando += ["-i", str(arquivo)]
        if termino is not None:
            comando += ["-t", f"{termino - (comeco or 0):.3f}"]
        filtros_video = []
        if vertical:
            filtros_video.append(
                "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30"
            )
        if filtros_video:
            comando += ["-vf", ",".join(filtros_video)]
        if normalizar_audio:
            comando += ["-af", "loudnorm=I=-14:TP=-1.8:LRA=11,aresample=48000"]
        comando += [
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "23",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-movflags",
            "+faststart",
            str(alvo),
        ]
        resultado = self._rodar(comando)
        if resultado is None or resultado.returncode != 0 or not alvo.is_file():
            return MSG_VIDEO_FALHOU
        feitos = []
        if comeco or termino is not None:
            feitos.append("trecho cortado")
        if vertical:
            feitos.append("vertical 1080x1920")
        if normalizar_audio:
            feitos.append("áudio em -14 LUFS")
        extra = ""
        if capa:
            extra = self._gerar_capa_frame(ffmpeg, arquivo, "", segundo_capa)
        resumo = ", ".join(feitos) if feitos else "reexportado leve com faststart"
        return f"Vídeo pronto, senhor: Vídeos/Jarvis/{alvo.name} ({resumo}).{extra}"

    def _gerar_capa_frame(
        self, ffmpeg: str, arquivo: Path, titulo: str, segundo: float = 0.5
    ) -> str:
        """Capa de um frame do vídeo (+ 120 px); frase curta pra anexar na resposta."""
        try:
            momento = max(0.0, float(segundo or 0))
        except (TypeError, ValueError):
            momento = 0.5
        nome = f"capa-{_slug(arquivo.stem)}-{self._carimbo()}.jpg"
        alvo = self._destino(f"imagens/Jarvis/{nome}", nome, "Pictures")
        if not self._preparar_saida(alvo):
            return " Não consegui gerar a capa."
        resultado = self._rodar(
            [
                ffmpeg,
                "-v",
                "error",
                "-y",
                "-ss",
                f"{momento:.2f}",
                "-i",
                str(arquivo),
                "-frames:v",
                "1",
                "-q:v",
                "3",
                str(alvo),
            ],
            timeout=300,
        )
        if resultado is None or resultado.returncode != 0 or not alvo.is_file():
            return " Não consegui gerar a capa desse frame."
        try:
            from PIL import Image

            with Image.open(alvo) as frame:
                imagem = frame.convert("RGB")
            capa, aviso = self._montar_capa(imagem, titulo)
            capa.save(alvo, format="JPEG", quality=90)
            nome_mini = nome.replace(".jpg", "-120px.jpg")
            alvo_mini = self._destino(f"imagens/Jarvis/{nome_mini}", nome_mini, "Pictures")
            if self._preparar_saida(alvo_mini):
                capa.resize((120, 213), Image.LANCZOS).save(alvo_mini, format="JPEG", quality=88)
                return f" Capa em Imagens/Jarvis/{nome} com teste de 120 px ({nome_mini}).{aviso}"
        except Exception:  # noqa: BLE001 - capa bruta já existe
            logger.warning("falha ao montar capa do frame", exc_info=True)
        return f" Capa em Imagens/Jarvis/{nome}."

    def criar_video_slideshow(
        self, imagens: str, texto: str = "", segundos_por_imagem: float = 3
    ) -> str:
        """Monta um vídeo vertical 1080x1920 a partir de imagens (slideshow).

        Args:
            imagens: caminhos separados por vírgula, ex.:
                "imagens/a.jpg, imagens/b.jpg, imagens/c.jpg".
            texto: título opcional, vira o primeiro slide.
            segundos_por_imagem: tempo de cada imagem (1 a 15, padrão 3).
        """
        pedidos = [p.strip() for p in re.split(r"[,;\n]", str(imagens or "")) if p.strip()]
        if not pedidos:
            return "Senhor, diga as imagens do slideshow, ex.: imagens/a.jpg, imagens/b.jpg."
        if len(pedidos) > 30:
            return "Senhor, no máximo 30 imagens por slideshow, pra não travar."
        arquivos: list[Path] = []
        for pedido in pedidos:
            arquivo = self._entrada(pedido, EXT_IMAGEM, MSG_EXT_IMAGEM, MSG_QUAL_IMAGEM)
            if isinstance(arquivo, str):
                return arquivo
            arquivos.append(arquivo)
        ffmpeg = self._binario("ffmpeg")
        if not ffmpeg:
            return MSG_SEM_FFMPEG
        try:
            segundos = min(15.0, max(1.0, float(segundos_por_imagem or 3)))
        except (TypeError, ValueError):
            segundos = 3.0
        temporarios: list[Path] = []
        try:
            entradas = list(arquivos)
            titulo = " ".join(str(texto or "").split())
            if titulo:
                cartao = self._cartao_titulo(titulo)
                if cartao is not None:
                    entradas.insert(0, cartao)
                    temporarios.append(cartao)
            alvo = self._saida_video("slideshow")
            if alvo is None:
                return MSG_VIDEO_FALHOU
            comando = [ffmpeg, "-v", "error", "-y"]
            for entrada in entradas:
                comando += ["-loop", "1", "-t", f"{segundos:.2f}", "-i", str(entrada)]
            comando += [
                "-f",
                "lavfi",
                "-t",
                f"{segundos * len(entradas):.2f}",
                "-i",
                "anullsrc=channel_layout=stereo:sample_rate=48000",
            ]
            partes = []
            for indice in range(len(entradas)):
                partes.append(
                    f"[{indice}:v]scale=1080:1920:force_original_aspect_ratio=decrease,"
                    f"pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=0x0C0C10,"
                    f"fps=30,setsar=1[v{indice}]"
                )
            rotulos = "".join(f"[v{i}]" for i in range(len(entradas)))
            partes.append(f"{rotulos}concat=n={len(entradas)}:v=1:a=0[video]")
            comando += [
                "-filter_complex",
                ";".join(partes),
                "-map",
                "[video]",
                "-map",
                f"{len(entradas)}:a",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "23",
                "-pix_fmt",
                "yuv420p",
                "-r",
                "30",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-ar",
                "48000",
                "-shortest",
                "-movflags",
                "+faststart",
                str(alvo),
            ]
            resultado = self._rodar(comando)
            if resultado is None or resultado.returncode != 0 or not alvo.is_file():
                return MSG_VIDEO_FALHOU
        finally:
            for temporario in temporarios:
                try:
                    temporario.unlink(missing_ok=True)
                except OSError:
                    pass
        return (
            f"Slideshow pronto, senhor: Vídeos/Jarvis/{alvo.name} "
            f"({len(arquivos)} imagens, {_fmt_numero(segundos, 0)} s cada, 1080x1920)."
        )

    def criar_video_animado(self, tema: str, roteiro: str = "", cta: str = "") -> str:
        """CRIA um vídeo animado DE VERDADE (MP4 pronto pra baixar), não só roteiro.

        Boneco + robozinho conversando com boca mexendo, legenda marca-texto
        palavra a palavra, narração com vozes do Google (chave do usuário) e
        música gerada local baixinha. Salva em Vídeos/Jarvis o MP4, a capa e o
        roteiro em texto. Use SEMPRE que pedirem para criar/fazer um vídeo do
        zero — nunca devolva só roteiro/storyboard nesse caso. Se você já
        escreveu o roteiro, passe em ``roteiro`` com uma fala por linha no
        formato "Você: ..." / "Jarvis: ...".

        Args:
            tema: assunto do vídeo, ex.: "placa de vídeo barata".
            roteiro: falas prontas, uma por linha (opcional).
            cta: palavra do CTA final, ex.: "PYTHON" (opcional).
        """
        assunto = " ".join(str(tema or "").split())
        if not assunto and not str(roteiro or "").strip():
            return "Senhor, sobre qual tema eu crio o vídeo?"
        if not self._binario("ffmpeg"):
            return MSG_SEM_FFMPEG
        from jarvis import video_criacao

        nome = f"video-animado-{_slug(assunto or 'novo')}-{self._carimbo()}.mp4"
        alvo = self._destino(f"videos/Jarvis/{nome}", nome, "Videos")
        if not self._preparar_saida(alvo):
            return MSG_VIDEO_FALHOU
        chave = str(getattr(self._settings, "api_key", "") or "").strip()
        resultado = video_criacao.renderizar(
            assunto or "Vídeo novo", alvo, roteiro=str(roteiro or ""), cta=str(cta or ""),
            chave=chave, fabrica_gemini=self._fabrica_gemini,
        )
        if not resultado.get("ok"):
            return f"Senhor, {resultado.get('mensagem', 'não consegui criar o vídeo agora.')}"
        voz = "com narração" if resultado.get("tem_voz") else "sem narração (TTS indisponível), só legenda e música"
        return (
            f"Vídeo CRIADO de verdade, senhor: Vídeos/Jarvis/{nome} "
            f"({_fmt_numero(float(resultado.get('duracao', 0)), 0)} s, 720x1280, {voz}). "
            f"A capa ficou em Vídeos/Jarvis/{nome[:-4]}-capa.jpg e o roteiro em "
            f"Vídeos/Jarvis/{nome[:-4]}.roteiro.txt. Na aba Vídeo ele aparece na tela "
            "para assistir e baixar."
        )

    def _cartao_titulo(self, titulo: str) -> Path | None:
        try:
            from PIL import Image, ImageDraw

            imagem = Image.new("RGB", (1080, 1920), _hex_para_rgb(TINTA))
            desenho = ImageDraw.Draw(imagem, "RGBA")
            palavras = titulo.upper().split()
            linhas: list[str] = []
            atual = ""
            for palavra in palavras:
                if len(atual) + len(palavra) > 14 and atual:
                    linhas.append(atual)
                    atual = palavra
                else:
                    atual = f"{atual} {palavra}".strip()
            if atual:
                linhas.append(atual)
            y = 760 - len(linhas) * 80
            for indice, linha in enumerate(linhas[:5]):
                fonte = self._texto_que_cabe(desenho, linha, 920, 150)
                caixa = desenho.textbbox((0, 0), linha, font=fonte, stroke_width=8)
                cor = _hex_para_rgb(AMARELO) if indice == len(linhas) - 1 else BRANCO_RGB
                desenho.text(
                    ((1080 - (caixa[2] - caixa[0])) / 2, y),
                    linha,
                    font=fonte,
                    fill=(*cor, 255),
                    stroke_width=8,
                    stroke_fill=(*_hex_para_rgb(TINTA), 255),
                )
                y += (caixa[3] - caixa[1]) + 40
            nome = f".cartao-titulo-{self._carimbo()}.png"
            alvo = self._destino(f"videos/Jarvis/{nome}", nome, "Videos")
            if not self._preparar_saida(alvo):
                return None
            imagem.save(alvo, format="PNG")
            return alvo
        except Exception:  # noqa: BLE001 - slideshow segue sem cartão
            logger.warning("falha no cartao de titulo", exc_info=True)
            return None

    # ------------------------------------------- edição profissional
    def _tem_filtro(self, ffmpeg: str, nome: str) -> bool:
        resultado = self._rodar([ffmpeg, "-hide_banner", "-filters"], timeout=60)
        if resultado is None or resultado.returncode != 0:
            return False
        return re.search(rf"\b{re.escape(nome)}\b", resultado.stdout or "") is not None

    def _recorte_disponivel(self) -> bool:
        """Texto atrás da cabeça exige onnxruntime + modelo leve (u2netp) local."""
        modelo = str(getattr(self._settings, "modelo_recorte", "") or "").strip()
        return bool(
            modelo
            and Path(modelo).is_file()
            and importlib.util.find_spec("onnxruntime") is not None
        )

    def _detectar_silencios(self, ffmpeg: str, arquivo: Path) -> list[tuple[float, float]]:
        resultado = self._rodar(
            [
                ffmpeg,
                "-hide_banner",
                "-i",
                str(arquivo),
                "-af",
                "silencedetect=noise=-35dB:d=0.8",
                "-f",
                "null",
                "-",
            ],
            timeout=600,
        )
        if resultado is None:
            return []
        texto = (resultado.stderr or "") + (resultado.stdout or "")
        inicios = [float(v) for v in re.findall(r"silence_start:\s*([\d.]+)", texto)]
        fins = [float(v) for v in re.findall(r"silence_end:\s*([\d.]+)", texto)]
        return list(zip(inicios, fins, strict=False))

    def _medir_loudnorm(self, ffmpeg: str, arquivo: Path) -> dict[str, Any] | None:
        resultado = self._rodar(
            [
                ffmpeg,
                "-hide_banner",
                "-i",
                str(arquivo),
                "-vn",
                "-af",
                loudnorm_medida(),
                "-f",
                "null",
                "-",
            ],
            timeout=900,
        )
        if resultado is None:
            return None
        texto = (resultado.stderr or "") + (resultado.stdout or "")
        blocos = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", texto, flags=re.DOTALL)
        if not blocos:
            return None
        try:
            dados = json.loads(blocos[-1])
        except ValueError:
            return None
        chaves = ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")
        if not all(chave in dados for chave in chaves):
            return None
        try:
            for chave in chaves:
                float(dados[chave])
        except (TypeError, ValueError):
            return None
        return dados

    def _overlay_gancho(self, gancho: str) -> Path | None:
        """PNG transparente 1080x1920 com o texto do gancho no topo (plano B
        honesto quando o recorte atrás da cabeça não está disponível)."""
        try:
            from PIL import Image, ImageDraw

            imagem = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
            desenho = ImageDraw.Draw(imagem, "RGBA")
            palavras = " ".join(str(gancho).split()).upper().split()[:6]
            linhas: list[str] = []
            atual = ""
            for palavra in palavras:
                if len(atual) + len(palavra) > 13 and atual:
                    linhas.append(atual)
                    atual = palavra
                else:
                    atual = f"{atual} {palavra}".strip()
            if atual:
                linhas.append(atual)
            y = 150
            for indice, linha in enumerate(linhas[:3]):
                fonte = self._texto_que_cabe(desenho, linha, 920, 170)
                caixa = desenho.textbbox((0, 0), linha, font=fonte, stroke_width=10)
                cor = _hex_para_rgb(AMARELO) if indice == len(linhas) - 1 else BRANCO_RGB
                desenho.text(
                    ((1080 - (caixa[2] - caixa[0])) / 2, y),
                    linha,
                    font=fonte,
                    fill=(*cor, 255),
                    stroke_width=10,
                    stroke_fill=(*_hex_para_rgb(TINTA), 255),
                )
                y += (caixa[3] - caixa[1]) + 30
            nome = f".gancho-{self._carimbo()}.png"
            alvo = self._destino(f"videos/Jarvis/{nome}", nome, "Videos")
            if not self._preparar_saida(alvo):
                return None
            imagem.save(alvo, format="PNG")
            return alvo
        except Exception:  # noqa: BLE001 - segue sem overlay, com aviso
            logger.warning("falha no overlay do gancho", exc_info=True)
            return None

    def editar_video_profissional(
        self,
        caminho: str,
        tema: str = "",
        legenda: str = "",
        musica: str = "",
        titulo_capa: str = "",
        gancho: str = "",
        cta: str = "",
        cortar_pausas: bool = False,
        cor: str = "natural_viva",
        vertical: bool = True,
    ) -> str:
        """Edição profissional completa com FFmpeg, storyboard e auditoria.

        Pipeline: medir o bruto; apertar pausas mortas (opcional); cor viva
        com HDR HLG/PQ convertido pra SDR (zscale + tonemap hable desat=0);
        vertical 1080x1920; texto do gancho; legenda queimada por último;
        voz tratada; música livre do usuário com ducking sidechain; loudnorm
        em 2 passadas pra -14 LUFS; capa rosto + até 3 palavras com teste de
        120 px; storyboard, folha de contato e auditoria salvos junto.
        Limites ditos na entrega: sem onnxruntime + modelo de recorte, o
        texto atrás da cabeça vira texto no topo; sem FFmpeg, explico a
        instalação gratuita e não baixo nada.

        Args:
            caminho: vídeo bruto, ex.: "videos/bruto.mp4".
            tema: assunto, pro storyboard/auditoria.
            legenda: arquivo .ass/.srt já gerado, ex.: "videos/Jarvis/legenda.ass".
            musica: trilha livre que o senhor já tem, ex.: "musicas/trilha.mp3"
                (confira a licença; eu nunca baixo música com direitos).
            titulo_capa: até 3 palavras pra capa.
            gancho: texto grande dos primeiros segundos.
            cta: palavra do CTA, pro storyboard.
            cortar_pausas: True aperta silêncios mortos maiores que 0,8 s.
            cor: "natural_viva", "como_gravado" ou "cinema_suave".
            vertical: True entrega 1080x1920; False mantém a proporção.
        """
        arquivo = self._entrada(caminho, EXT_VIDEO, MSG_EXT_VIDEO, MSG_QUAL_VIDEO)
        if isinstance(arquivo, str):
            return arquivo
        arquivo_legenda: Path | None = None
        if str(legenda or "").strip():
            resultado_legenda = self._entrada(
                legenda,
                EXT_LEGENDA,
                "Senhor, a legenda precisa ser .ass ou .srt. Gere uma com gerar_legenda_video.",
                MSG_TEXTO_LEGENDA_VAZIO,
            )
            if isinstance(resultado_legenda, str):
                return resultado_legenda
            arquivo_legenda = resultado_legenda
        arquivo_musica: Path | None = None
        if str(musica or "").strip():
            resultado_musica = self._entrada(
                musica, EXT_AUDIO, MSG_EXT_AUDIO, "Qual música, senhor?"
            )
            if isinstance(resultado_musica, str):
                return resultado_musica
            arquivo_musica = resultado_musica
        ffmpeg = self._binario("ffmpeg")
        if not ffmpeg:
            return MSG_SEM_FFMPEG

        avisos: list[str] = []
        resumo = self._resumo_probe(self._probe(arquivo))
        tem_audio = bool(resumo.get("tem_audio")) if resumo.get("largura") else True
        if not resumo.get("largura"):
            avisos.append("não consegui medir o bruto no ffprobe; segui com o padrão")
        transfer = str(resumo.get("transfer") or "")
        eh_hdr = transfer in ("arib-std-b67", "smpte2084")

        segmentos: list[tuple[float, float]] = []
        if cortar_pausas and tem_audio and resumo.get("duracao"):
            silencios = self._detectar_silencios(ffmpeg, arquivo)
            segmentos = segmentos_sem_pausa(silencios, float(resumo["duracao"]))
            if len(segmentos) <= 1:
                segmentos = []
                avisos.append("nenhuma pausa morta maior que 0,8 s pra apertar")
        elif cortar_pausas:
            avisos.append("corte de pausas pulado: sem duração/áudio medidos")

        alvo = self._saida_video(f"{_slug(arquivo.stem)}-profissional")
        if alvo is None:
            return MSG_VIDEO_FALHOU
        temporario = alvo.with_name(f".tmp-{alvo.stem}.mp4")
        overlay = self._overlay_gancho(gancho) if str(gancho or "").strip() else None
        if str(gancho or "").strip():
            if self._recorte_disponivel():
                avisos.append(
                    "recorte atrás da cabeça disponível, mas esta edição usou o "
                    "texto no topo; o recorte quadro a quadro fica pra rodada "
                    "dedicada com conferência de borda"
                )
            else:
                avisos.append(
                    "texto atrás da cabeça precisa de onnxruntime + modelo leve "
                    "u2netp instalados (grátis: 'pip install onnxruntime' e o "
                    "modelo local); usei o plano B, texto cinético no topo, sem "
                    "fingir o efeito"
                )
        try:
            comando, cwd = self._comando_profissional(
                ffmpeg,
                arquivo,
                temporario,
                segmentos,
                eh_hdr,
                transfer,
                cor,
                vertical,
                arquivo_legenda,
                arquivo_musica,
                overlay,
                tem_audio,
                avisos,
            )
            resultado = self._rodar(comando, timeout=3600, cwd=cwd)
            if resultado is None or resultado.returncode != 0 or not temporario.is_file():
                return MSG_VIDEO_FALHOU
            medidos: dict[str, Any] | None = None
            if tem_audio:
                medidos = self._medir_loudnorm(ffmpeg, temporario)
                if medidos is None:
                    avisos.append(
                        "loudnorm caiu pra 1 passada (medição não veio); confira "
                        "o volume final no fone"
                    )
                final = self._rodar(
                    [
                        ffmpeg,
                        "-v",
                        "error",
                        "-y",
                        "-i",
                        str(temporario),
                        "-map",
                        "0:v",
                        "-map",
                        "0:a",
                        "-c:v",
                        "copy",
                        "-af",
                        loudnorm_final(medidos),
                        "-c:a",
                        "aac",
                        "-b:a",
                        "192k",
                        "-ar",
                        "48000",
                        "-movflags",
                        "+faststart",
                        str(alvo),
                    ],
                    timeout=1800,
                )
                if final is None or final.returncode != 0 or not alvo.is_file():
                    return MSG_VIDEO_FALHOU
            else:
                avisos.append("vídeo sem áudio: sem voz, música e loudnorm")
                temporario.replace(alvo)
        finally:
            for resto in (temporario, overlay):
                if resto is not None:
                    try:
                        resto.unlink(missing_ok=True)
                    except OSError:
                        pass

        assunto = " ".join(str(tema or "").split()) or arquivo.stem
        duracao = float(resumo.get("duracao") or 30)
        storyboard = self.storyboard_video(assunto, duracao, cta)
        capa_txt = self._gerar_capa_frame(ffmpeg, alvo, titulo_capa, 0.5)
        folha_txt, folha_nome = self._folha_contato(ffmpeg, alvo)
        auditoria_nome = self._salvar_auditoria(
            alvo,
            resumo,
            medidos,
            avisos,
            folha_nome,
            eh_hdr,
            bool(arquivo_legenda),
            bool(arquivo_musica),
        )
        feitos = ["cor viva natural" + (" com HDR convertido pra SDR" if eh_hdr else "")]
        if vertical:
            feitos.append("vertical 1080x1920")
        if segmentos:
            feitos.append(f"pausas apertadas ({len(segmentos)} trechos)")
        if arquivo_legenda:
            feitos.append("legenda queimada por último")
        if tem_audio:
            feitos.append("voz tratada e mix em -14 LUFS (loudnorm 2 passadas)")
        if arquivo_musica:
            feitos.append("música com ducking sidechain sob a voz")
        aviso_txt = (" Avisos honestos: " + "; ".join(avisos) + ".") if avisos else ""
        return (
            f"Edição profissional pronta, senhor: Vídeos/Jarvis/{alvo.name} "
            f"({', '.join(feitos)}).{capa_txt}{folha_txt} "
            f"Auditoria em Vídeos/Jarvis/{auditoria_nome}. {storyboard}"
            f"{aviso_txt} Revisão final: assista mudo, ouça só o áudio e veja "
            "completo no celular antes de postar."
        )

    def _comando_profissional(
        self,
        ffmpeg: str,
        arquivo: Path,
        destino: Path,
        segmentos: list[tuple[float, float]],
        eh_hdr: bool,
        transfer: str,
        cor: str,
        vertical: bool,
        legenda: Path | None,
        musica: Path | None,
        overlay: Path | None,
        tem_audio: bool,
        avisos: list[str],
    ) -> tuple[list[str], Path | None]:
        comando = [ffmpeg, "-v", "error", "-y", "-i", str(arquivo)]
        indice_musica = indice_overlay = None
        proximo = 1
        if musica is not None:
            comando += ["-stream_loop", "-1", "-i", str(musica)]
            indice_musica = proximo
            proximo += 1
        if overlay is not None:
            comando += ["-loop", "1", "-framerate", "30", "-i", str(overlay)]
            indice_overlay = proximo
            proximo += 1

        partes: list[str] = []
        rotulo_video = "0:v"
        rotulo_audio = "0:a"
        if segmentos:
            n = len(segmentos)
            partes.append(f"[0:v]split={n}" + "".join(f"[sv{i}]" for i in range(n)))
            for i, (inicio, fim) in enumerate(segmentos):
                partes.append(
                    f"[sv{i}]trim=start={inicio:.3f}:end={fim:.3f},setpts=PTS-STARTPTS[vseg{i}]"
                )
            partes.append("".join(f"[vseg{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[vcut]")
            rotulo_video = "vcut"
            if tem_audio:
                partes.append(f"[0:a]asplit={n}" + "".join(f"[sa{i}]" for i in range(n)))
                for i, (inicio, fim) in enumerate(segmentos):
                    partes.append(
                        f"[sa{i}]atrim=start={inicio:.3f}:end={fim:.3f},"
                        f"asetpts=PTS-STARTPTS,afade=t=in:d=0.01[aseg{i}]"
                    )
                partes.append(
                    "".join(f"[aseg{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1[acut]"
                )
                rotulo_audio = "acut"

        filtros: list[str] = []
        if eh_hdr:
            if self._tem_filtro(ffmpeg, "zscale"):
                filtros.append(filtro_cor_hdr(transfer))
            else:
                avisos.append(
                    "este FFmpeg não tem o filtro zscale, então a conversão HDR "
                    "não foi feita e a cor pode ficar lavada; instale um FFmpeg "
                    "completo (com zimg) pra converter direito"
                )
        grade = filtro_grade(cor)
        if grade:
            filtros.append(grade)
        if vertical:
            filtros.append("scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920")
        else:
            filtros.append("scale=trunc(iw/2)*2:trunc(ih/2)*2")
        filtros += [
            "fps=30",
            "format=yuv420p",
            "setsar=1",
            "setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709",
        ]
        partes.append(f"[{rotulo_video}]" + ",".join(filtros) + "[vbase]")
        rotulo_video = "vbase"
        if indice_overlay is not None:
            partes.append(f"[{rotulo_video}][{indice_overlay}:v]overlay=0:0:shortest=1[vgancho]")
            rotulo_video = "vgancho"
        cwd: Path | None = None
        if legenda is not None:
            nome_legenda = legenda.name.replace("\\", "/").replace("'", r"\'").replace(":", r"\:")
            partes.append(f"[{rotulo_video}]subtitles='{nome_legenda}'[vfinal]")
            rotulo_video = "vfinal"
            cwd = legenda.parent

        if tem_audio:
            partes.append(f"[{rotulo_audio}]{cadeia_voz()}[voz]")
            if indice_musica is not None:
                partes.append(f"[{indice_musica}:a]{filtro_ducking()}[bed]")
                partes.append(
                    "[bed][voz]sidechaincompress=threshold=0.05:ratio=8:attack=20:release=400[duck]"
                )
                partes.append("[voz][duck]amix=inputs=2:duration=first:normalize=0[mix]")
                rotulo_audio = "mix"
            else:
                rotulo_audio = "voz"

        comando += ["-filter_complex", ";".join(partes), "-map", f"[{rotulo_video}]"]
        if tem_audio:
            comando += ["-map", f"[{rotulo_audio}]"]
        comando += [
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "23",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-colorspace",
            "bt709",
            "-color_range",
            "tv",
        ]
        if tem_audio:
            comando += ["-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
        else:
            comando += ["-an"]
        comando += ["-movflags", "+faststart", "-shortest", str(destino)]
        return comando, cwd

    def _folha_contato(self, ffmpeg: str, arquivo: Path) -> tuple[str, str]:
        nome = f"folha-contato-{_slug(arquivo.stem)}-{self._carimbo()}.jpg"
        alvo = self._destino(f"videos/Jarvis/{nome}", nome, "Videos")
        if not self._preparar_saida(alvo):
            return " Folha de contato não gerada.", ""
        resultado = self._rodar(
            [
                ffmpeg,
                "-v",
                "error",
                "-y",
                "-i",
                str(arquivo),
                "-vf",
                "fps=1,scale=270:480,tile=6x6",
                "-frames:v",
                "1",
                str(alvo),
            ],
            timeout=600,
        )
        if resultado is None or resultado.returncode != 0 or not alvo.is_file():
            return " Folha de contato não gerada.", ""
        return f" Folha de contato em Vídeos/Jarvis/{nome}.", nome

    def _salvar_auditoria(
        self,
        alvo: Path,
        resumo: dict[str, Any],
        medidos: dict[str, Any] | None,
        avisos: list[str],
        folha_nome: str,
        eh_hdr: bool,
        tem_legenda: bool,
        tem_musica: bool,
    ) -> str:
        final = self._resumo_probe(self._probe(alvo))
        try:
            tamanho_mb = alvo.stat().st_size / (1024 * 1024)
        except OSError:
            tamanho_mb = 0.0
        linhas = [
            f"# Auditoria — {alvo.name}",
            "",
            "## Números do arquivo final",
            f"- Resolução: {final.get('largura') or '?'}x{final.get('altura') or '?'}"
            f" a {_fmt_numero(final.get('fps', 0), 0)} fps",
            f"- Duração: {_fmt_tempo(final.get('duracao') or 0)}",
            f"- Peso: {_fmt_numero(tamanho_mb)} MB (leve pro celular, faststart)",
            "- Loudness alvo: -14 ±0,5 LUFS, TP até -1,5 (alvo interno -1,8 no AAC)",
        ]
        if medidos:
            linhas.append(
                f"- Mix medida antes da passada final: {medidos['input_i']} LUFS, "
                f"TP {medidos['input_tp']} (loudnorm linear aplicado por cima)"
            )
        linhas += [
            "- Cor: "
            + (
                "HDR convertido pra SDR BT.709 (zscale + hable desat=0)"
                if eh_hdr
                else "SDR, grade natural viva"
            ),
            f"- Legenda queimada: {'sim, por último na cadeia' if tem_legenda else 'não'}",
            "- Música: "
            + (
                "arquivo do usuário com ducking sidechain; licença conferida por ele"
                if tem_musica
                else "sem música"
            ),
            f"- Folha de contato: {folha_nome or 'não gerada'}",
            "",
            "## Revisão de diretor (humana, não substituída pela automática)",
            "- [ ] Mudo: frame 1 entende-se, legenda legível fora da interface",
            "- [ ] Só áudio: voz natural, música quase zero sob a voz, sem clique",
            "- [ ] Completo no celular: ritmo, loop pago, CTA único, sem travar",
            "- [ ] Capa legível reduzida a 120 px",
            "",
            "## Desvios declarados",
        ]
        linhas += [f"- {aviso}" for aviso in avisos] or ["- Nenhum desvio conhecido."]
        nome = f"auditoria-{_slug(alvo.stem)}-{self._carimbo()}.md"
        self._salvar_texto(f"videos/Jarvis/{nome}", nome, "Videos", "\n".join(linhas) + "\n")
        return nome
