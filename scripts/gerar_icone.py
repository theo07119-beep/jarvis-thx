"""Gera o icone do Jarvis (src/jarvis/ui/jarvis.ico) em Python puro, sem Pillow.

O .ico e binario e nao vai para o repositorio; num clone limpo (ou no build da nuvem)
ele nao existe, e o PyInstaller/Inno Setup precisam dele. Este script desenha um icone
estilo Jarvis (fundo escuro arredondado, anel brilhante ciano/verde com nucleo) pixel a
pixel, com bordas suaves por funcao de distancia, e grava um ICO multi-tamanho
(16/32/48/64/128/256, PNGs embutidos).

Uso (na raiz do projeto):

    python scripts/gerar_icone.py            # gera so se o icone nao existir
    python scripts/gerar_icone.py --forcar   # refaz mesmo se ja existir

O packaging/build.ps1 chama este script sozinho quando o icone falta.
Codigos de saida: 0 = tudo certo (gerou ou ja existia); 1 = erro ao gravar.
"""

from __future__ import annotations

import argparse
import binascii
import math
import struct
import sys
import zlib
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ICONE_PADRAO = RAIZ / "src" / "jarvis" / "ui" / "jarvis.ico"
TAMANHOS: tuple[int, ...] = (16, 32, 48, 64, 128, 256)

# Cores (R, G, B) em 0..1.
_FUNDO_TOPO = (0.043, 0.071, 0.125)  # azul-marinho escuro
_FUNDO_BASE = (0.016, 0.027, 0.051)
_CIANO = (0.133, 0.827, 0.933)
_VERDE = (0.204, 0.827, 0.600)
_NUCLEO = (0.918, 0.996, 1.000)


def _limitar(valor: float) -> float:
    return 0.0 if valor < 0.0 else 1.0 if valor > 1.0 else valor


def _suave(inicio: float, fim: float, valor: float) -> float:
    """Smoothstep: 0 antes de ``inicio``, 1 depois de ``fim``, curva suave no meio."""
    t = _limitar((valor - inicio) / (fim - inicio))
    return t * t * (3.0 - 2.0 * t)


def _misturar(
    fundo: tuple[float, float, float], frente: tuple[float, float, float], peso: float
) -> tuple[float, float, float]:
    return tuple(f + (c - f) * peso for f, c in zip(fundo, frente, strict=True))  # type: ignore[return-value]


def _distancia_quadrado_arredondado(x: float, y: float, metade: float, canto: float) -> float:
    """Distancia com sinal ate um quadrado arredondado centrado (negativo = dentro)."""
    qx = abs(x) - (metade - canto)
    qy = abs(y) - (metade - canto)
    fora = math.hypot(max(qx, 0.0), max(qy, 0.0))
    dentro = min(max(qx, qy), 0.0)
    return fora + dentro - canto


def _pixel(x: float, y: float, passo: float) -> tuple[int, int, int, int]:
    """Cor RGBA de um pixel em coordenadas normalizadas (-1..1); ``passo`` = tamanho do pixel."""
    # Fundo: quadrado arredondado escuro com degradê vertical.
    distancia_fundo = _distancia_quadrado_arredondado(x, y, 0.94, 0.24)
    alfa = _suave(passo, -passo, distancia_fundo)
    if alfa <= 0.0:
        return (0, 0, 0, 0)
    cor = _misturar(_FUNDO_TOPO, _FUNDO_BASE, _limitar((y + 1.0) / 2.0))

    raio = math.hypot(x, y)
    angulo = (math.atan2(y, x) / math.tau) % 1.0  # 0..1 ao redor do centro
    cor_anel = _misturar(_CIANO, _VERDE, 0.5 + 0.5 * math.sin(angulo * math.tau))

    # Brilho difuso atras do anel (glow), mais forte perto dele.
    cor = _misturar(cor, cor_anel, 0.35 * math.exp(-((raio - 0.62) ** 2) / 0.02))

    # Anel externo principal.
    cobertura = _suave(0.055 + passo, 0.055 - passo, abs(raio - 0.62))
    cor = _misturar(cor, cor_anel, cobertura)

    # Anel interno fino, mais discreto.
    cobertura = _suave(0.022 + passo, 0.022 - passo, abs(raio - 0.43))
    cor = _misturar(cor, _CIANO, 0.55 * cobertura)

    # Nucleo brilhante com halo.
    cor = _misturar(cor, _CIANO, 0.45 * math.exp(-(raio**2) / 0.045))
    cobertura = _suave(0.16 + passo, 0.16 - passo, raio)
    cor = _misturar(cor, _NUCLEO, cobertura)

    return (
        round(_limitar(cor[0]) * 255),
        round(_limitar(cor[1]) * 255),
        round(_limitar(cor[2]) * 255),
        round(alfa * 255),
    )


def desenhar(tamanho: int) -> bytes:
    """Pixels RGBA (linha a linha, de cima para baixo) do icone num tamanho."""
    passo = 2.0 / tamanho
    linhas = bytearray()
    for linha in range(tamanho):
        y = -1.0 + (linha + 0.5) * passo
        for coluna in range(tamanho):
            x = -1.0 + (coluna + 0.5) * passo
            linhas += bytes(_pixel(x, y, passo))
    return bytes(linhas)


def _pedaco_png(tipo: bytes, dados: bytes) -> bytes:
    return (
        struct.pack(">I", len(dados))
        + tipo
        + dados
        + struct.pack(">I", binascii.crc32(tipo + dados) & 0xFFFFFFFF)
    )


def png_rgba(tamanho: int, rgba: bytes) -> bytes:
    """PNG RGBA de 8 bits (filtro 0 em todas as linhas; o zlib faz o resto)."""
    bruto = bytearray()
    largura_linha = tamanho * 4
    for linha in range(tamanho):
        bruto.append(0)
        bruto += rgba[linha * largura_linha : (linha + 1) * largura_linha]
    cabecalho = struct.pack(">IIBBBBB", tamanho, tamanho, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _pedaco_png(b"IHDR", cabecalho)
        + _pedaco_png(b"IDAT", zlib.compress(bytes(bruto), 9))
        + _pedaco_png(b"IEND", b"")
    )


def gerar_ico(tamanhos: tuple[int, ...] = TAMANHOS) -> bytes:
    """ICO completo (cabecalho + diretorio + um PNG por tamanho)."""
    imagens = [png_rgba(tamanho, desenhar(tamanho)) for tamanho in tamanhos]
    deslocamento = 6 + 16 * len(imagens)
    diretorio = bytearray()
    for tamanho, imagem in zip(tamanhos, imagens, strict=True):
        lado = 0 if tamanho >= 256 else tamanho  # no ICO, 0 significa 256
        diretorio += struct.pack("<BBBBHHII", lado, lado, 0, 0, 1, 32, len(imagem), deslocamento)
        deslocamento += len(imagem)
    return struct.pack("<HHH", 0, 1, len(imagens)) + bytes(diretorio) + b"".join(imagens)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Gera o icone do Jarvis (jarvis.ico).")
    parser.add_argument(
        "--forcar", action="store_true", help="refaz o icone mesmo se ele ja existir"
    )
    parser.add_argument(
        "--saida",
        type=Path,
        default=ICONE_PADRAO,
        help="onde gravar o .ico (padrao: src/jarvis/ui/jarvis.ico)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    destino: Path = args.saida
    if destino.exists() and not args.forcar:
        print(f"Icone ja existe, nao mexi: {destino} (use --forcar para refazer)")
        return 0
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(gerar_ico())
    except OSError as erro:
        print(f"ERRO: nao consegui gravar o icone em {destino}: {erro}", file=sys.stderr)
        return 1
    print(f"Icone gerado: {destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
