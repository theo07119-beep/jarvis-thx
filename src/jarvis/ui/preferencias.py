"""Preferencias do Jarvis guardadas fora da pasta do projeto (nada secreto fica aqui).

Chaves: ``visual``, ``voz``, ``nome``, ``fone`` (bool), ``modo_youtube`` (bool),
``canal_youtube`` (endereco do canal de quem usa; "" = nao configurado),
``atualizacao_automatica`` (bool, padrao ligado: procura versao nova ao abrir),
``palmas`` (bool, padrao desligado: acordar com duas palmas na bandeja),
``palmas_sensibilidade`` ("baixa"|"media"|"alta"),
``iniciar_com_windows`` (bool, padrao desligado),
``camera`` (bool, padrao desligado: o Jarvis enxerga pela webcam),
``camera_qualidade`` ("leve" padrao | "normal": peso da webcam),
``tema_cor`` (um de ``TEMAS_COR``; padrao "azul"), ``perfil_voz`` (id de
``jarvis.vozes.PERFIS_VOZ`` ou "" = voz avulsa, sem perfil),
``configurado`` (bool), ``elevenlabs_voz_nome``, ``fonte_voz`` e ``permissoes`` (veja
``jarvis.tools.permissoes``).
As chaves de API ficam no ``.env`` da mesma pasta (veja ``jarvis.armazenamento``).

O arquivo fica em ``%APPDATA%\\Jarvis\\preferencias.json`` no Windows e em
``~/.config/jarvis/preferencias.json`` nos outros sistemas. Ele e pequeno, em JSON, e pode
ganhar outras chaves no futuro: salvar uma preferencia nunca apaga as outras.

Nenhuma funcao daqui levanta excecao: erro de disco vira log + valor seguro
(``{}`` ao carregar, ``False`` ao salvar). A interface nunca pode derrubar o assistente.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
import tempfile
import unicodedata
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)

# Lista oficial dos visuais (um arquivo ui/visuais/<id>.js para cada um). A ordem e a da tela
# de escolha. "galaxia" (Galaxia Neural) e o visual de entrada: a janela abre nele quando nada
# foi escolhido. "globo" (o orb original) e o mais simples e fica como reserva quando um visual
# falha (isso e feito no orb.html).
VISUAIS: tuple[str, ...] = (
    "galaxia",
    "globo",
    "cortex",
    "reator",
    "holograma",
    "mapa",
    "esfera",
    "aura",
    "cerebro",
    "onda",
    "aurora",
    "codigo",
    "aneis",
    "nebula",
    "cristal",
    "mar",
    "cometa",
    "prisma",
    "duplo",
    "estrelas",
    "pessoinha",
)
VISUAL_PADRAO = "galaxia"

# Temas de cor da janela (lista fechada; a ferramenta de voz mudar_tema_cor so
# salva um destes ids e a janela aplica). "azul" e o padrao Jarvis.
TEMAS_COR: tuple[str, ...] = (
    "azul",
    "verde",
    "roxo",
    "vermelho",
    "dourado",
    "rosa",
    "ferro",
    "oceano",
    "claro",
)
TEMA_COR_PADRAO = "azul"

ARQUIVO = "preferencias.json"
ARQUIVO_MAX_BYTES = 256 * 1024  # o normal e menos de 1 KB
CHAVE_VISUAL = "visual"
CHAVE_VOZ = "voz"
CHAVE_NOME = "nome"
CHAVE_FONE = "fone"
CHAVE_MODO_YOUTUBE = "modo_youtube"
CHAVE_CANAL_YOUTUBE = "canal_youtube"
CHAVE_ATUALIZACAO_AUTOMATICA = "atualizacao_automatica"
CHAVE_PALMAS = "palmas"
CHAVE_PALMAS_SENSIBILIDADE = "palmas_sensibilidade"
CHAVE_INICIAR_COM_WINDOWS = "iniciar_com_windows"
CHAVE_CAMERA = "camera"
CHAVE_CONFIGURADO = "configurado"
CHAVE_ELEVENLABS_VOZ_NOME = "elevenlabs_voz_nome"
CHAVE_FONTE_VOZ = "fonte_voz"
FONTES_VOZ: tuple[str, ...] = ("google", "elevenlabs")
CHAVE_PERMISSOES = "permissoes"
CHAVE_PROVEDOR_TEXTO = "provedor_texto"
CHAVE_MODELO_TEXTO = "modelo_texto"
CHAVE_CIDADE = "cidade"
CHAVE_CAMERA_INDICE = "camera_indice"
CHAVE_CAMERA_QUALIDADE = "camera_qualidade"  # "leve" (padrao, PC fraco) | "normal"
CHAVE_TRADUTOR_DE = "tradutor_de"
CHAVE_TRADUTOR_PARA = "tradutor_para"
CHAVE_TEMA_COR = "tema_cor"
CHAVE_PERFIL_VOZ = "perfil_voz"
CHAVE_BARRINHA = "modo_barrinha"  # padrao LIGADO: nasce barrinha no topo (estilo Kobi)
CHAVE_PESSOINHA = "pessoinha"
PESSOINHA_PADRAO = {
    "roupa_cor": "#2363EB", "roupa_estilo": "moletom", "cabelo": "espetado",
    "pele": "#F2C29B", "gesto": "animado",
}
PESSOINHA_OPCOES = {
    "roupa_estilo": ("moletom", "camisa", "terno", "heroi"),
    "cabelo": ("espetado", "liso", "cacheado", "bone", "careca"),
    "gesto": ("animado", "calmo", "engracado"),
}


def barrinha_ligada(caminho: Path | None = None) -> bool:
    """Modo barrinha: ligado por padrao; so desliga se a pessoa desmarcar."""
    return carregar(caminho).get(CHAVE_BARRINHA, True) is not False


def pessoinha_valida(dados: object) -> dict[str, str] | None:
    if not isinstance(dados, dict):
        return None
    saida = dict(PESSOINHA_PADRAO)
    for chave, opcoes in PESSOINHA_OPCOES.items():
        if chave in dados:
            if dados[chave] not in opcoes:
                return None
            saida[chave] = dados[chave]
    for chave in ("roupa_cor", "pele"):
        if chave in dados:
            valor = dados[chave]
            if not (isinstance(valor, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", valor)):
                return None
            saida[chave] = valor
    return saida


def pessoinha_inicial(caminho: Path | None = None) -> dict[str, str]:
    return pessoinha_valida(carregar(caminho).get(CHAVE_PESSOINHA)) or dict(PESSOINHA_PADRAO)
NOME_MAX = 40


def caminho_preferencias() -> Path:
    """Devolve o caminho do arquivo de preferencias conforme o sistema operacional."""
    if sys.platform == "win32":
        appdata = os.getenv("APPDATA", "").strip()
        base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
        return base / "Jarvis" / ARQUIVO
    xdg = os.getenv("XDG_CONFIG_HOME", "").strip()
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "jarvis" / ARQUIVO


def visual_valido(id_visual: object) -> bool:
    """Diz se ``id_visual`` e um dos ids de ``VISUAIS``."""
    return isinstance(id_visual, str) and id_visual in VISUAIS


def tema_cor_valido(id_tema: object) -> bool:
    """Diz se ``id_tema`` e um dos ids de ``TEMAS_COR``."""
    return isinstance(id_tema, str) and id_tema in TEMAS_COR


def salvar_tema_cor(id_tema: object, caminho: Path | None = None) -> bool:
    """Salva o tema de cor escolhido, preservando as outras chaves do arquivo.

    Returns:
        True se salvou; False se o id for invalido ou a gravacao falhar.
    """
    if not tema_cor_valido(id_tema):
        logger.warning("tema de cor desconhecido, nao salvei: %r", id_tema)
        return False
    if not atualizar({CHAVE_TEMA_COR: id_tema}, caminho):
        return False
    logger.info("tema de cor salvo: %s", id_tema)
    return True


def tema_cor_inicial(caminho: Path | None = None) -> str:
    """Tema de cor ao abrir a janela: o salvo, se valido; senao ``TEMA_COR_PADRAO``."""
    salvo = carregar(caminho).get(CHAVE_TEMA_COR)
    return salvo if tema_cor_valido(salvo) else TEMA_COR_PADRAO


def carregar(caminho: Path | None = None) -> dict[str, Any]:
    """Le as preferencias salvas.

    Args:
        caminho: arquivo a ler; None usa ``caminho_preferencias()``.

    Returns:
        O conteudo do arquivo; ``{}`` se ele nao existir, estiver corrompido ou nao puder ser lido.
    """
    try:
        arquivo = caminho or caminho_preferencias()
        if not arquivo.exists():
            return {}
        # E lido a cada acao (permissoes): arquivo enorme vale como corrompido, sem ler tudo.
        with arquivo.open("rb") as entrada:
            bruto = entrada.read(ARQUIVO_MAX_BYTES + 1)
        if len(bruto) > ARQUIVO_MAX_BYTES:
            logger.warning("arquivo de preferencias grande demais; usando o padrao")
            return {}
        dados = json.loads(bruto.decode("utf-8-sig"))  # aceita BOM (Bloco de Notas)
    except (OSError, ValueError, RuntimeError):
        logger.warning("nao consegui ler as preferencias; usando o padrao", exc_info=True)
        return {}
    if not isinstance(dados, dict):
        logger.warning("arquivo de preferencias com formato inesperado; usando o padrao")
        return {}
    return dados


def nome_valido(nome: object) -> bool:
    """Diz se ``nome`` serve como "Como devo te chamar?": texto curto, sem quebra de linha.

    Vazio vale (o nome e opcional). Ate ``NOME_MAX`` caracteres depois de tirar os espacos das
    pontas; nenhum caractere de controle (quebra de linha, tab, nulo, separadores Unicode).
    """
    if not isinstance(nome, str):
        return False
    limpo = nome.strip()
    if len(limpo) > NOME_MAX:
        return False
    # "Cs": metade de emoji (o texto foi cortado no meio). O ZWJ (U+200D) e Cf, mas so junta
    # emojis (ex.: familia), entao e aceito.
    return not any(
        unicodedata.category(caractere) in {"Cc", "Cf", "Cs", "Zl", "Zp"} and caractere != "\u200d"
        for caractere in limpo
    )


CANAL_YOUTUBE_MAX = 200
_HANDLE_CANAL = re.compile(r"^[A-Za-z0-9._-]{3,30}$")
_CAMINHO_CANAL = re.compile(r"^/(@[A-Za-z0-9._-]{3,30}|channel/[\w-]+|c/[\w.-]+|user/[\w.-]+)/?$")
_HOSTS_CANAL = frozenset({"youtube.com", "www.youtube.com", "m.youtube.com"})


def normalizar_canal_youtube(valor: object) -> str | None:
    """Endereco do canal pronto para abrir: URL completa, ``""`` (vazio) ou None (invalido).

    Aceita o que a pessoa costuma colar: ``"@seucanal"``, ``"seucanal"``,
    ``"youtube.com/@seucanal"`` e a URL completa (tambem ``/channel/UC...`` e ``/c/nome``).
    Qualquer outro site, texto com espacos ou handle fora do padrao do YouTube e recusado.
    """
    if valor is None:
        return ""
    if not isinstance(valor, str):
        return None
    texto = valor.strip()
    if not texto:
        return ""
    if len(texto) > CANAL_YOUTUBE_MAX or any(
        caractere.isspace() or ord(caractere) < 32 for caractere in texto
    ):
        return None
    handle = texto[1:] if texto.startswith("@") else texto
    if _HANDLE_CANAL.match(handle):
        return f"https://youtube.com/@{handle}"
    candidato = texto
    if candidato.lower().startswith(("youtube.com/", "www.youtube.com/", "m.youtube.com/")):
        candidato = "https://" + candidato
    partes = urlsplit(candidato)
    if (
        partes.scheme in {"http", "https"}
        and partes.hostname in _HOSTS_CANAL
        and partes.username is None
        and partes.port is None
        and _CAMINHO_CANAL.match(partes.path)
    ):
        return "https://youtube.com" + partes.path.rstrip("/")
    return None


def atualizar(alteracoes: dict[str, Any], caminho: Path | None = None) -> bool:
    """Grava as chaves de ``alteracoes`` no arquivo, preservando as outras.

    A escrita e atomica (arquivo temporario na mesma pasta + ``os.replace``): se o
    computador desligar no meio, o arquivo antigo continua inteiro. Quem chama valida os
    valores; aqui so se garante que da para gravar em JSON.

    Args:
        alteracoes: chaves e valores a gravar (valor None apaga a chave).
        caminho: arquivo a gravar; None usa ``caminho_preferencias()``.

    Returns:
        True se salvou; False se a gravacao falhar.
    """
    temporario: str | None = None
    try:
        arquivo = caminho or caminho_preferencias()
        dados = carregar(arquivo)
        for chave, valor in alteracoes.items():
            if valor is None:
                dados.pop(chave, None)
            else:
                dados[chave] = valor
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        descritor, temporario = tempfile.mkstemp(
            prefix=".preferencias-", suffix=".tmp", dir=arquivo.parent
        )
        with os.fdopen(descritor, "w", encoding="utf-8") as saida:
            json.dump(dados, saida, ensure_ascii=False, indent=2)
            saida.flush()
            os.fsync(saida.fileno())
        os.replace(temporario, arquivo)
        temporario = None
    except (OSError, ValueError, TypeError, RuntimeError):
        logger.warning("nao consegui salvar as preferencias %s", sorted(alteracoes), exc_info=True)
        return False
    finally:
        if temporario is not None:
            try:
                os.unlink(temporario)
            except OSError:
                pass
    return True


def salvar_visual(id_visual: object, caminho: Path | None = None) -> bool:
    """Salva o visual escolhido, preservando as outras chaves do arquivo.

    Args:
        id_visual: id do visual (precisa estar em ``VISUAIS``).
        caminho: arquivo a gravar; None usa ``caminho_preferencias()``.

    Returns:
        True se salvou; False se o id for invalido ou a gravacao falhar.
    """
    if not visual_valido(id_visual):
        logger.warning("visual desconhecido, nao salvei: %r", id_visual)
        return False
    if not atualizar({CHAVE_VISUAL: id_visual}, caminho):
        return False
    logger.info("visual salvo: %s", id_visual)
    return True


def visual_inicial(forcado: str = "", caminho: Path | None = None) -> str | None:
    """Decide o visual ao abrir a janela.

    Ordem: ``JARVIS_VISUAL`` do .env (``forcado``) se for valido; senao a preferencia salva;
    senao None, que significa "nada escolhido ainda" (a janela abre no ``VISUAL_PADRAO``).

    Args:
        forcado: valor de ``Settings.visual`` (vazio = nao forcado).
        caminho: arquivo de preferencias; None usa ``caminho_preferencias()``.

    Returns:
        O id do visual ou None.
    """
    if forcado:
        if visual_valido(forcado):
            return forcado
        logger.warning("JARVIS_VISUAL=%r nao existe; opcoes: %s", forcado, ", ".join(VISUAIS))
    salvo = carregar(caminho).get(CHAVE_VISUAL)
    return salvo if visual_valido(salvo) else None


def carregar_permissoes(caminho: Path | None = None) -> dict[str, Any]:
    """Permissoes atuais, sempre completas e validas (sem chave/corrompido = tudo desligado).

    Le o arquivo a cada chamada: a checagem das ferramentas usa esta funcao NA HORA da
    chamada, entao mudar no painel vale na hora.

    Args:
        caminho: arquivo de preferencias; None usa ``caminho_preferencias()``.
    """
    from jarvis.tools import permissoes

    return permissoes.normalizar(carregar(caminho).get(CHAVE_PERMISSOES))


def salvar_permissoes(dados: object, caminho: Path | None = None) -> bool:
    """Valida e grava as permissoes (gravacao atomica, preservando as outras chaves).

    Args:
        dados: modelo de ``jarvis.tools.permissoes`` (valor invalido = nao salva).
        caminho: arquivo a gravar; None usa ``caminho_preferencias()``.

    Returns:
        True se salvou; False se os dados forem invalidos ou a gravacao falhar.
    """
    from jarvis.tools import permissoes

    validas = permissoes.validar(dados)
    if validas is None:
        logger.warning("permissoes invalidas, nao salvei")
        return False
    # Compatibilidade: pagina antiga manda o modelo sem a chave "tela" (validar
    # aceita como desligada). Gravar assim desligaria em silencio uma tela que a
    # pessoa ligou; sem a chave no pedido, vale o que ja estava salvo.
    if isinstance(dados, Mapping) and permissoes.CHAVE_TELA not in dados:
        validas[permissoes.CHAVE_TELA] = carregar_permissoes(caminho)[permissoes.CHAVE_TELA]
    if not atualizar({CHAVE_PERMISSOES: validas}, caminho):
        return False
    logger.info("permissoes salvas: %s", validas)
    return True
