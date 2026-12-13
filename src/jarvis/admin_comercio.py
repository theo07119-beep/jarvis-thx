"""Painel do administrador do Plano Comércios (só no computador do criador).

Protegido por senha definida pelo criador (hash PBKDF2 local, nunca no repo).
Guarda, em ``admin_comercio.json`` na pasta de dados do app:
- o hash da senha do painel;
- a chave privada de assinatura importada uma vez pelo criador (só neste PC,
  para gerar códigos; ela nunca entra no app publicado nem no repositório);
- o registro de códigos gerados: nome/empresa informada, data e validade —
  é a lista de quem comprou e quantos códigos do plano estão válidos.

"Quantas pessoas estão online no Jarvis" NÃO existe nesta versão: isso exige
servidor e telemetria com consentimento de quem usa (fase 2). Aqui o número é
o de códigos gerados ainda válidos, sem fingir que é gente online.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from jarvis import comercio, dados, ed25519_puro

logger = logging.getLogger(__name__)

ARQUIVO = "admin_comercio.json"
ITERACOES_PBKDF2 = 200_000
PADRAO: dict[str, Any] = {"senha": None, "chave_privada_hex": "", "codigos": []}

# O painel nao fica exposto na interface: ele so aparece quando o criador
# pede por voz/texto ("entra no painel de admin"). A ferramenta de voz levanta
# esta solicitacao e a janela, ao consumi-la, mostra o pedido de senha.
_trava_solicitacao = threading.Lock()
_solicitacao_abertura = False


def solicitar_abertura() -> None:
    """Registra o pedido de abertura feito por voz/texto (comando do criador)."""
    global _solicitacao_abertura
    with _trava_solicitacao:
        _solicitacao_abertura = True


def consumir_solicitacao() -> bool:
    """True (uma unica vez) se houve pedido de abertura aguardando a janela."""
    global _solicitacao_abertura
    with _trava_solicitacao:
        pedido = _solicitacao_abertura
        _solicitacao_abertura = False
        return pedido


def carregar(pasta: Path | None = None) -> dict[str, Any]:
    bruto = dados.ler(ARQUIVO, PADRAO, pasta=pasta)
    if not isinstance(bruto, dict):
        return json.loads(json.dumps(PADRAO))
    estado = json.loads(json.dumps(PADRAO))
    if isinstance(bruto.get("senha"), dict):
        estado["senha"] = bruto["senha"]
    if isinstance(bruto.get("chave_privada_hex"), str):
        estado["chave_privada_hex"] = bruto["chave_privada_hex"]
    if isinstance(bruto.get("codigos"), list):
        estado["codigos"] = [c for c in bruto["codigos"] if isinstance(c, dict)]
    return estado


def _salvar(estado: dict[str, Any], pasta: Path | None = None) -> bool:
    return dados.gravar(ARQUIVO, estado, pasta=pasta)


def _hash_senha(senha: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), salt, ITERACOES_PBKDF2).hex()


def configurado(pasta: Path | None = None) -> bool:
    """True se o painel já tem senha definida neste computador."""
    return isinstance(carregar(pasta).get("senha"), dict)


def definir_senha(
    senha: object, chave_privada_hex: object, *, pasta: Path | None = None
) -> dict[str, Any]:
    """Primeira configuração: define a senha e importa a chave privada do criador.

    A chave é conferida contra a chave pública embutida no app: chave errada não
    entra. Depois de configurado, trocar exige apagar o arquivo de dados.
    """
    if configurado(pasta):
        return {"ok": False, "mensagem": "O painel já está configurado neste computador."}
    texto_senha = senha if isinstance(senha, str) else ""
    if len(texto_senha) < 6:
        return {"ok": False, "mensagem": "A senha do painel precisa ter pelo menos 6 caracteres."}
    chave = "".join(str(chave_privada_hex or "").split()).lower()
    try:
        segredo = bytes.fromhex(chave)
    except ValueError:
        return {"ok": False, "mensagem": "Chave privada inválida."}
    if (
        len(segredo) != 32
        or ed25519_puro.chave_publica(segredo).hex() != comercio.CHAVE_PUBLICA_HEX
    ):
        return {"ok": False, "mensagem": "Essa chave não é a chave do criador deste Jarvis."}
    salt = secrets.token_bytes(16)
    estado = carregar(pasta)
    estado["senha"] = {"salt": salt.hex(), "hash": _hash_senha(texto_senha, salt)}
    estado["chave_privada_hex"] = chave
    if not _salvar(estado, pasta):
        return {"ok": False, "mensagem": "Não consegui salvar a configuração do painel."}
    return {"ok": True, "mensagem": "Painel do administrador configurado."}


def conferir_senha(senha: object, *, pasta: Path | None = None) -> bool:
    estado = carregar(pasta)
    guardada = estado.get("senha")
    if not isinstance(guardada, dict) or not isinstance(senha, str):
        return False
    try:
        salt = bytes.fromhex(str(guardada.get("salt", "")))
    except ValueError:
        return False
    return hmac.compare_digest(_hash_senha(senha, salt), str(guardada.get("hash", "")))


def resumo(*, pasta: Path | None = None, agora: datetime | None = None) -> dict[str, Any]:
    """Quem comprou (códigos gerados) e quantos estão válidos agora."""
    momento = agora or datetime.now()
    codigos = carregar(pasta)["codigos"]
    ativos = 0
    lista = []
    for codigo in codigos:
        validade = str(codigo.get("validade_ate", ""))
        try:
            valida = datetime.fromisoformat(validade) > momento
        except ValueError:
            valida = False
        ativos += 1 if valida else 0
        lista.append(
            {
                "nome": str(codigo.get("nome", "")),
                "data": str(codigo.get("data", "")),
                "validade_ate": validade,
                "valido": valida,
            }
        )
    lista.sort(key=lambda c: c["data"], reverse=True)
    return {
        "configurado": configurado(pasta),
        "codigos_gerados": len(codigos),
        "codigos_validos": ativos,
        "vendas": lista[:100],
    }


def gerar_codigo(
    nome_empresa: object,
    *,
    pasta: Path | None = None,
    agora: datetime | None = None,
    dias: int = comercio.DIAS_DO_PLANO,
) -> dict[str, Any]:
    """Gera um código de 30 dias e registra a venda (nome/empresa, data, validade)."""
    momento = agora or datetime.now()
    estado = carregar(pasta)
    chave = estado.get("chave_privada_hex") or ""
    if not chave:
        return {"ok": False, "mensagem": "Configure o painel com a chave do criador primeiro."}
    nome = " ".join(str(nome_empresa or "").split())[:120] or "sem nome informado"
    codigo_id = secrets.token_hex(6)
    codigo = comercio.gerar_codigo(
        bytes.fromhex(chave), dias=dias, agora=momento, codigo_id=codigo_id
    )
    validade = momento + timedelta(days=dias)
    estado["codigos"].append(
        {
            "id": codigo_id,
            "nome": nome,
            "data": momento.isoformat(timespec="seconds"),
            "validade_ate": validade.isoformat(timespec="seconds"),
            "dias": dias,
        }
    )
    if not _salvar(estado, pasta):
        return {"ok": False, "mensagem": "Não consegui registrar a venda. Código não gerado."}
    return {
        "ok": True,
        "mensagem": f"Código gerado para {nome}, válido por {dias} dias após a ativação.",
        "codigo": codigo,
        **resumo(pasta=pasta, agora=momento),
    }
