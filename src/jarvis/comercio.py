"""Plano Comércios do Jarvis: assinatura, Pix e código de ativação.

O Jarvis continua grátis com todas as funções de sempre. O Plano Comércios é um
extra pago (R$ 19,90/mês) para quem tem loja: catálogo, agenda de clientes,
pedidos, caixa do dia, estoque e respostas prontas para o WhatsApp.

Como a ativação funciona nesta versão:
- a tela do plano mostra um QR Code Pix estático (BR Code gerado aqui, com CRC16)
  e o código copia-e-cola, sempre de R$ 19,90;
- depois que o pagamento é confirmado, a pessoa recebe um código de ativação
  assinado (Ed25519) e cola na tela do plano; o código libera 30 dias;
- a confirmação automática do Pix ainda NÃO existe: o app não finge que sabe que
  o pagamento caiu. A função ``ativar_com_codigo`` é o ponto onde uma confirmação
  automática futura vai entrar.

Os dados da loja e do plano ficam em ``comercio.json`` na pasta de dados do app
(``%APPDATA%\\Jarvis`` no Windows), preservados em atualização como os demais.
A chave pública do criador fica embutida aqui; a privada nunca entra no app.
"""

from __future__ import annotations

import base64
import json
import logging
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from jarvis import dados, ed25519_puro

logger = logging.getLogger(__name__)

ARQUIVO = "comercio.json"
PRECO_MENSAL = 19.90
DIAS_DO_PLANO = 30
# Chave Pix do criador (autorizada por ele, administrada pelo pai/responsável).
CHAVE_PIX = "e154e683-a730-45cb-8d2e-60d92d98c87c"
NOME_RECEBEDOR_PIX = "THEO MARQUES MELO"
CIDADE_PIX = "BRASIL"
# Chave pública Ed25519 do criador: só confere códigos, não gera nenhum.
CHAVE_PUBLICA_HEX = "9fd1505616613fa2e33b1829bcf52636d3737090eee5c74d838359f8e4f70aab"
PREFIXO_CODIGO = "JARVIS-COMERCIO-"

MSG_PLANO_INATIVO = (
    "Senhor, essa é uma função do Plano Comércios, o plano pago para lojas "
    "(R$ 19,90 por mês). Todas as outras funções continuam grátis. Para assinar, "
    "abra a engrenagem, aba Comércios: lá tem o QR Code Pix e o lugar para colar "
    "o código de ativação que você recebe após a confirmação do pagamento."
)

PADRAO: dict[str, Any] = {
    "loja": {"nome": "", "horario": "", "endereco": ""},
    "produtos": [],
    "agenda": [],
    "vendas": [],
    "plano": {"ativo_ate": None, "codigos_usados": []},
}


def carregar(pasta: Path | None = None) -> dict[str, Any]:
    """Estado do comércio (loja, produtos, agenda, vendas e plano), tolerante a erro."""
    bruto = dados.ler(ARQUIVO, PADRAO, pasta=pasta)
    if not isinstance(bruto, dict):
        return json.loads(json.dumps(PADRAO))
    estado = json.loads(json.dumps(PADRAO))
    loja = bruto.get("loja")
    if isinstance(loja, dict):
        for chave in ("nome", "horario", "endereco"):
            if isinstance(loja.get(chave), str):
                estado["loja"][chave] = loja[chave]
    for chave in ("produtos", "agenda", "vendas"):
        if isinstance(bruto.get(chave), list):
            estado[chave] = [item for item in bruto[chave] if isinstance(item, dict)]
    plano = bruto.get("plano")
    if isinstance(plano, dict):
        if isinstance(plano.get("ativo_ate"), str):
            estado["plano"]["ativo_ate"] = plano["ativo_ate"]
        usados = plano.get("codigos_usados")
        if isinstance(usados, list):
            estado["plano"]["codigos_usados"] = [str(item) for item in usados][:500]
    return estado


def salvar(estado: dict[str, Any], pasta: Path | None = None) -> bool:
    """Grava o estado do comércio (atômico, via ``dados``)."""
    return dados.gravar(ARQUIVO, estado, pasta=pasta)


def plano_ativo_ate(
    estado: dict[str, Any] | None = None, *, pasta: Path | None = None
) -> datetime | None:
    """Até quando o plano vale; None se nunca foi ativado ou a data é inválida."""
    bruto = (estado if estado is not None else carregar(pasta))["plano"].get("ativo_ate")
    if not isinstance(bruto, str):
        return None
    try:
        return datetime.fromisoformat(bruto)
    except ValueError:
        return None


def plano_ativo(
    estado: dict[str, Any] | None = None,
    *,
    pasta: Path | None = None,
    agora: datetime | None = None,
) -> bool:
    """True se o Plano Comércios está valendo agora."""
    ate = plano_ativo_ate(estado, pasta=pasta)
    return ate is not None and ate > (agora or datetime.now())


def status_plano(*, pasta: Path | None = None, agora: datetime | None = None) -> dict[str, Any]:
    """Status para a tela e para a voz: ativo/inativo, até quando e o preço."""
    ate = plano_ativo_ate(pasta=pasta)
    ativo = ate is not None and ate > (agora or datetime.now())
    return {
        "ativo": ativo,
        "ativo_ate": ate.isoformat(timespec="seconds") if ate else None,
        "ativo_ate_texto": ate.strftime("%d/%m/%Y") if ate else "",
        "preco_mensal": PRECO_MENSAL,
        "preco_texto": "R$ 19,90/mês",
        "dias": DIAS_DO_PLANO,
    }


# ------------------------------------------------------------------ Pix (BR Code)
def _campo(identificador: str, valor: str) -> str:
    return f"{identificador}{len(valor):02d}{valor}"


def _crc16(texto: str) -> str:
    crc = 0xFFFF
    for byte in texto.encode("utf-8"):
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return f"{crc:04X}"


def _sem_acento_maiusculo(texto: str, limite: int) -> str:
    limpo = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return " ".join(limpo.upper().split())[:limite]


def payload_pix(
    chave: str = CHAVE_PIX,
    valor: float = PRECO_MENSAL,
    nome: str = NOME_RECEBEDOR_PIX,
    cidade: str = CIDADE_PIX,
) -> str:
    """Pix copia-e-cola estático (BR Code/EMV) com valor fixo e CRC16 válido."""
    conta = _campo("00", "br.gov.bcb.pix") + _campo("01", chave)
    payload = (
        _campo("00", "01")
        + _campo("26", conta)
        + _campo("52", "0000")
        + _campo("53", "986")
        + _campo("54", f"{valor:.2f}")
        + _campo("58", "BR")
        + _campo("59", _sem_acento_maiusculo(nome, 25))
        + _campo("60", _sem_acento_maiusculo(cidade, 15))
        + _campo("62", _campo("05", "***"))
        + "6304"
    )
    return payload + _crc16(payload)


def qr_svg(payload: str) -> str:
    """QR Code do payload como SVG embutido; vazio se a biblioteca não estiver lá.

    Usa o ``segno`` (puro Python, leve). Sem ele, a tela mostra o copia-e-cola e a
    chave — o pagamento continua possível, só sem o desenho do QR.
    """
    try:
        import segno
    except ImportError:
        logger.warning("segno ausente: tela do plano sem desenho de QR")
        return ""
    try:
        return segno.make(payload, error="m").svg_inline(
            scale=5, border=2, dark="#111111", light="#ffffff"
        )
    except Exception:  # noqa: BLE001 - QR nunca quebra a tela
        logger.warning("nao consegui desenhar o QR do Pix", exc_info=True)
        return ""


def dados_assinatura() -> dict[str, Any]:
    """Tudo que a tela de assinatura mostra: preço, chave, copia-e-cola e QR."""
    payload = payload_pix()
    return {
        "preco_texto": "R$ 19,90/mês",
        "chave_pix": CHAVE_PIX,
        "pix_copia_e_cola": payload,
        "qr_svg": qr_svg(payload),
    }


# ------------------------------------------------------------- código de ativação
def _b32(dados_bytes: bytes) -> str:
    return base64.b32encode(dados_bytes).decode("ascii").rstrip("=")


def _de_b32(texto: str) -> bytes:
    limpo = "".join(texto.upper().split()).replace("-", "")
    return base64.b32decode(limpo + "=" * (-len(limpo) % 8))


def gerar_codigo(
    segredo: bytes,
    *,
    dias: int = DIAS_DO_PLANO,
    validade_dias: int = 90,
    agora: datetime | None = None,
    codigo_id: str | None = None,
) -> str:
    """Gera um código de ativação assinado. SÓ o criador usa (script local).

    O código vale para ativar uma vez, dentro de ``validade_dias``; ao ativar,
    libera ``dias`` de plano a partir daquele momento.
    """
    import secrets

    momento = agora or datetime.now()
    corpo = {
        "plano": "comercios",
        "dias": int(dias),
        "id": codigo_id or secrets.token_hex(6),
        "emitido": momento.date().isoformat(),
        "usar_ate": (momento + timedelta(days=validade_dias)).date().isoformat(),
    }
    mensagem = json.dumps(corpo, separators=(",", ":"), sort_keys=True).encode("utf-8")
    assinatura = ed25519_puro.assinar(segredo, mensagem)
    return f"{PREFIXO_CODIGO}{_b32(mensagem)}.{_b32(assinatura)}"


def _ler_codigo(codigo: object) -> tuple[dict[str, Any], bytes, bytes] | None:
    if not isinstance(codigo, str):
        return None
    texto = "".join(codigo.split()).upper()
    if texto.startswith(PREFIXO_CODIGO):
        texto = texto[len(PREFIXO_CODIGO) :]
    partes = texto.split(".")
    if len(partes) != 2:
        return None
    try:
        mensagem = _de_b32(partes[0])
        assinatura = _de_b32(partes[1])
        corpo = json.loads(mensagem.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(corpo, dict) or corpo.get("plano") != "comercios":
        return None
    return corpo, mensagem, assinatura


def ativar_com_codigo(
    codigo: object,
    *,
    pasta: Path | None = None,
    agora: datetime | None = None,
    chave_publica_hex: str = CHAVE_PUBLICA_HEX,
) -> dict[str, Any]:
    """Confere o código e libera o plano por 30 dias (somando ao que já resta).

    Devolve ``{"ok": bool, "mensagem": str, ...status}``; nunca levanta exceção.
    É aqui que uma confirmação automática de pagamento vai entrar no futuro:
    confirmou o Pix, chama esta mesma ativação.
    """
    momento = agora or datetime.now()
    lido = _ler_codigo(codigo)
    if lido is None:
        return {
            "ok": False,
            "mensagem": "Esse código não parece válido. Confira se copiou inteiro.",
            **status_plano(pasta=pasta, agora=momento),
        }
    corpo, mensagem, assinatura = lido
    publica = bytes.fromhex(chave_publica_hex)
    if not ed25519_puro.conferir(publica, mensagem, assinatura):
        return {
            "ok": False,
            "mensagem": "Código inválido: a assinatura não confere.",
            **status_plano(pasta=pasta, agora=momento),
        }
    try:
        usar_ate = datetime.fromisoformat(str(corpo.get("usar_ate", "")))
        dias = int(corpo.get("dias", DIAS_DO_PLANO))
    except (TypeError, ValueError):
        return {
            "ok": False,
            "mensagem": "Código inválido.",
            **status_plano(pasta=pasta, agora=momento),
        }
    if momento.date() > usar_ate.date():
        return {
            "ok": False,
            "mensagem": "Esse código venceu antes de ser usado. Peça um novo após o pagamento.",
            **status_plano(pasta=pasta, agora=momento),
        }
    if not (1 <= dias <= 366):
        return {
            "ok": False,
            "mensagem": "Código inválido.",
            **status_plano(pasta=pasta, agora=momento),
        }
    estado = carregar(pasta)
    codigo_id = str(corpo.get("id", ""))
    if codigo_id and codigo_id in estado["plano"]["codigos_usados"]:
        return {
            "ok": False,
            "mensagem": "Esse código já foi usado neste computador.",
            **status_plano(pasta=pasta, agora=momento),
        }
    atual = plano_ativo_ate(estado)
    base = atual if atual is not None and atual > momento else momento
    novo_ate = base + timedelta(days=dias)
    estado["plano"]["ativo_ate"] = novo_ate.isoformat(timespec="seconds")
    if codigo_id:
        estado["plano"]["codigos_usados"].append(codigo_id)
    if not salvar(estado, pasta):
        return {
            "ok": False,
            "mensagem": "Não consegui salvar a ativação. Tente de novo.",
            **status_plano(pasta=pasta, agora=momento),
        }
    return {
        "ok": True,
        "mensagem": f"Plano Comércios ativado! Vale até {novo_ate.strftime('%d/%m/%Y')}.",
        **status_plano(pasta=pasta, agora=momento),
    }
