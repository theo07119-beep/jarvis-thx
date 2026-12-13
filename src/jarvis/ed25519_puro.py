"""Ed25519 em Python puro (RFC 8032), sem dependencia nova no instalador.

Usado so para os codigos de ativacao do Plano Pro: o painel de admin do
criador assina com a chave privada (que fica so no PC dele) e qualquer Jarvis
confere a assinatura com a chave publica embutida no app. Assinar/conferir
acontece poucas vezes (ativar um codigo, gerar um codigo), entao a velocidade
do Python puro nao importa.

Implementacao de referencia do RFC 8032 (dominio publico), adaptada com
nomes em portugues. Nao usar para outra coisa: nao e constante no tempo.
"""

from __future__ import annotations

import hashlib
import secrets

_Q = 2**255 - 19
_L = 2**252 + 27742317777372353535851937790883648493
_D = (-121665 * pow(121666, _Q - 2, _Q)) % _Q
_I = pow(2, (_Q - 1) // 4, _Q)


def _hash(mensagem: bytes) -> bytes:
    return hashlib.sha512(mensagem).digest()


def _xrecover(y: int) -> int:
    xx = (y * y - 1) * pow(_D * y * y + 1, _Q - 2, _Q)
    x = pow(xx, (_Q + 3) // 8, _Q)
    if (x * x - xx) % _Q != 0:
        x = (x * _I) % _Q
    if x % 2 != 0:
        x = _Q - x
    return x


_BY = (4 * pow(5, _Q - 2, _Q)) % _Q
_BX = _xrecover(_BY)
_B = (_BX, _BY)


def _edwards(p: tuple[int, int], q: tuple[int, int]) -> tuple[int, int]:
    x1, y1 = p
    x2, y2 = q
    denom = pow(1 + _D * x1 * x2 * y1 * y2, _Q - 2, _Q)
    x3 = (x1 * y2 + x2 * y1) * denom % _Q
    denom_y = pow(1 - _D * x1 * x2 * y1 * y2, _Q - 2, _Q)
    y3 = (y1 * y2 + x1 * x2) * denom_y % _Q
    return x3, y3


def _scalarmult(p: tuple[int, int], e: int) -> tuple[int, int]:
    if e == 0:
        return (0, 1)
    q = _scalarmult(p, e // 2)
    q = _edwards(q, q)
    if e & 1:
        q = _edwards(q, p)
    return q


def _encode_int(y: int) -> bytes:
    return y.to_bytes(32, "little")


def _encode_point(p: tuple[int, int]) -> bytes:
    x, y = p
    bits = [(y >> i) & 1 for i in range(255)] + [x & 1]
    return bytes(sum(bits[i * 8 + j] << j for j in range(8)) for i in range(32))


def _decode_int(s: bytes) -> int:
    return int.from_bytes(s, "little")


def _decode_point(s: bytes) -> tuple[int, int]:
    y = sum(((s[i // 8] >> (i % 8)) & 1) << i for i in range(255))
    x = _xrecover(y)
    if x & 1 != ((s[31] >> 7) & 1):
        x = _Q - x
    return (x, y)


def _hint(mensagem: bytes) -> int:
    h = _hash(mensagem)
    return sum(2**i * ((h[i // 8] >> (i % 8)) & 1) for i in range(512))


def _expandir(semente: bytes) -> tuple[int, bytes]:
    h = _hash(semente)
    a = 2**254 + sum(2**i * ((h[i // 8] >> (i % 8)) & 1) for i in range(3, 254))
    return a, h[32:]


def gerar_semente() -> bytes:
    """Semente secreta nova (32 bytes). E a chave privada do criador."""
    return secrets.token_bytes(32)


def chave_publica(semente: bytes) -> bytes:
    """Chave publica (32 bytes) a partir da semente secreta."""
    if len(semente) != 32:
        raise ValueError("semente precisa ter 32 bytes")
    a, _ = _expandir(semente)
    return _encode_point(_scalarmult(_B, a))


def assinar(semente: bytes, mensagem: bytes) -> bytes:
    """Assinatura Ed25519 (64 bytes) da mensagem com a semente secreta."""
    if len(semente) != 32:
        raise ValueError("semente precisa ter 32 bytes")
    a, prefixo = _expandir(semente)
    publica = _encode_point(_scalarmult(_B, a))
    r = _hint(prefixo + mensagem)
    ponto_r = _scalarmult(_B, r)
    s = (r + _hint(_encode_point(ponto_r) + publica + mensagem) * a) % _L
    return _encode_point(ponto_r) + _encode_int(s)


def verificar(publica: bytes, mensagem: bytes, assinatura: bytes) -> bool:
    """True se a assinatura confere. Qualquer formato errado vira False."""
    try:
        if len(publica) != 32 or len(assinatura) != 64:
            return False
        ponto_r = _decode_point(assinatura[:32])
        ponto_a = _decode_point(publica)
        s = _decode_int(assinatura[32:])
        if s >= _L:
            return False
        h = _hint(assinatura[:32] + publica + mensagem)
        return _scalarmult(_B, s) == _edwards(ponto_r, _scalarmult(ponto_a, h))
    except Exception:  # noqa: BLE001 - assinatura invalida nunca levanta
        return False
