"""Painel de Admin do criador (0.20.0): so neste PC, protegido por senha.

O Theo (criador) usa o painel para gerar codigos do Plano Pro, listar os que
ja gerou, revogar e ver estatisticas desta instalacao. Tudo fica na pasta de
dados DESTE computador (``%APPDATA%\\Jarvis\\admin.json``):

- a senha do painel guardada so como hash (PBKDF2), nunca em texto;
- a chave privada que assina os codigos (importada uma vez pelo criador ou
  gerada aqui para uma versao futura) — ela NUNCA vai para o repositorio;
- o registro dos codigos gerados e a lista de revogados deste PC.

Limite honesto (mostrado na tela): sem servidor, revogar aqui nao alcanca um
codigo ja ativado em outro PC; vale para codigos ainda nao usados que forem
conferidos com esta lista e para o registro do criador.

Nada aqui levanta excecao para quem chama.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import secrets
import time
from pathlib import Path
from typing import Any

from jarvis import ed25519_puro, planos

logger = logging.getLogger(__name__)

ARQUIVO_ADMIN = "admin.json"
_ITERACOES = 200_000
SENHA_MIN = 6


def _caminho(pasta: Path | None = None) -> Path:
    if pasta is not None:
        return pasta / ARQUIVO_ADMIN
    from jarvis.armazenamento import pasta_usuario

    return pasta_usuario() / ARQUIVO_ADMIN


def _ler(pasta: Path | None = None) -> dict[str, Any]:
    try:
        dados = json.loads(_caminho(pasta).read_text(encoding="utf-8-sig"))
        return dados if isinstance(dados, dict) else {}
    except (OSError, ValueError):
        return {}


def _gravar(dados: dict[str, Any], pasta: Path | None = None) -> bool:
    try:
        caminho = _caminho(pasta)
        caminho.parent.mkdir(parents=True, exist_ok=True)
        temporario = caminho.with_suffix(".tmp")
        temporario.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
        temporario.replace(caminho)
        return True
    except OSError:
        logger.warning("nao consegui gravar o admin.json", exc_info=True)
        return False


def _hash_senha(senha: str, sal: bytes) -> str:
    derivado = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), sal, _ITERACOES)
    return base64.b32encode(derivado).decode("ascii")


def senha_definida(pasta: Path | None = None) -> bool:
    return bool(_ler(pasta).get("senha_hash"))


def definir_senha(senha: object, pasta: Path | None = None) -> tuple[bool, str]:
    """Define (ou troca) a senha do painel. So o hash fica guardado."""
    if not isinstance(senha, str) or len(senha) < SENHA_MIN:
        return False, f"A senha do painel precisa de pelo menos {SENHA_MIN} caracteres."
    dados = _ler(pasta)
    sal = secrets.token_bytes(16)
    dados["senha_sal"] = base64.b32encode(sal).decode("ascii")
    dados["senha_hash"] = _hash_senha(senha, sal)
    if not _gravar(dados, pasta):
        return False, "Não consegui salvar a senha no disco."
    return True, "Senha do painel definida. Guarde bem: sem ela o painel não abre."


def senha_correta(senha: object, pasta: Path | None = None) -> bool:
    dados = _ler(pasta)
    guardado = dados.get("senha_hash")
    sal_b32 = dados.get("senha_sal")
    if not isinstance(senha, str) or not guardado or not sal_b32:
        return False
    try:
        sal = base64.b32decode(str(sal_b32))
    except ValueError:
        return False
    return hmac.compare_digest(_hash_senha(senha, sal), str(guardado))


def _semente(dados: dict[str, Any]) -> bytes | None:
    bruto = dados.get("chave_privada")
    if not isinstance(bruto, str) or not bruto.strip():
        return None
    limpo = "".join(bruto.split()).upper()
    limpo += "=" * (-len(limpo) % 8)
    try:
        semente = base64.b32decode(limpo)
    except ValueError:
        return None
    return semente if len(semente) == 32 else None


def chave_configurada(pasta: Path | None = None) -> bool:
    """True se ja ha chave privada do criador neste PC."""
    return _semente(_ler(pasta)) is not None


def chave_confere_com_app(pasta: Path | None = None) -> bool:
    """True se a chave privada daqui assina codigos que ESTE app aceita."""
    semente = _semente(_ler(pasta))
    return semente is not None and (
        ed25519_puro.chave_publica(semente) == planos.CHAVE_PUBLICA_CRIADOR
    )


def importar_chave_privada(chave: object, pasta: Path | None = None) -> tuple[bool, str]:
    """Guarda a chave privada do criador neste PC (nunca vai para o repo)."""
    if not isinstance(chave, str) or not chave.strip():
        return False, "Cole a chave privada do criador primeiro."
    dados = _ler(pasta)
    dados["chave_privada"] = "".join(chave.split()).upper()
    if _semente(dados) is None:
        return False, "Essa chave não tem o formato certo (32 bytes em base32)."
    if not _gravar(dados, pasta):
        return False, "Não consegui salvar a chave no disco."
    if chave_confere_com_app(pasta):
        return True, "Chave do criador guardada neste PC. Já dá para gerar códigos Pro! 🎉"
    return True, (
        "Chave guardada, mas atenção: ela não é a chave desta versão do app, "
        "então os códigos gerados com ela não ativam nesta versão."
    )


def gerar_chave_nova(pasta: Path | None = None) -> tuple[bool, str, str]:
    """Gera um par novo neste PC (para uma versao futura do app).

    Devolve (ok, mensagem, chave_publica_base32). A publica teria que entrar
    no codigo da proxima versao para os codigos valerem nela.
    """
    dados = _ler(pasta)
    semente = ed25519_puro.gerar_semente()
    dados["chave_privada"] = base64.b32encode(semente).decode("ascii")
    if not _gravar(dados, pasta):
        return False, "Não consegui salvar a chave no disco.", ""
    publica = base64.b32encode(ed25519_puro.chave_publica(semente)).decode("ascii")
    return True, "Chave nova gerada e guardada só neste PC.", publica


def gerar_codigo_pro(
    *, dias: int = 365, nome: str = "", pasta: Path | None = None
) -> tuple[bool, str, str]:
    """Gera e registra um codigo Pro. Devolve (ok, mensagem, codigo)."""
    dados = _ler(pasta)
    semente = _semente(dados)
    if semente is None:
        return False, "Primeiro importe a chave privada do criador neste painel.", ""
    if not isinstance(dias, int) or dias < 0 or dias > 3650:
        return False, "Validade inválida: use de 0 (sem validade) a 3650 dias.", ""
    codigo, info = planos.gerar_codigo(semente, dias=dias, nome=nome)
    registro = dados.get("codigos")
    if not isinstance(registro, list):
        registro = []
    registro.append({**info, "codigo": codigo, "revogado": False})
    dados["codigos"] = registro
    if not _gravar(dados, pasta):
        return False, "Gerei o código, mas não consegui registrar no disco.", codigo
    return True, "Código Pro gerado! Copie e mande para a pessoa.", codigo


def listar_codigos(pasta: Path | None = None) -> list[dict[str, Any]]:
    """Codigos gerados neste PC (mais novos primeiro), sem a chave privada."""
    registro = _ler(pasta).get("codigos")
    if not isinstance(registro, list):
        return []
    return [item for item in reversed(registro) if isinstance(item, dict)]


def revogar_codigo(id_codigo: object, pasta: Path | None = None) -> tuple[bool, str]:
    """Marca um codigo como revogado e grava na lista local de revogados."""
    if not isinstance(id_codigo, str) or not id_codigo.strip():
        return False, "Escolha um código para revogar."
    alvo = id_codigo.strip()
    dados = _ler(pasta)
    registro = dados.get("codigos")
    achou = False
    if isinstance(registro, list):
        for item in registro:
            if isinstance(item, dict) and item.get("id") == alvo:
                item["revogado"] = True
                achou = True
    dados["codigos"] = registro if isinstance(registro, list) else []
    if not _gravar(dados, pasta):
        return False, "Não consegui salvar a revogação no disco."
    # Lista que a conferência de códigos lê (planos.ids_revogados).
    pasta_dados = pasta if pasta is not None else _caminho().parent
    revogados = planos.ids_revogados(pasta_dados)
    revogados.add(alvo)
    planos._gravar_json(pasta_dados / planos.ARQUIVO_REVOGADOS, {"revogados": sorted(revogados)})
    if achou:
        return True, (
            "Código revogado neste PC. Atenção: sem servidor, quem já ativou "
            "em outro PC continua com o Pro até o código vencer."
        )
    return True, "Id gravado na lista de revogados deste PC."


def estatisticas(pasta: Path | None = None) -> dict[str, Any]:
    """Numeros desta instalacao para o painel (nada sai do PC)."""
    from jarvis import __version__

    codigos = listar_codigos(pasta)
    agora = time.time()
    ativos = sum(
        1
        for item in codigos
        if not item.get("revogado") and (not item.get("expira") or item["expira"] > agora)
    )
    return {
        "versao": __version__,
        "plano_deste_pc": planos.plano_atual(),
        "codigos_gerados": len(codigos),
        "codigos_ativos": ativos,
        "codigos_revogados": sum(1 for item in codigos if item.get("revogado")),
        "chave_configurada": chave_configurada(pasta),
        "chave_confere_com_app": chave_confere_com_app(pasta),
    }
