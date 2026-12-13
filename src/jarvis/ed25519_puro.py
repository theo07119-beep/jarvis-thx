"""Ed25519 em Python puro (RFC 8032): assinar e conferir códigos de ativação.

Sem dependência externa: o Jarvis só embute a chave PÚBLICA do criador e confere a
assinatura do código de ativação do Plano Comércios. A chave privada nunca fica no
app nem no repositório — quem gera códigos é o criador, com um script local.

Implementação de referência da RFC 8032, adaptada. Não é feita para velocidade:
assinar/conferir leva uma fração de segundo, o que basta para um código por mês.
"""

from __future__ import annotations

import hashlib

_Q = 2**255 - 19
_L = 2**252 + 27742317777372353535851937790883648493
_D = (-121665 * pow(121666, _Q - 2, _Q)) % _Q
_I = pow(2, (_Q - 1) // 4, _Q)


def _h(mensagem: bytes) -> bytes:
    return hashlib.sha512(mensagem).digest()


def _expmod(base: int, expoente: int) -> int:
    return pow(base, expoente, _Q)


def _inv(x: int) -> int:
    return pow(x, _Q - 2, _Q)


def _xrecover(y: int) -> int:
    xx = (y * y - 1) * _inv(_D * y * y + 1)
    x = pow(xx, (_Q + 3) // 8, _Q)
    if (x * x - xx) % _Q != 0:
        x = (x * _I) % _Q
    if x % 2 != 0:
        x = _Q - x
    return x


_BY = (4 * _inv(5)) % _Q
_BX = _xrecover(_BY)
_B = (_BX % _Q, _BY % _Q)


def _edwards(p: tuple[int, int], q: tuple[int, int]) -> tuple[int, int]:
    x1, y1 = p
    x2, y2 = q
    denom = _inv(1 + _D * x1 * x2 * y1 * y2)
    x3 = (x1 * y2 + x2 * y1) * denom
    y3 = (y1 * y2 + x1 * x2) * _inv(1 - _D * x1 * x2 * y1 * y2)
    return x3 % _Q, y3 % _Q


def _scalarmult(p: tuple[int, int], e: int) -> tuple[int, int]:
    if e == 0:
        return 0, 1
    q = _scalarmult(p, e // 2)
    q = _edwards(q, q)
    if e & 1:
        q = _edwards(q, p)
    return q


def _encodeint(y: int) -> bytes:
    return y.to_bytes(32, "little")


def _encodepoint(p: tuple[int, int]) -> bytes:
    bits = [(p[1] >> i) & 1 for i in range(255)] + [p[0] & 1]
    return bytes(sum(bits[i * 8 + j] << j for j in range(8)) for i in range(32))


def _bit(h: bytes, i: int) -> int:
    return (h[i // 8] >> (i % 8)) & 1


def _publickey(segredo: bytes) -> bytes:
    h = _h(segredo)
    a = 2**254 + sum(2**i * _bit(h, i) for i in range(3, 254))
    return _encodepoint(_scalarmult(_B, a))


def _hint(mensagem: bytes) -> int:
    h = _h(mensagem)
    return sum(2**i * _bit(h, i) for i in range(512))


def assinar(segredo: bytes, mensagem: bytes) -> bytes:
    """Assina ``mensagem`` com a semente privada de 32 bytes; devolve 64 bytes."""
    if len(segredo) != 32:
        raise ValueError("segredo Ed25519 precisa ter 32 bytes")
    h = _h(segredo)
    a = 2**254 + sum(2**i * _bit(h, i) for i in range(3, 254))
    r = _hint(h[32:64] + mensagem)
    ponto_r = _scalarmult(_B, r)
    s = (r + _hint(_encodepoint(ponto_r) + _publickey(segredo) + mensagem) * a) % _L
    return _encodepoint(ponto_r) + _encodeint(s)


def _decodeint(s: bytes) -> int:
    return int.from_bytes(s, "little")


def _decodepoint(s: bytes) -> tuple[int, int]:
    y = sum(2**i * _bit(s, i) for i in range(255))
    x = _xrecover(y)
    if x & 1 != _bit(s, 255):
        x = _Q - x
    return x, y


def _isoncurve(p: tuple[int, int]) -> bool:
    x, y = p
    return (-x * x + y * y - 1 - _D * x * x * y * y) % _Q == 0


def conferir(publica: bytes, mensagem: bytes, assinatura: bytes) -> bool:
    """True se ``assinatura`` é válida para ``mensagem`` com a chave pública dada."""
    try:
        if len(publica) != 32 or len(assinatura) != 64:
            return False
        ponto_r = _decodepoint(assinatura[:32])
        ponto_a = _decodepoint(publica)
        s = _decodeint(assinatura[32:])
        if s >= _L or not _isoncurve(ponto_r) or not _isoncurve(ponto_a):
            return False
        h = _hint(assinatura[:32] + publica + mensagem)
        return _scalarmult(_B, s) == _edwards(ponto_r, _scalarmult(ponto_a, h))
    except Exception:  # noqa: BLE001 - codigo estranho nunca derruba o Jarvis
        return False


def chave_publica(segredo: bytes) -> bytes:
    """Chave pública (32 bytes) da semente privada de 32 bytes."""
    if len(segredo) != 32:
        raise ValueError("segredo Ed25519 precisa ter 32 bytes")
    return _publickey(segredo)
