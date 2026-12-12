"""Integracoes configuradas pela pessoa: Alexa, agenda, e-mail, aparelhos e favoritos.

Tudo fica em ``integracoes.json`` na pasta de dados do usuario
(``%APPDATA%\\Jarvis``), a mesma pasta protegida das chaves: os enderecos de
gatilho da Alexa e o link secreto da agenda contem segredo, entao nunca sao
mostrados inteiros na tela nem escritos em log.

Formato (todas as secoes opcionais)::

    {
      "alexa_comandos": {"ligar a luz do quarto": "https://api.voicemonkey.io/..."},
      "agenda_ics_url": "https://calendar.google.com/calendar/ical/.../basic.ics",
      "email": {"servidor": "imap.gmail.com", "porta": 993, "usuario": "voce@gmail.com"},
      "aparelhos": {"pc do quarto": {"mac": "AA:BB:CC:DD:EE:FF", "url": "http://192.168.0.10"}},
      "favoritos": {"youtube": "https://youtube.com"}
    }

A senha de app do e-mail NAO fica aqui: vai para o ``.env`` do usuario
(``EMAIL_SENHA_APP``), como as outras chaves.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from jarvis import dados

logger = logging.getLogger(__name__)

ARQUIVO = "integracoes.json"
NOME_MAX = 60
URL_MAX = 500
ITENS_MAX = 50
_MAC = re.compile(r"^([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}$")
_SERVIDOR = re.compile(r"^[A-Za-z0-9.-]{3,100}$")

PADRAO: dict[str, Any] = {
    "alexa_comandos": {},
    "agenda_ics_url": "",
    "email": {"servidor": "", "porta": 993, "usuario": ""},
    "aparelhos": {},
    "favoritos": {},
}


def _nome(valor: object) -> str:
    texto = " ".join(str(valor).split()).strip().lower() if isinstance(valor, str) else ""
    return texto[:NOME_MAX]


def url_https(valor: object) -> str | None:
    """URL https valida (sem espacos) ou None. Usada em Alexa e agenda."""
    if not isinstance(valor, str):
        return None
    texto = valor.strip()
    if not texto or len(texto) > URL_MAX or any(c.isspace() or ord(c) < 32 for c in texto):
        return None
    partes = urlsplit(texto)
    if partes.scheme != "https" or not partes.hostname:
        return None
    return texto


def url_local_ou_web(valor: object) -> str | None:
    """URL http/https valida (aparelho da rede local ou site favorito) ou None."""
    if not isinstance(valor, str):
        return None
    texto = valor.strip()
    if not texto or len(texto) > URL_MAX or any(c.isspace() or ord(c) < 32 for c in texto):
        return None
    partes = urlsplit(texto)
    if partes.scheme not in {"http", "https"} or not partes.hostname:
        return None
    if partes.username or partes.password:
        return None
    return texto


def mac_valido(valor: object) -> str | None:
    """MAC normalizado ``AA:BB:CC:DD:EE:FF`` ou None."""
    if not isinstance(valor, str) or not _MAC.match(valor.strip()):
        return None
    return valor.strip().upper().replace("-", ":")


def normalizar(bruto: object) -> dict[str, Any]:
    """Modelo completo e seguro a partir de qualquer entrada (invalido = vazio)."""
    resultado: dict[str, Any] = {
        "alexa_comandos": {},
        "agenda_ics_url": "",
        "email": {"servidor": "", "porta": 993, "usuario": ""},
        "aparelhos": {},
        "favoritos": {},
    }
    if not isinstance(bruto, dict):
        return resultado
    comandos = bruto.get("alexa_comandos")
    if isinstance(comandos, dict):
        for nome, url in list(comandos.items())[:ITENS_MAX]:
            nome_limpo, url_limpa = _nome(nome), url_https(url)
            if nome_limpo and url_limpa:
                resultado["alexa_comandos"][nome_limpo] = url_limpa
    resultado["agenda_ics_url"] = url_https(bruto.get("agenda_ics_url")) or ""
    email = bruto.get("email")
    if isinstance(email, dict):
        servidor = email.get("servidor")
        usuario = email.get("usuario")
        porta = email.get("porta")
        resultado["email"] = {
            "servidor": servidor.strip().lower()
            if isinstance(servidor, str) and _SERVIDOR.match(servidor.strip())
            else "",
            "porta": porta if isinstance(porta, int) and 1 <= porta <= 65535 else 993,
            "usuario": usuario.strip()[:120]
            if isinstance(usuario, str) and "@" in usuario and not any(c.isspace() for c in usuario)
            else "",
        }
    aparelhos = bruto.get("aparelhos")
    if isinstance(aparelhos, dict):
        for nome, info in list(aparelhos.items())[:ITENS_MAX]:
            nome_limpo = _nome(nome)
            if not nome_limpo or not isinstance(info, dict):
                continue
            resultado["aparelhos"][nome_limpo] = {
                "mac": mac_valido(info.get("mac")) or "",
                "url": url_local_ou_web(info.get("url")) or "",
            }
    favoritos = bruto.get("favoritos")
    if isinstance(favoritos, dict):
        for nome, url in list(favoritos.items())[:ITENS_MAX]:
            nome_limpo, url_limpa = _nome(nome), url_local_ou_web(url)
            if nome_limpo and url_limpa:
                resultado["favoritos"][nome_limpo] = url_limpa
    return resultado


def carregar(pasta: Path | None = None) -> dict[str, Any]:
    """Integracoes atuais, sempre no modelo completo."""
    return normalizar(dados.ler(ARQUIVO, {}, pasta))


def salvar(parcial: object, pasta: Path | None = None) -> bool:
    """Mescla as secoes de ``parcial`` com o que ja existe e grava (validando tudo).

    Secao presente substitui a secao inteira (a tela manda a lista completa);
    secao ausente fica como esta. Valores invalidos sao descartados na
    normalizacao, nunca gravados crus.
    """
    if not isinstance(parcial, dict):
        return False
    atual = carregar(pasta)
    for secao in PADRAO:
        if secao in parcial:
            atual[secao] = parcial[secao]
    return dados.gravar(ARQUIVO, normalizar(atual), pasta)
