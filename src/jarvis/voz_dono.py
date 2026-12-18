"""Perfil de voz do dono: leve e opcional (ideia do Reel Open Ultron).

A pessoa lê 3 frases curtas; guardamos só números resumidos da voz
(tom médio, brilho, ritmo de cruzamento) — nenhum áudio fica salvo.
Depois, uma fala nova vira os mesmos números e comparamos a semelhança.

O assistente em si roda via nuvem/API (Gemini e outras IAs configuráveis), não é modelo local. Honesto: isto é uma trava de conveniência ("só minha voz"), NÃO é
segurança de banco. Voz parecida ou gravação pode passar. Por isso o
modo nasce desligado e ações importantes continuam pedindo o "sim".
Sem numpy: só biblioteca padrão, zero RAM parado.
"""
from __future__ import annotations

import json
import math
import struct
from pathlib import Path

FRASES_TREINO = (
    "Abre a minha agenda.",
    "Hoje eu vou gravar um vídeo.",
    "Essa aqui é a minha voz.",
)
LIMIAR_PADRAO = 0.82


def _amostras(pcm16: bytes) -> list[float]:
    n = len(pcm16) // 2
    if n == 0:
        return []
    return [v / 32768.0 for v in struct.unpack(f"<{n}h", pcm16[: n * 2])]


def _tom_medio(x: list[float], taxa: int) -> float:
    """Pitch por autocorrelação simples em janelas curtas (Hz, 0 se falhar)."""
    janela = min(len(x), taxa // 2)
    if janela < taxa // 20:
        return 0.0
    trecho = x[:janela]
    melhor_lag, melhor = 0, 0.0
    for lag in range(taxa // 400, taxa // 70):
        soma = sum(trecho[i] * trecho[i + lag] for i in range(janela - lag))
        if soma > melhor:
            melhor, melhor_lag = soma, lag
    return taxa / melhor_lag if melhor_lag else 0.0


def _energia_banda(x: list[float], taxa: int, freq: float) -> float:
    """Goertzel: energia numa frequência, sem FFT nem numpy."""
    w = 2 * math.pi * freq / taxa
    coef = 2 * math.cos(w)
    s1 = s2 = 0.0
    for v in x:
        s = v + coef * s1 - s2
        s2, s1 = s1, s
    return math.sqrt(max(s1 * s1 + s2 * s2 - coef * s1 * s2, 0.0)) / max(len(x), 1)


def resumir_voz(pcm16: bytes, taxa: int = 16000) -> list[float]:
    """Resume uma fala em poucos números comparáveis."""
    x = _amostras(pcm16)
    if len(x) < taxa // 10:
        return []
    rms = math.sqrt(sum(v * v for v in x) / len(x)) or 1e-9
    zcr = sum(1 for a, b in zip(x, x[1:]) if (a < 0) != (b < 0)) / len(x)
    bandas = [_energia_banda(x, taxa, f) / rms for f in (150, 300, 600, 1200, 2400)]
    tom = _tom_medio(x, taxa)
    return [tom / 300.0, zcr * 10, *bandas]


def treinar(amostras: list[bytes], taxa: int = 16000) -> list[float]:
    """Média dos resumos das frases lidas (ideal: as 3 frases de treino)."""
    resumos = [r for r in (resumir_voz(a, taxa) for a in amostras) if r]
    if not resumos:
        return []
    return [sum(r[i] for r in resumos) / len(resumos) for i in range(len(resumos[0]))]


def semelhanca(perfil: list[float], pcm16: bytes, taxa: int = 16000) -> float:
    """0..1 — quanto a fala parece a voz treinada."""
    atual = resumir_voz(pcm16, taxa)
    if not perfil or not atual or len(perfil) != len(atual):
        return 0.0
    # Distância ponderada: tom da voz pesa mais que o brilho.
    pesos = [3.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0]
    dist = math.sqrt(sum(p * (a - b) ** 2 for p, a, b in zip(pesos, perfil, atual)))
    return math.exp(-dist)


def eh_dono(perfil: list[float], pcm16: bytes, limiar: float = LIMIAR_PADRAO) -> bool:
    return semelhanca(perfil, pcm16) >= limiar


def salvar_perfil(perfil: list[float], caminho: Path) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps({"perfil_voz": perfil}), encoding="utf-8")


def carregar_perfil(caminho: Path) -> list[float]:
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        return [float(v) for v in dados.get("perfil_voz", [])]
    except (OSError, ValueError, TypeError):
        return []
