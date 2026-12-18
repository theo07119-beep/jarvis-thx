"""API que a pagina da janela chama (``window.pywebview.api``): configuracao do Vértice.

O pywebview expoe ao JavaScript TODO metodo e atributo publico deste objeto. Por isso:
- so existem os metodos publicos da lista do contrato (nomes exatos);
- todo estado interno fica em atributos com ``_`` (o pywebview ignora);
- nenhum metodo levanta excecao para o JS: erro vira ``{"ok": False, "mensagem": ...}``;
- nenhuma chave e devolvida nem registrada em log (so os 4 ultimos caracteres, ``"…abcd"``);
- links abertos so de uma lista FECHADA de nomes (a pagina nunca manda URL).

Chamadas de Python para a pagina (nivel do microfone, aviso de chave) vao pela fila da
``OrbWindow`` (o "despachante"), nunca direto daqui.
"""

from __future__ import annotations

import functools
import importlib
import inspect
import logging
import os
import sys
import threading
import types
import webbrowser
from collections.abc import Callable, Mapping
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol
from urllib.parse import urlsplit

from jarvis import (
    __version__,
    armazenamento,
    atualizacao,
    downloads,
    palmas,
    verificacao,
    vozes,
)
from jarvis import camera as modulo_camera
from jarvis.config import Settings
from jarvis.logging_setup import registrar_segredos
from jarvis.microfone import MSG_EM_USO, TesteMicrofone, tocar_pcm
from jarvis.os_integration import inicializacao
from jarvis.tools import permissoes
from jarvis.ui import preferencias

if TYPE_CHECKING:
    from jarvis.controlador import Controlador

logger = logging.getLogger(__name__)

# Lista FECHADA de destinos de abrir_link. Nenhuma URL vem da pagina. Somente leitura.
LINKS: Mapping[str, str] = types.MappingProxyType(
    {
        "chave_google": "https://aistudio.google.com/apikey",
        "elevenlabs": "https://elevenlabs.io",
        "repositorio": "https://github.com/theo07119-beep/vertice",
        "groq": "https://console.groq.com/keys",
        "openrouter": "https://openrouter.ai/keys",
        "openai": "https://platform.openai.com/api-keys",
        "anthropic": "https://console.anthropic.com/settings/keys",
        "ollama": "https://ollama.com/download",
        "voice_monkey": "https://voicemonkey.io",
        "senha_app_google": "https://myaccount.google.com/apppasswords",
    }
)
# Hosts aceitos por abrir_link (segunda trava: mesmo que LINKS fosse trocado).
HOSTS_LINKS: frozenset[str] = frozenset(
    {
        "aistudio.google.com",
        "elevenlabs.io",
        "github.com",
        "console.groq.com",
        "openrouter.ai",
        "platform.openai.com",
        "console.anthropic.com",
        "ollama.com",
        "voicemonkey.io",
        "myaccount.google.com",
    }
)
PASTAS: tuple[str, ...] = ("pasta_config", "pasta_logs")

# Nomes exatos do contrato (um teste garante que sao os unicos metodos publicos).
METODOS_PUBLICOS: tuple[str, ...] = (
    "abrir_link",
    "abrir_pasta_videos",
    "amostra_voz",
    "aplicar_configuracao",
    "atualizar_agora",
    "briefing_dia",
    "calendario_apagar",
    "calendario_listar",
    "calendario_salvar",
    "camera_alternar",
    "concluir_configuracao",
    "criar_video_agora",
    "downloads_estado",
    "elevenlabs_desligar",
    "elevenlabs_listar_vozes",
    "elevenlabs_salvar",
    "elevenlabs_testar",
    "enviar_texto",
    "estado_config",
    "janela_modo",
    "microfone_iniciar",
    "microfone_mutar",
    "microfone_parar",
    "permissoes_estado",
    "salvar_chave",
    "salvar_conexoes",
    "salvar_permissoes",
    "salvar_preferencias",
    "salvar_visual",
    "testar_chave",
    "testar_conexao",
    "tradutor_alternar",
    "verificar_atualizacao",
)

VOZ_NOME_MAX = 60

MSG_ERRO = "Algo deu errado. Tente de novo; se continuar, veja o log."
MSG_SALVAR_FALHOU = "Não consegui salvar no disco. Confira se há espaço livre e tente de novo."
MSG_SEM_CHAVE = "Falta a chave do Google. Cole e teste a chave antes de continuar."
MSG_CHAVE_DO_PROJETO = (
    "Chave salva. Atenção: o arquivo .env da pasta do projeto tem outra chave, e ela continua "
    "valendo enquanto estiver lá."
)
MSG_PREFS_DO_ENV = (
    "Atenção: o arquivo .env define {variaveis}, e ele continua valendo enquanto estiver lá. "
    "Apague essa linha do .env para usar o que você escolheu aqui."
)
MSG_NOME = "O nome pode ter até 40 letras, numa linha só."
MSG_VOZ = "Escolha uma das vozes da lista."
MSG_FONE = "Opção de fone inválida."
MSG_MODO_YOUTUBE = "Opção de Modo YouTube inválida."
MSG_ATUALIZACAO_AUTOMATICA = "Opção de atualização automática inválida."
MSG_PALMAS = "Opção de acordar com duas palmas inválida."
MSG_PALMAS_SENSIBILIDADE = "Escolha a sensibilidade das palmas: baixa, média ou alta."
MSG_INICIAR_COM_WINDOWS = "Opção de iniciar com o sistema inválida."
MSG_CAMERA = "Opção de câmera inválida."
MSG_MUTE = "Opção de mute inválida."
MSG_INICIAR_COM_WINDOWS_FALHOU = (
    "Não consegui mudar a inicialização com o sistema. Tente de novo; se continuar, veja o log."
)
MSG_CANAL_YOUTUBE = "Confira o endereço do canal: use @seucanal ou o link completo do YouTube."
MSG_FONTE = "Escolha a voz do Google ou a voz do ElevenLabs."
MSG_FONTE_SEM_EL = "Configure a voz do ElevenLabs na aba Voz personalizada antes de ligá-la."
MSG_DADOS = "Dados inválidos."
MSG_AMOSTRA = "amostra indisponível"
MSG_EL_SEM_CHAVE = "Cole a chave do ElevenLabs."
MSG_EL_DO_PROJETO = (
    "A voz do ElevenLabs está definida no arquivo .env da pasta do projeto. Apague as linhas "
    "ELEVENLABS_API_KEY e ELEVENLABS_VOICE_ID de lá para voltar à voz do Google."
)
MSG_EL_PRESA = (
    "Salvei, mas o arquivo .env da pasta do projeto define outra chave ou voz do ElevenLabs, e "
    "ela continua valendo. Apague as linhas ELEVENLABS_API_KEY e ELEVENLABS_VOICE_ID de lá "
    "para usar a voz escolhida aqui."
)
MSG_NAO_INICIOU = "Não consegui iniciar o Vértice. Veja o log."
MSG_PERMISSOES = "Permissões inválidas. Feche e abra a engrenagem de novo."
MSG_PERMISSOES_OK = "Permissões salvas. Já valem agora."
MSG_TEMA_COR = "Escolha um tema de cor da lista."
MSG_PERFIL_VOZ = "Escolha um perfil de voz da lista."
TEXTO_CHAT_MAX = 2000
MSG_TEXTO_VAZIO = "Escreva uma mensagem antes de enviar."
MSG_TEXTO_LONGO = "A mensagem ficou longa demais (máximo de 2000 letras). Encurte um pouco."
MSG_TEXTO_SEM_CHAVE = (
    "Para conversar por texto, primeiro cole sua chave do Google na engrenagem "
    "(aba Chave do Google). Depois é só escrever aqui de novo."
)
MSG_TEXTO_OCUPADO = "Um instante: ainda estou enviando a mensagem anterior."
MSG_TEXTO_FALHOU = "Não consegui enviar a mensagem agora. Confira a conexão e tente de novo."

MSG_CAL_INDISPONIVEL = (
    "O calendário ainda não está disponível nesta versão do Vértice. "
    "Você pode ver a grade, mas os compromissos ainda não são salvos."
)
MSG_CAL_DADOS = "Confira o compromisso: título, data e horários precisam estar certinhos."
MSG_CAL_TITULO = "Dê um título ao compromisso (até 120 letras)."
MSG_CAL_DATA = "Confira a data do compromisso."
MSG_CAL_HORA = "Confira os horários: o fim precisa ser depois do início."
MSG_CAL_ID = "Não achei esse compromisso. Atualize o calendário e tente de novo."
REPETICOES_CAL = ("nenhuma", "diaria", "semanal", "mensal", "anual")


class _Janela(Protocol):
    def on_mic_teste(self, nivel: float) -> None: ...

    def fechar(self) -> None: ...

    def minimizar_canto(self) -> bool: ...

    def abrir_painel(self) -> bool: ...

    def expandir(self) -> bool: ...


def _carregar_padrao() -> Settings:
    settings = Settings.from_env(exigir_chave=False)
    registrar_segredos(settings.api_key, settings.elevenlabs_api_key)
    return settings


def url_segura(url: object) -> bool:
    """True so para ``https://`` de um host da lista ``HOSTS_LINKS`` (sem usuario/senha)."""
    if not isinstance(url, str) or any(ch.isspace() or ord(ch) < 32 for ch in url):
        return False
    partes = urlsplit(url)
    return (
        partes.scheme == "https"
        and partes.hostname in HOSTS_LINKS
        and partes.username is None
        and partes.port is None
    )


def _abrir_url(url: str) -> bool:
    """Abre no navegador padrao; no Windows, se o webbrowser falhar, tenta o shell."""
    if not url_segura(url):
        logger.warning("url fora da lista recusada")
        return False
    if webbrowser.open(url, new=2):
        return True
    if sys.platform == "win32":
        os.startfile(url)  # type: ignore[attr-defined]  # noqa: S606 - so https da lista
        return True
    return False


def _abrir_pasta(pasta: Path) -> bool:
    pasta.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(str(pasta))  # type: ignore[attr-defined]  # noqa: S606 - so pastas nossas
        return True
    return bool(webbrowser.open(pasta.resolve().as_uri()))


def _texto(valor: object) -> str:
    """Texto colado pela pessoa sem espacos/quebras nas pontas; nao-texto vira ``""``."""
    return valor.strip() if isinstance(valor, str) else ""


def _tempo_barrinha(
    prefs: dict[str, Any], chave: str, minimo: int, maximo: int, padrao: int
) -> int:
    valor = preferencias.tempo_barrinha_valido(prefs.get(chave), minimo, maximo)
    return padrao if valor is None else valor


def estado_config(settings: Settings, prefs: dict[str, Any] | None = None) -> dict[str, Any]:
    """Resumo da configuracao para a pagina (``JARVIS_CONFIG.config`` e ``estado_config()``).

    Nunca inclui chaves: so ``chave_final`` (``"…abcd"``).
    """
    if prefs is None:
        prefs = preferencias.carregar()
    voz_nome = prefs.get(preferencias.CHAVE_ELEVENLABS_VOZ_NOME)
    visual = preferencias.visual_inicial(settings.visual) or preferencias.VISUAL_PADRAO
    return {
        "configurado": prefs.get(preferencias.CHAVE_CONFIGURADO) is True,
        "tem_chave": settings.has_api_key,
        "chave_final": armazenamento.final_da_chave(settings.api_key),
        # extra (fora do contrato): "ambiente" | "projeto" | "usuario" | "" — de onde veio a
        # chave; com "projeto"/"ambiente", trocar a chave pela janela nao muda a que vale.
        "chave_origem": settings.api_key_source,
        "voz": settings.voice,
        "nome": settings.user_name,
        "fone": settings.headphones,
        "modo_youtube": settings.modo_youtube,
        "canal_youtube": settings.canal_youtube,
        "atualizacao_automatica": settings.atualizacao_automatica,
        "palmas": settings.palmas,
        "palmas_sensibilidade": settings.palmas_sensibilidade,
        "iniciar_com_windows": settings.iniciar_com_windows,
        "camera": settings.camera,
        "camera_qualidade": settings.camera_qualidade,
        "camera_ativa": False,
        "microfone_mutado": False,
        "visual": visual,
        # Tema de cor da janela (lista fechada) e perfil de voz ("" = voz avulsa).
        "tema_cor": (
            prefs.get(preferencias.CHAVE_TEMA_COR)
            if preferencias.tema_cor_valido(prefs.get(preferencias.CHAVE_TEMA_COR))
            else preferencias.TEMA_COR_PADRAO
        ),
        "perfil_voz": settings.perfil_voz,
        "perfis_voz": vozes.lista_perfis_para_janela(),
        # "google" | "elevenlabs": qual voz o Vértice usa agora (escolha da engrenagem).
        "fonte_voz": "elevenlabs" if settings.uses_elevenlabs else "google",
        "elevenlabs": {
            "ativo": settings.uses_elevenlabs,
            "configurado": settings.elevenlabs_configurado,
            "voz_id": settings.elevenlabs_voice_id,
            "voz_nome": voz_nome if isinstance(voz_nome, str) else "",
            "chave_final": armazenamento.final_da_chave(settings.elevenlabs_api_key),
        },
        # Permissoes salvas (sem chave no arquivo = tudo desligado). Veja permissoes_estado().
        "permissoes": permissoes.normalizar(prefs.get(preferencias.CHAVE_PERMISSOES)),
        "versao": __version__,
        "pasta_config": str(armazenamento.pasta_usuario()),
        "pasta_logs": str(settings.log_file.parent),
        "vozes": vozes.lista_para_janela(),
        # Conexoes (0.16.0): provedores de IA, Alexa, agenda, e-mail, aparelhos,
        # favoritos e tradutor. Nunca inclui chaves nem URLs secretas inteiras:
        # so finais de chave e nomes cadastrados (veja _estado_conexoes).
        "conexoes": _estado_conexoes(settings),
        "downloads": downloads.estado_para_tela(),
        "tradutor_ativo": False,
        "tradutor_de": "português",
        "tradutor_para": "inglês",
        "puxar_assunto": prefs.get("puxar_assunto", True) is not False,
        "modo_barrinha": prefs.get(preferencias.CHAVE_BARRINHA, True) is not False,
        # Tempos do hover da barrinha (ms), ja normalizados com os padroes.
        "barrinha_abrir_ms": _tempo_barrinha(prefs, preferencias.CHAVE_BARRINHA_ABRIR_MS,
            preferencias.BARRINHA_ABRIR_MS_MIN, preferencias.BARRINHA_ABRIR_MS_MAX,
            preferencias.BARRINHA_ABRIR_MS_PADRAO),
        "barrinha_fechar_ms": _tempo_barrinha(prefs, preferencias.CHAVE_BARRINHA_FECHAR_MS,
            preferencias.BARRINHA_FECHAR_MS_MIN, preferencias.BARRINHA_FECHAR_MS_MAX,
            preferencias.BARRINHA_FECHAR_MS_PADRAO),
        "barrinha_hover": prefs.get(preferencias.CHAVE_BARRINHA_HOVER, True) is not False,
        "barrinha_largura": (
            prefs.get(preferencias.CHAVE_BARRINHA_LARGURA)
            if isinstance(prefs.get(preferencias.CHAVE_BARRINHA_LARGURA), int)
            and 360 <= prefs[preferencias.CHAVE_BARRINHA_LARGURA] <= 680 else 480
        ),
        "barrinha_posicao": (
            prefs.get(preferencias.CHAVE_BARRINHA_POSICAO)
            if prefs.get(preferencias.CHAVE_BARRINHA_POSICAO) in preferencias.BARRINHA_POSICOES
            else "centro"
        ),
        "pessoinha": preferencias.pessoinha_valida(prefs.get(preferencias.CHAVE_PESSOINHA))
        or dict(preferencias.PESSOINHA_PADRAO),
    }


def _estado_conexoes(settings: Settings) -> dict[str, Any]:
    """Resumo das conexoes para a tela, sem segredos (so finais e nomes)."""
    from jarvis import integracoes

    cfg = integracoes.carregar()
    provedores: list[dict[str, Any]] = []
    ordem_texto: list[str] = []
    try:
        from jarvis import provedores as modulo_provedores

        provedores = modulo_provedores.catalogo_para_janela(settings)
        ordem_texto = list(modulo_provedores.ordem_configurada(settings))
    except Exception:  # noqa: BLE001 - catalogo nunca quebra a tela
        logger.debug("catalogo de provedores indisponivel", exc_info=True)
    return {
        "provedor_texto": settings.provedor_texto,
        # Ordem de reserva das IAs de texto que vale agora (ids, da primeira
        # para a ultima) e se ela foi montada pela pessoa (True) ou e o padrao
        # antigo escolhido+Gemini (False). Salvar via salvar_conexoes.
        "provedores_texto": ordem_texto,
        "provedores_texto_montada": bool(getattr(settings, "provedores_texto", ())),
        "modelo_texto": settings.modelo_texto,
        "provedores": provedores,
        "cidade": settings.cidade,
        "camera_indice": settings.camera_indice,
        "camera_qualidade": settings.camera_qualidade,
        "alexa_comandos": sorted(cfg["alexa_comandos"]),
        "agenda_configurada": bool(cfg["agenda_ics_url"]),
        "email": {
            "servidor": cfg["email"]["servidor"],
            "porta": cfg["email"]["porta"],
            "usuario": cfg["email"]["usuario"],
            "senha_configurada": bool(settings.email_senha_app),
        },
        "aparelhos": [
            {"nome": nome, "mac": info["mac"], "url": info["url"]}
            for nome, info in sorted(cfg["aparelhos"].items())
        ],
        "favoritos": [{"nome": nome, "url": url} for nome, url in sorted(cfg["favoritos"].items())],
    }


def _seguro(padrao: Callable[[], Any]) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Decorador: qualquer excecao vira o valor ``padrao()`` (e um log sem detalhes da chave)."""

    def decorador(metodo: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(metodo)
        def embrulho(*args: Any, **kwargs: Any) -> Any:
            try:
                return metodo(*args, **kwargs)
            except Exception as erro:  # noqa: BLE001 - nunca levanta para o JavaScript
                logger.warning("falha em %s: %s", metodo.__name__, type(erro).__name__)
                return padrao()

        return embrulho

    return decorador


def _falha() -> dict[str, Any]:
    return {"ok": False, "mensagem": MSG_ERRO}


# --------------------------------------------------------------------- calendario
# O modulo jarvis.calendario e de outra frente (criar/editar/apagar/listar periodo).
# Aqui a chamada e defensiva: modulo ou funcao ausente vira aviso honesto para a
# tela (nunca excecao), e os nomes de funcao/parametro aceitos cobrem as variacoes
# provaveis da API (listar_periodo, criar_compromisso, atualizar...), escolhidas
# pela assinatura real -- sem tentar de novo depois de um erro (nada de duplicar).
_ALIASES_CAL = {
    "id": ("id", "serie_id", "compromisso_id", "evento_id", "identificador"),
    "titulo": ("titulo", "nome", "resumo", "assunto"),
    "data": ("data", "dia", "data_inicio"),
    "inicio": ("inicio", "hora_inicio", "hora", "comeco", "horario_inicio"),
    "fim": ("fim", "hora_fim", "termino", "horario_fim"),
    "local": ("local", "lugar", "onde"),
    "lembrete_minutos": (
        "lembrete_minutos_antes", "lembrete_minutos", "lembrete",
        "antecedencia_minutos", "aviso_minutos", "lembrar_minutos_antes",
    ),
    "repeticao": ("repeticao", "repetir", "recorrencia"),
}


def _modulo_calendario() -> Any | None:
    """Importa jarvis.calendario se existir; ausente/quebrado devolve None."""
    try:
        return importlib.import_module("jarvis.calendario")
    except Exception:  # noqa: BLE001 - calendario e opcional para a janela
        logger.debug("modulo jarvis.calendario indisponivel", exc_info=True)
        return None


def _funcao_cal(modulo: Any, nomes: tuple[str, ...]) -> Callable[..., Any] | None:
    """Primeira funcao publica existente entre ``nomes`` (modulo ou classe Calendario)."""
    alvos = [modulo]
    classe = getattr(modulo, "Calendario", None)
    if isinstance(classe, type):
        try:
            alvos.append(classe())
        except Exception:  # noqa: BLE001
            logger.debug("Calendario() nao instanciou", exc_info=True)
    for alvo in alvos:
        for nome in nomes:
            funcao = getattr(alvo, nome, None)
            if callable(funcao):
                return funcao
    return None


def _chamar_cal(funcao: Callable[..., Any], valores: dict[str, Any]) -> Any:
    """Chama ``funcao`` casando ``valores`` (chaves canonicas) com a assinatura dela.

    Parametro unico chamado dados/compromisso/evento recebe o dict inteiro;
    **kwargs recebe tudo; os demais recebem so os nomes (ou apelidos) que pedem.
    Sem assinatura legivel, chama com o dict.
    """
    try:
        parametros = list(inspect.signature(funcao).parameters.values())
    except (TypeError, ValueError):
        return funcao(valores)
    nomes = [p.name for p in parametros
             if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY)]
    if any(p.kind is p.VAR_KEYWORD for p in parametros):
        return funcao(**valores)
    if len(nomes) == 1 and nomes[0] in ("dados", "compromisso", "evento", "item"):
        return funcao(valores)
    kwargs: dict[str, Any] = {}
    for canonico, apelidos in _ALIASES_CAL.items():
        if canonico not in valores:
            continue
        for apelido in apelidos:
            if apelido in nomes:
                kwargs[apelido] = valores[canonico]
                break
    for nome in nomes:  # chaves ja canonicas fora do mapa (ano, mes, periodo...)
        if nome in valores and nome not in kwargs:
            kwargs[nome] = valores[nome]
    if not kwargs and nomes:
        return funcao(valores)
    return funcao(**kwargs)


def _texto_cal(valor: object, limite: int) -> str:
    return valor.strip()[:limite] if isinstance(valor, str) else ""


def _hora_cal(valor: object) -> str | None:
    """``"HH:MM"`` valido, ``""`` para vazio, None para lixo."""
    if valor is None or valor == "":
        return ""
    if not isinstance(valor, str):
        return None
    partes = valor.strip().split(":")
    if len(partes) not in (2, 3) or not all(p.isdigit() for p in partes):
        return None
    hora, minuto = int(partes[0]), int(partes[1])
    if not (0 <= hora <= 23 and 0 <= minuto <= 59):
        return None
    return f"{hora:02d}:{minuto:02d}"


def _validar_compromisso(dados: object) -> tuple[dict[str, Any] | None, str]:
    """Normaliza o compromisso vindo da tela; devolve (dict, "") ou (None, mensagem)."""
    if not isinstance(dados, dict):
        return None, MSG_CAL_DADOS
    titulo = _texto_cal(dados.get("titulo"), 121)
    if not titulo or len(titulo) > 120:
        return None, MSG_CAL_TITULO
    bruto_data = dados.get("data")
    try:
        dia = date.fromisoformat(bruto_data.strip()) if isinstance(bruto_data, str) else None
    except ValueError:
        dia = None
    if dia is None or not 1970 <= dia.year <= 2100:
        return None, MSG_CAL_DATA
    inicio = _hora_cal(dados.get("inicio"))
    fim = _hora_cal(dados.get("fim"))
    if inicio is None or fim is None or (fim and not inicio) or (inicio and fim and fim <= inicio):
        return None, MSG_CAL_HORA
    lembrete = dados.get("lembrete_minutos")
    if lembrete is not None and (
        not isinstance(lembrete, int) or isinstance(lembrete, bool)
        or not 0 <= lembrete <= 10080
    ):
        return None, MSG_CAL_DADOS
    repeticao = dados.get("repeticao") or "nenhuma"
    if repeticao not in REPETICOES_CAL:
        return None, MSG_CAL_DADOS
    limpo: dict[str, Any] = {
        "titulo": titulo,
        "data": dia.isoformat(),
        "inicio": inicio,
        "fim": fim,
        "local": _texto_cal(dados.get("local"), 120),
        "lembrete_minutos": lembrete,
        "repeticao": repeticao,
    }
    ident = dados.get("id")
    if ident is not None and ident != "":
        if not isinstance(ident, (str, int)) or isinstance(ident, bool) or len(str(ident)) > 64:
            return None, MSG_CAL_ID
        limpo["id"] = str(ident)
    return limpo, ""


def _campo_cal(item: Any, canonico: str) -> Any:
    for apelido in _ALIASES_CAL[canonico]:
        valor = item.get(apelido) if isinstance(item, Mapping) else getattr(item, apelido, None)
        if valor is not None and valor != "":
            return valor
    return None


def _normalizar_compromisso(item: Any) -> dict[str, Any] | None:
    """Compromisso do backend (dict ou objeto) -> dict JSON-seguro da tela."""
    if not isinstance(item, Mapping) and not hasattr(item, "titulo") and not hasattr(item, "nome"):
        return None
    titulo = _texto_cal(_campo_cal(item, "titulo"), 200)
    if not titulo:
        return None
    bruto_data = _campo_cal(item, "data")
    inicio_bruto = _campo_cal(item, "inicio")
    fim_bruto = _campo_cal(item, "fim")

    def _dia_e_hora(valor: Any) -> tuple[str, str]:
        if isinstance(valor, datetime):
            return valor.date().isoformat(), valor.strftime("%H:%M")
        if isinstance(valor, date):
            return valor.isoformat(), ""
        texto = valor.strip() if isinstance(valor, str) else ""
        if "T" in texto or (" " in texto and ":" in texto):
            data_parte, _, hora_parte = texto.replace("T", " ").partition(" ")
            return data_parte[:10], (_hora_cal(hora_parte[:5]) or "")
        return texto[:10], (_hora_cal(texto) or "")

    dia, hora_inicio = _dia_e_hora(bruto_data)
    if not dia or len(dia) != 10:
        dia, hora_inicio = _dia_e_hora(inicio_bruto)
    _, hora_fim = _dia_e_hora(fim_bruto)
    if not hora_inicio:
        _, hora_inicio = _dia_e_hora(inicio_bruto)
    try:
        date.fromisoformat(dia)
    except ValueError:
        return None
    dia_inteiro = (
        item.get("dia_inteiro") if isinstance(item, Mapping)
        else getattr(item, "dia_inteiro", False)
    )
    if dia_inteiro:
        hora_inicio = hora_fim = ""
    lembrete = _campo_cal(item, "lembrete_minutos")
    repeticao = _campo_cal(item, "repeticao")
    ident = _campo_cal(item, "id")
    return {
        "id": str(ident) if ident is not None else "",
        "titulo": titulo,
        "data": dia,
        "inicio": hora_inicio,
        "fim": hora_fim,
        "local": _texto_cal(_campo_cal(item, "local"), 200),
        "lembrete_minutos": (
            lembrete if isinstance(lembrete, int) and not isinstance(lembrete, bool) else None
        ),
        "repeticao": repeticao if repeticao in REPETICOES_CAL else "nenhuma",
    }


def _resultado_cal(resultado: Any, mensagem_ok: str) -> dict[str, Any]:
    """Resposta do backend (bool/dict/id/None) -> ``{ok, mensagem, compromisso?}``."""
    if resultado is False or resultado is None:
        return {"ok": False, "mensagem": MSG_CAL_ID}
    if isinstance(resultado, Mapping):
        if resultado.get("ok") is False:
            msg = resultado.get("mensagem")
            return {"ok": False, "mensagem": msg if isinstance(msg, str) and msg else MSG_ERRO}
        compromisso = _normalizar_compromisso(resultado.get("compromisso", resultado))
        resposta: dict[str, Any] = {"ok": True, "mensagem": mensagem_ok}
        if compromisso:
            resposta["compromisso"] = compromisso
        elif resultado.get("id") is not None:
            resposta["id"] = str(resultado["id"])
        return resposta
    compromisso = _normalizar_compromisso(resultado)
    resposta = {"ok": True, "mensagem": mensagem_ok}
    if compromisso:
        resposta["compromisso"] = compromisso
    elif isinstance(resultado, (str, int)) and not isinstance(resultado, bool):
        resposta["id"] = str(resultado)
    return resposta


def _dados_backend_cal(limpo: dict[str, Any]) -> dict[str, Any]:
    """Compromisso da tela -> formato do jarvis.calendario (inicio/fim ISO)."""
    dia = limpo["data"]
    return {
        "titulo": limpo["titulo"],
        "inicio": f"{dia}T{limpo['inicio'] or '00:00'}:00",
        "fim": f"{dia}T{limpo['fim']}:00" if limpo["fim"] else "",
        "dia_inteiro": not limpo["inicio"],
        "local": limpo["local"],
        "lembrete_minutos_antes": limpo["lembrete_minutos"],
        "repeticao": limpo["repeticao"],
    }


def _chamar_salvar_cal(funcao: Callable[..., Any], limpo: dict[str, Any]) -> Any:
    """criar(titulo, inicio, **campos) / editar(evento_id, **campos) e variacoes."""
    backend = _dados_backend_cal(limpo)
    try:
        parametros = list(inspect.signature(funcao).parameters.values())
    except (TypeError, ValueError):
        return funcao(limpo)
    nomes = [p.name for p in parametros
             if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY)]
    if any(p.kind is p.VAR_KEYWORD for p in parametros):
        if "evento_id" in nomes and "id" in limpo:
            return funcao(limpo["id"], **backend)
        if "titulo" in nomes:
            return funcao(**backend)
        return funcao(**limpo)
    if len(nomes) == 1 and nomes[0] in ("dados", "compromisso", "evento", "item"):
        return funcao(limpo)
    junto = {**limpo, **backend, "evento_id": limpo.get("id", "")}
    kwargs = {nome: junto[nome] for nome in nomes if nome in junto and nome != "caminho"}
    if "evento_id" in kwargs:
        kwargs.pop("id", None)
    return funcao(**kwargs) if kwargs else funcao(limpo)


class ApiJs:
    """Objeto exposto como ``window.pywebview.api`` (veja a docstring do modulo)."""

    def __init__(
        self,
        *,
        carregar_settings: Callable[[], Settings] | None = None,
        controlador: Controlador | None = None,
        janela: _Janela | None = None,
        fabrica_gemini: Callable[[str], Any] | None = None,
        transporte_http: Any = None,
        transporte_http_async: Any = None,
        tocar: Callable[[bytes], None] | None = None,
        modulo_pyaudio: Callable[[], Any] | None = None,
        abrir_url: Callable[[str], bool] | None = None,
        abrir_pasta: Callable[[Path], bool] | None = None,
        verificar_atualizacao_fn: Callable[[], atualizacao.ResultadoVerificacao] | None = None,
        baixar_atualizacao_fn: Callable[[atualizacao.Atualizacao], atualizacao.ResultadoInstalacao]
        | None = None,
        fechar_app: Callable[[], None] | None = None,
        definir_autostart_fn: Callable[[bool], bool] | None = None,
        camera: Any = None,
        mute: Any = None,
    ) -> None:
        self._carregar = carregar_settings or _carregar_padrao
        self._controlador = controlador
        self._janela = janela
        self._fabrica_gemini = fabrica_gemini
        self._transporte_http = transporte_http
        self._transporte_http_async = transporte_http_async
        self._tocar = tocar or tocar_pcm
        self._abrir_url = abrir_url or _abrir_url
        self._abrir_pasta = abrir_pasta or _abrir_pasta
        self._verificar_atualizacao = verificar_atualizacao_fn or atualizacao.verificar
        self._baixar_atualizacao = baixar_atualizacao_fn or atualizacao.baixar_e_instalar
        self._fechar_app = fechar_app
        self._definir_autostart = definir_autostart_fn or inicializacao.definir
        self._ao_mudar_prontidao: Callable[[], Any] | None = None
        self._camera = camera
        self._mute = mute
        self._trava_texto = threading.Lock()  # chat por texto: uma mensagem por vez
        self._microfone = TesteMicrofone(self._nivel_microfone, modulo_pyaudio=modulo_pyaudio)
        self._whatsapp_tools = None

    def _ligar(
        self,
        *,
        controlador: Controlador | None = None,
        janela: _Janela | None = None,
        ao_mudar_prontidao: Callable[[], Any] | None = None,
        camera: Any = None,
        mute: Any = None,
    ) -> None:
        """Liga controlador, janela, prontidao, camera e mute depois de criados."""
        if controlador is not None:
            self._controlador = controlador
        if janela is not None:
            self._janela = janela
        if ao_mudar_prontidao is not None:
            self._ao_mudar_prontidao = ao_mudar_prontidao
        if camera is not None:
            self._camera = camera
        if mute is not None:
            self._mute = mute

    def _nivel_microfone(self, nivel: float) -> None:
        janela = self._janela
        if janela is not None:
            janela.on_mic_teste(nivel)

    def _encerrar(self) -> None:
        """Para o teste do microfone e a camera (a janela chama ao fechar)."""
        self._microfone.parar()
        if self._camera is not None:
            try:
                self._camera.encerrar()
            except Exception:  # noqa: BLE001 - fechar nunca quebra
                logger.debug("falha ao encerrar a camera", exc_info=True)

    # ------------------------------------------------------------------ visual
    @_seguro(lambda: False)
    def salvar_visual(self, id_visual: object) -> bool:
        """Salva o visual escolhido na tela de escolha; devolve True se gravou."""
        return preferencias.salvar_visual(id_visual)

    # ------------------------------------------------------------- modo da janela
    @_seguro(lambda: {"ok": False, "mensagem": MSG_ERRO, "modo": ""})
    def janela_modo(self, modo: object) -> dict[str, Any]:
        """Troca o modo da janela: ``"mini"``, ``"painel"`` ou ``"normal"``.

        ``"mini"`` e a barrinha; ``"painel"`` e o painelzinho do hover,
        ancorado na barrinha e na mesma tela dela; ``"normal"`` e a janela
        grande, so a pedido explicito. Devolve ``{ok, mensagem, modo}``.
        Sem janela ligada (testes/terminal) ou com modo desconhecido, ``ok``
        e False e nada muda; se o sistema recusar o resize, a pagina desfaz
        o visual otimista.
        """
        if modo not in ("mini", "painel", "normal"):
            return {"ok": False, "mensagem": "Modo de janela inválido.", "modo": ""}
        janela = self._janela
        if janela is None:
            return {
                "ok": False,
                "mensagem": "A janela do Vértice não está aberta agora.",
                "modo": "",
            }
        acoes = {
            "mini": janela.minimizar_canto,
            "painel": janela.abrir_painel,
            "normal": janela.expandir,
        }
        if not acoes[modo]():
            mensagens = {
                "mini": "Não consegui minimizar para a barrinha neste computador.",
                "painel": "Não consegui abrir o painelzinho neste computador.",
                "normal": "Não consegui expandir a janela de volta.",
            }
            return {"ok": False, "mensagem": mensagens[modo], "modo": ""}
        return {"ok": True, "mensagem": "", "modo": modo}

    # ------------------------------------------------------------- briefing
    @_seguro(_falha)
    def briefing_dia(self) -> dict[str, Any]:
        """Cartoes do briefing do dia para o painelzinho (um por vez na tela).

        Reaproveita clima/noticias/plano_do_dia (ver ``jarvis.briefing``);
        sem permissao de internet ou sem rede, esses cartoes sao pulados.
        Chamado pelo botao "Resumo do dia" e quando a voz roda
        bom_dia/rotina_bom_dia/plano_do_dia -- uma vez por pedido, sem polling.
        """
        from jarvis import briefing

        prefs = preferencias.carregar()
        liberada = permissoes.permitido("clima", prefs.get(preferencias.CHAVE_PERMISSOES))
        cartoes = briefing.montar_cartoes(self._carregar(), internet_liberada=liberada)
        return {"ok": True, "mensagem": "", "cartoes": cartoes}

    # ------------------------------------------------------------------ estado
    @_seguro(lambda: {})
    def estado_config(self) -> dict[str, Any]:
        """Configuracao atual (sem chaves). Veja ``estado_config()`` do modulo."""
        estado = estado_config(self._carregar())
        if self._camera is not None:
            try:
                estado.update(self._camera.estado())
            except Exception:  # noqa: BLE001 - estado da camera nunca quebra a tela
                logger.debug("falha ao ler o estado da camera", exc_info=True)
        if self._mute is not None:
            try:
                estado.update(self._mute.estado())
            except Exception:  # noqa: BLE001 - estado do mute nunca quebra a tela
                logger.debug("falha ao ler o estado do mute", exc_info=True)
        try:
            from jarvis import tradutor as modulo_tradutor

            estado.update(modulo_tradutor.ESTADO.estado())
        except Exception:  # noqa: BLE001 - estado do tradutor nunca quebra a tela
            logger.debug("falha ao ler o estado do tradutor", exc_info=True)
        return estado

    # ------------------------------------------------------------- chat por texto
    @_seguro(_falha)
    def enviar_texto(self, texto: object) -> dict[str, Any]:
        """Envia uma mensagem digitada na janela para a conversa com o Vértice.

        Valida 1..2000 caracteres (depois de tirar os espacos das pontas) e
        aceita uma mensagem por vez. Sem chave do Google, devolve a mensagem
        amigavel explicando o que falta; com chave, o controlador inicia o
        assistente se ele estiver parado e enfileira o texto na sessao Live.
        A resposta aparece em legenda e falada, como na conversa por voz.
        """
        if not isinstance(texto, str) or not texto.strip():
            return {"ok": False, "mensagem": MSG_TEXTO_VAZIO}
        limpo = texto.strip()
        if len(limpo) > TEXTO_CHAT_MAX:
            return {"ok": False, "mensagem": MSG_TEXTO_LONGO}
        if not self._carregar().has_api_key:
            return {"ok": False, "mensagem": MSG_TEXTO_SEM_CHAVE}
        controlador = self._controlador
        if controlador is None:
            return {"ok": False, "mensagem": MSG_TEXTO_FALHOU}
        if not self._trava_texto.acquire(blocking=False):
            return {"ok": False, "mensagem": MSG_TEXTO_OCUPADO}
        try:
            enviado = controlador.enviar_texto(limpo)
        finally:
            self._trava_texto.release()
        if not enviado:
            return {"ok": False, "mensagem": MSG_TEXTO_FALHOU}
        return {"ok": True, "mensagem": ""}


    # ------------------------------------------------------------- WhatsApp seguro
    def _whatsapp(self):
        """Ferramentas oficiais de WhatsApp (rascunho em memória + confirmação)."""
        if self._whatsapp_tools is None:
            from jarvis.tools.extras_tools import ExtrasTools
            self._whatsapp_tools = ExtrasTools(self._carregar(), abrir=self._abrir_url)
        return self._whatsapp_tools

    @_seguro(_falha)
    def whatsapp_preparar(self, numero: object, mensagem: object) -> dict[str, Any]:
        """Prepara e mostra número/texto exatos. NÃO abre nem envia nada."""
        if not isinstance(numero, str) or not isinstance(mensagem, str):
            return {"ok": False, "pronto": False, "mensagem": "Escreva o número e a mensagem."}
        texto = self._whatsapp().whatsapp_preparar_envio(numero[:40], mensagem[:1000])
        return {"ok": True, "pronto": texto.startswith("Mensagem pronta"), "mensagem": texto}

    @_seguro(_falha)
    def whatsapp_confirmar(self, confirmado: object) -> dict[str, Any]:
        """Só com confirmação explícita abre o WhatsApp Web com texto pronto."""
        if confirmado is not True:
            return {"ok": False, "mensagem": "Confira primeiro e toque em Confirmar e abrir."}
        texto = self._whatsapp().whatsapp_confirmar_envio("sim, pode enviar")
        return {"ok": texto.startswith("Abri a conversa"), "mensagem": texto}

    @_seguro(_falha)
    def whatsapp_cancelar(self) -> dict[str, Any]:
        return {"ok": True, "mensagem": self._whatsapp().whatsapp_cancelar_envio()}

    @_seguro(_falha)
    def whatsapp_modelo(self, tipo: object, nome: object = "", detalhe: object = "") -> dict[str, Any]:
        texto = self._whatsapp().whatsapp_modelos_mensagem(str(tipo or "")[:40], str(nome or "")[:40], str(detalhe or "")[:300])
        return {"ok": True, "mensagem": texto}

    # ------------------------------------------------------------- criar vídeo
    @_seguro(_falha)
    def criar_video_agora(self, tema: object, roteiro: object = "", cta: object = "") -> dict[str, Any]:
        """Renderiza o vídeo animado AGORA e devolve player/baixar + roteiro visível."""
        import base64
        from datetime import datetime as _dt

        from jarvis import video_criacao
        from jarvis.tools.criativo_tools import _slug

        if not isinstance(tema, str) or not isinstance(roteiro, str) or not isinstance(cta, str):
            return {"ok": False, "mensagem": "Escreva o tema do vídeo primeiro."}
        if len(tema) > 500 or len(roteiro) > 4000:
            return {"ok": False, "mensagem": "Tema ou roteiro longo demais."}
        assunto = " ".join(tema.split())[:120]
        texto_roteiro = roteiro[:4000]
        if assunto and not any(c.isalnum() for c in assunto):
            return {"ok": False, "mensagem": "Escreva o tema do vídeo primeiro."}
        if not assunto and not texto_roteiro.strip():
            return {"ok": False, "mensagem": "Escreva o tema do vídeo primeiro."}
        pasta = Path.home() / "Videos" / "Vértice"
        if sys.platform == "win32":
            pasta = Path.home() / "Videos" / "Vértice"
        nome = f"video-animado-{_slug(assunto or 'novo')}-{_dt.now().strftime('%Y-%m-%d-%H%M%S')}.mp4"
        alvo = pasta / nome
        settings = self._carregar()
        resultado = video_criacao.renderizar(
            assunto or "Vídeo novo", alvo, roteiro=texto_roteiro,
            cta=" ".join(cta.split())[:30],
            chave=str(getattr(settings, "api_key", "") or ""),
            fabrica_gemini=self._fabrica_gemini,
        )
        if not resultado.get("ok"):
            return {"ok": False, "mensagem": str(resultado.get("mensagem", "Não consegui criar."))}
        dados = alvo.read_bytes()
        resposta: dict[str, Any] = {
            "ok": True,
            "mensagem": str(resultado.get("mensagem", "Vídeo pronto")),
            "nome": nome,
            "caminho": str(alvo),
            "pasta": str(pasta),
            "roteiro": str(resultado.get("roteiro", "")),
            "duracao": resultado.get("duracao", 0),
            "tem_voz": bool(resultado.get("tem_voz")),
        }
        if len(dados) <= 30 * 1024 * 1024:
            resposta["video_data_url"] = "data:video/mp4;base64," + base64.b64encode(dados).decode("ascii")
        capa = Path(str(resultado.get("capa", "")))
        if capa.is_file() and capa.stat().st_size <= 2 * 1024 * 1024:
            resposta["capa_data_url"] = "data:image/jpeg;base64," + base64.b64encode(capa.read_bytes()).decode("ascii")
        return resposta

    @_seguro(lambda: {"ok": False, "mensagem": MSG_ERRO})
    def abrir_pasta_videos(self) -> dict[str, Any]:
        """Abre a pasta Vídeos/Vértice no explorador de arquivos."""
        pasta = Path.home() / "Videos" / "Vértice"
        pasta.mkdir(parents=True, exist_ok=True)
        return {"ok": bool(self._abrir_pasta(pasta)), "mensagem": "", "pasta": str(pasta)}

    # ----------------------------------------------------------------- downloads
    @_seguro(lambda: {"ok": False, "mensagem": MSG_ERRO})
    def downloads_estado(self) -> dict[str, Any]:
        """Aba Sobre: downloads do instalador (contagem pública do GitHub).

        Consulta a API pública das releases e atualiza o cache local; sem
        internet, devolve o último número conhecido ou None (a tela esconde).
        """
        return {"ok": True, **downloads.estado_para_tela(buscar_rede=True)}

    # ------------------------------------------------------------------ camera
    @_seguro(lambda: {"ok": False, "mensagem": MSG_ERRO, "camera": False, "camera_ativa": False})
    def camera_alternar(self, ligado: object) -> dict[str, Any]:
        """Liga/desliga a webcam na hora (botao da janela e engrenagem > Geral).

        Devolve ``{ok, mensagem, camera, camera_ativa}``. Sem camera no
        computador, ``ok`` e False com a mensagem simples e a voz segue normal.
        A escolha fica salva nas preferencias; escondido na bandeja, ela desliga.
        """
        if not isinstance(ligado, bool):
            return {"ok": False, "mensagem": MSG_CAMERA, "camera": False, "camera_ativa": False}
        if self._camera is None:
            return {
                "ok": False,
                "mensagem": modulo_camera.MSG_SEM_CAMERA,
                "camera": False,
                "camera_ativa": False,
            }
        return self._camera.alternar(ligado)

    # ------------------------------------------------------------------ mute
    @_seguro(lambda: {"ok": False, "mensagem": MSG_ERRO, "microfone_mutado": False})
    def microfone_mutar(self, mutado: object) -> dict[str, Any]:
        """Muta/desmuta o microfone na hora (botao da janela ou Ctrl+M).

        Devolve ``{ok, mensagem, microfone_mutado}``. Mutado, o audio nao
        vai para a sessao; o Vértice continua falando. Sem o gerenciador
        ligado (testes/terminal), responde o estado pedido sem quebrar.
        """
        if not isinstance(mutado, bool):
            return {"ok": False, "mensagem": MSG_MUTE, "microfone_mutado": False}
        if self._mute is None:
            from jarvis import mute as modulo_mute

            return {
                "ok": True,
                "mensagem": modulo_mute.MSG_MUTADO if mutado else modulo_mute.MSG_DESMUTADO,
                "microfone_mutado": mutado,
            }
        return self._mute.alternar(mutado)

    # ------------------------------------------------------------------ Google
    @_seguro(_falha)
    def testar_chave(self, chave: object = "") -> dict[str, Any]:
        """Testa a chave colada (vazio = testa a chave ja salva). ``{ok, mensagem}``."""
        texto = _texto(chave)
        if not texto:
            texto = self._carregar().api_key
        registrar_segredos(texto)
        resultado = verificacao.testar_chave_gemini(texto, self._fabrica_gemini)
        return resultado.como_dict()

    @_seguro(_falha)
    def salvar_chave(self, chave: object) -> dict[str, Any]:
        """Salva a chave no .env do usuario, se o formato for plausivel (nao testa de novo)."""
        texto = _texto(chave)
        registrar_segredos(texto)
        if not verificacao.chave_google_plausivel(texto):
            return {"ok": False, "mensagem": verificacao.MSG_FORMATO}
        if not armazenamento.salvar_segredos({armazenamento.GEMINI_API_KEY: texto}):
            return {"ok": False, "mensagem": MSG_SALVAR_FALHOU}
        settings = self._carregar()
        if settings.api_key_source in {"ambiente", "projeto"} and settings.api_key != texto:
            return {"ok": True, "mensagem": MSG_CHAVE_DO_PROJETO}
        return {"ok": True, "mensagem": "Chave salva."}

    # ------------------------------------------------------------------- vozes
    @_seguro(lambda: {"ok": False, "dados": "", "mensagem": MSG_AMOSTRA})
    def amostra_voz(self, id_voz: object) -> dict[str, Any]:
        """``{ok: True, dados: "data:audio/wav;base64,..."}`` ou ``{ok: False, mensagem}``.

        Sem amostra pronta, gera na hora com o TTS do Gemini usando a chave salva do
        usuario e guarda na pasta dele para as proximas vezes.
        """
        dados, mensagem = vozes.amostra_data_url(id_voz, self._carregar().api_key)
        if dados is None:
            return {"ok": False, "dados": "", "mensagem": mensagem or MSG_AMOSTRA}
        return {"ok": True, "dados": dados, "mensagem": ""}

    # --------------------------------------------------------------- microfone
    @_seguro(_falha)
    def microfone_iniciar(self) -> dict[str, Any]:
        """Comeca o teste do microfone: a pagina recebe ``window.jarvis.setMicTeste(n)``."""
        controlador = self._controlador
        if controlador is not None and controlador.rodando:
            return {"ok": False, "mensagem": MSG_EM_USO}
        ok, mensagem = self._microfone.iniciar()
        return {"ok": ok, "mensagem": mensagem}

    @_seguro(lambda: False)
    def microfone_parar(self) -> bool:
        """Para o teste do microfone (sempre True)."""
        return self._microfone.parar()

    # ----------------------------------------------------------- preferencias
    @_seguro(_falha)
    def salvar_preferencias(self, dados: object) -> dict[str, Any]:
        """Salva ``{nome, voz, fone, modo_youtube, canal_youtube, atualizacao_automatica,
        palmas, palmas_sensibilidade, iniciar_com_windows, fonte_voz, tema_cor,
        perfil_voz}`` no
        preferencias.json (qualquer subconjunto).

        ``iniciar_com_windows`` tambem grava/apaga a chave Run do usuario na hora;
        se o Windows recusar, nada e salvo. ``palmas`` vale na hora (a prontidao
        e avisada para mostrar/tirar a bandeja e a escuta).

        ``canal_youtube`` aceita "@seucanal" ou o link do canal e e guardado ja
        normalizado como URL completa; vazio apaga o canal configurado.
        ``fonte_voz`` ("google" | "elevenlabs") escolhe qual voz o Vértice usa sem apagar a
        chave do ElevenLabs: com "google", ele fala com a voz do Google escolhida aqui.
        """
        if not isinstance(dados, dict):
            return {"ok": False, "mensagem": MSG_DADOS}
        alteracoes: dict[str, Any] = {}
        if "nome" in dados:
            nome = dados["nome"]
            if nome is None:
                nome = ""
            if not preferencias.nome_valido(nome):
                return {"ok": False, "mensagem": MSG_NOME}
            alteracoes[preferencias.CHAVE_NOME] = nome.strip()
        if "voz" in dados:
            if not vozes.voz_valida(dados["voz"]):
                return {"ok": False, "mensagem": MSG_VOZ}
            alteracoes[preferencias.CHAVE_VOZ] = dados["voz"]
        if "fone" in dados:
            if not isinstance(dados["fone"], bool):
                return {"ok": False, "mensagem": MSG_FONE}
            alteracoes[preferencias.CHAVE_FONE] = dados["fone"]
        if "modo_youtube" in dados:
            if not isinstance(dados["modo_youtube"], bool):
                return {"ok": False, "mensagem": MSG_MODO_YOUTUBE}
            alteracoes[preferencias.CHAVE_MODO_YOUTUBE] = dados["modo_youtube"]
        if "atualizacao_automatica" in dados:
            if not isinstance(dados["atualizacao_automatica"], bool):
                return {"ok": False, "mensagem": MSG_ATUALIZACAO_AUTOMATICA}
            alteracoes[preferencias.CHAVE_ATUALIZACAO_AUTOMATICA] = dados["atualizacao_automatica"]
        if "palmas" in dados:
            if not isinstance(dados["palmas"], bool):
                return {"ok": False, "mensagem": MSG_PALMAS}
            alteracoes[preferencias.CHAVE_PALMAS] = dados["palmas"]
        if "palmas_sensibilidade" in dados:
            if not palmas.sensibilidade_valida(dados["palmas_sensibilidade"]):
                return {"ok": False, "mensagem": MSG_PALMAS_SENSIBILIDADE}
            alteracoes[preferencias.CHAVE_PALMAS_SENSIBILIDADE] = dados["palmas_sensibilidade"]
        if "iniciar_com_windows" in dados:
            if not isinstance(dados["iniciar_com_windows"], bool):
                return {"ok": False, "mensagem": MSG_INICIAR_COM_WINDOWS}
            alteracoes[preferencias.CHAVE_INICIAR_COM_WINDOWS] = dados["iniciar_com_windows"]
        if "canal_youtube" in dados:
            canal = preferencias.normalizar_canal_youtube(dados["canal_youtube"])
            if canal is None:
                return {"ok": False, "mensagem": MSG_CANAL_YOUTUBE}
            alteracoes[preferencias.CHAVE_CANAL_YOUTUBE] = canal
        if "tema_cor" in dados:
            if not preferencias.tema_cor_valido(dados["tema_cor"]):
                return {"ok": False, "mensagem": MSG_TEMA_COR}
            alteracoes[preferencias.CHAVE_TEMA_COR] = dados["tema_cor"]
        if "perfil_voz" in dados:
            perfil = dados["perfil_voz"]
            if perfil is None:
                perfil = ""
            if perfil != "" and not vozes.perfil_valido(perfil):
                return {"ok": False, "mensagem": MSG_PERFIL_VOZ}
            alteracoes[preferencias.CHAVE_PERFIL_VOZ] = perfil
            if perfil:
                # Escolher o perfil define a voz dele junto (voz + estilo).
                escolhido = vozes.perfil_por_id(perfil)
                if escolhido is not None:
                    alteracoes[preferencias.CHAVE_VOZ] = escolhido["voz"]
        if "puxar_assunto" in dados:
            if not isinstance(dados["puxar_assunto"], bool):
                return {"ok": False, "mensagem": MSG_DADOS}
            alteracoes["puxar_assunto"] = dados["puxar_assunto"]
        if "modo_barrinha" in dados:
            if not isinstance(dados["modo_barrinha"], bool):
                return {"ok": False, "mensagem": MSG_DADOS}
            alteracoes[preferencias.CHAVE_BARRINHA] = dados["modo_barrinha"]
        for chave_ms, minimo_ms, maximo_ms in (
            (preferencias.CHAVE_BARRINHA_ABRIR_MS,
             preferencias.BARRINHA_ABRIR_MS_MIN, preferencias.BARRINHA_ABRIR_MS_MAX),
            (preferencias.CHAVE_BARRINHA_FECHAR_MS,
             preferencias.BARRINHA_FECHAR_MS_MIN, preferencias.BARRINHA_FECHAR_MS_MAX),
        ):
            if chave_ms in dados:
                valor_ms = preferencias.tempo_barrinha_valido(dados[chave_ms], minimo_ms, maximo_ms)
                if valor_ms is None:
                    return {"ok": False, "mensagem": MSG_DADOS}
                alteracoes[chave_ms] = valor_ms
        if "barrinha_hover" in dados:
            if not isinstance(dados["barrinha_hover"], bool):
                return {"ok": False, "mensagem": MSG_DADOS}
            alteracoes[preferencias.CHAVE_BARRINHA_HOVER] = dados["barrinha_hover"]
        if "barrinha_largura" in dados:
            larg = dados["barrinha_largura"]
            if isinstance(larg, bool) or not isinstance(larg, int) or not 360 <= larg <= 680:
                return {"ok": False, "mensagem": MSG_DADOS}
            alteracoes[preferencias.CHAVE_BARRINHA_LARGURA] = larg
        if "barrinha_posicao" in dados:
            if dados["barrinha_posicao"] not in preferencias.BARRINHA_POSICOES:
                return {"ok": False, "mensagem": MSG_DADOS}
            alteracoes[preferencias.CHAVE_BARRINHA_POSICAO] = dados["barrinha_posicao"]
        if "pessoinha" in dados:
            pessoinha = preferencias.pessoinha_valida(dados["pessoinha"])
            if pessoinha is None:
                return {"ok": False, "mensagem": MSG_DADOS}
            alteracoes[preferencias.CHAVE_PESSOINHA] = pessoinha
        if "fonte_voz" in dados:
            fonte = dados["fonte_voz"]
            if fonte not in preferencias.FONTES_VOZ:
                return {"ok": False, "mensagem": MSG_FONTE}
            if fonte == "elevenlabs" and not self._carregar().elevenlabs_configurado:
                return {"ok": False, "mensagem": MSG_FONTE_SEM_EL}
            alteracoes[preferencias.CHAVE_FONTE_VOZ] = fonte
        if not alteracoes:
            return {"ok": True, "mensagem": ""}
        if preferencias.CHAVE_INICIAR_COM_WINDOWS in alteracoes and not self._definir_autostart(
            alteracoes[preferencias.CHAVE_INICIAR_COM_WINDOWS]
        ):
            return {"ok": False, "mensagem": MSG_INICIAR_COM_WINDOWS_FALHOU}
        if not preferencias.atualizar(alteracoes):
            return {"ok": False, "mensagem": MSG_SALVAR_FALHOU}
        logger.info("preferencias salvas: %s", ", ".join(sorted(alteracoes)))
        estado_palmas: dict[str, Any] | None = None
        if (
            preferencias.CHAVE_PALMAS in alteracoes
            or preferencias.CHAVE_PALMAS_SENSIBILIDADE in alteracoes
        ) and self._ao_mudar_prontidao is not None:
            try:
                resultado = self._ao_mudar_prontidao()
                if isinstance(resultado, dict):
                    estado_palmas = resultado
            except Exception:  # noqa: BLE001 - prontidao nao derruba o salvar
                logger.warning("falha ao aplicar as palmas", exc_info=True)
        mensagem = self._aviso_env_manda(alteracoes)
        resposta: dict[str, Any] = {"ok": True, "mensagem": mensagem}
        if preferencias.CHAVE_PALMAS in alteracoes:
            # Confirmacao na tela: a pessoa sabe na hora se esta pronto de verdade
            # (antes, ligar o interruptor sem clicar em Salvar nao valia nada e a
            # bandeja podia falhar em silencio).
            if not alteracoes[preferencias.CHAVE_PALMAS]:
                resposta["mensagem"] = "Palmas desligadas. Fechar a janela encerra o Vértice."
                resposta["palmas_pronto"] = False
            elif estado_palmas is not None and estado_palmas.get("bandeja"):
                resposta["mensagem"] = (
                    "Pronto! Feche a janela no X e bata duas palmas para acordar o Vértice."
                )
                resposta["palmas_pronto"] = True
            elif estado_palmas is not None:
                resposta["mensagem"] = (
                    "Liguei a opção, mas a bandeja do sistema não subiu neste computador"
                    + (f" ({estado_palmas.get('motivo')})" if estado_palmas.get("motivo") else "")
                    + ". Fechar a janela vai encerrar o Vértice. "
                    "Os detalhes ficaram em logs\\palmas.log."
                )
                resposta["palmas_pronto"] = False
            else:
                resposta["palmas_pronto"] = None
        return resposta

    def _aviso_env_manda(self, alteracoes: dict[str, Any]) -> str:
        """Aviso quando o .env (do projeto ou do ambiente) define o que acabou de ser salvo.

        O .env ganha das preferencias (ex.: ``JARVIS_VOZ=Charon`` copiado do .env.example):
        sem o aviso, trocar a voz pela janela pareceria nao funcionar.
        """
        settings = self._carregar()
        atuais = {
            preferencias.CHAVE_NOME: ("JARVIS_NOME_USUARIO", settings.user_name),
            preferencias.CHAVE_VOZ: ("JARVIS_VOZ", settings.voice),
            preferencias.CHAVE_FONE: ("JARVIS_FONE", settings.headphones),
        }
        presas = [
            variavel
            for chave, (variavel, atual) in atuais.items()
            if chave in alteracoes and alteracoes[chave] != atual
        ]
        if not presas:
            return ""
        return MSG_PREFS_DO_ENV.format(variaveis=", ".join(presas))

    # ------------------------------------------------------------- atualizacao
    @_seguro(_falha)
    def verificar_atualizacao(self) -> dict[str, Any]:
        """Procura versao nova no repositorio oficial. ``{ok, disponivel, versao_nova}``.

        A rede fica toda no Python (``jarvis.atualizacao``); a pagina nunca recebe URL.
        """
        return self._verificar_atualizacao().como_dict()

    @_seguro(_falha)
    def atualizar_agora(self) -> dict[str, Any]:
        """Baixa a versao nova, confere o SHA-256, roda o instalador e fecha o Vértice.

        Verifica de novo aqui (a pagina nao manda versao nem URL): so instala o que o
        repositorio oficial publicar agora. Com ``fechar=True`` o instalador ja esta
        rodando em silencio e a janela fecha em seguida para ele atualizar por cima.
        """
        verificacao_resultado = self._verificar_atualizacao()
        if not verificacao_resultado.ok or verificacao_resultado.atualizacao is None:
            return {"ok": False, "mensagem": verificacao_resultado.mensagem, "fechar": False}
        instalacao = self._baixar_atualizacao(verificacao_resultado.atualizacao)
        if instalacao.ok and instalacao.fechar:
            self._agendar_fechamento()
        return instalacao.como_dict()

    def _agendar_fechamento(self) -> None:
        """Fecha a janela daqui a pouco (o instalador silencioso atualiza por cima)."""
        if self._fechar_app is not None:
            self._fechar_app()
            return
        janela = self._janela
        fechar = getattr(janela, "fechar", None)
        if callable(fechar):
            threading.Timer(1.5, fechar).start()

    # --------------------------------------------------------------- permissoes
    @_seguro(lambda: {"ok": False, "mensagem": MSG_ERRO, "permissoes": dict(permissoes.PADRAO)})
    def permissoes_estado(self) -> dict[str, Any]:
        """``{ok, permissoes, niveis, chaves, sempre_bloqueado}`` para a aba Permissoes."""
        return {
            "ok": True,
            "mensagem": "",
            "permissoes": preferencias.carregar_permissoes(),
            **permissoes.descricao_painel(),
        }

    @_seguro(_falha)
    def salvar_permissoes(self, dados: object) -> dict[str, Any]:
        """Salva o modelo COMPLETO de permissoes; vale na hora (sem reiniciar o assistente).

        A checagem das ferramentas le o preferencias.json a cada chamada, entao nao precisa
        reconectar. Qualquer valor fora do modelo recusa tudo e nada e gravado.
        """
        validas = permissoes.validar(dados)
        if validas is None:
            return {"ok": False, "mensagem": MSG_PERMISSOES}
        if not preferencias.salvar_permissoes(validas):
            return {"ok": False, "mensagem": MSG_SALVAR_FALHOU}
        return {"ok": True, "mensagem": MSG_PERMISSOES_OK, "permissoes": validas}

    # --------------------------------------------------------------- assistente
    @_seguro(_falha)
    def concluir_configuracao(self) -> dict[str, Any]:
        """Marca ``configurado=true`` e inicia o assistente de voz."""
        self._microfone.parar()
        if not self._carregar().has_api_key:
            return {"ok": False, "mensagem": MSG_SEM_CHAVE}
        if not preferencias.atualizar({preferencias.CHAVE_CONFIGURADO: True}):
            return {"ok": False, "mensagem": MSG_SALVAR_FALHOU}
        controlador = self._controlador
        if controlador is None or not controlador.iniciar():
            return {"ok": False, "mensagem": MSG_NAO_INICIOU}
        logger.info("configuracao concluida")
        return {"ok": True, "mensagem": ""}

    @_seguro(_falha)
    def aplicar_configuracao(self) -> dict[str, Any]:
        """Reinicia o assistente com as configuracoes salvas (sem fechar a janela)."""
        self._microfone.parar()
        if not self._carregar().has_api_key:
            return {"ok": False, "mensagem": MSG_SEM_CHAVE}
        controlador = self._controlador
        if controlador is None or not controlador.reiniciar():
            return {"ok": False, "mensagem": MSG_NAO_INICIOU}
        logger.info("configuracao aplicada: assistente reiniciado")
        return {"ok": True, "mensagem": ""}

    # --------------------------------------------------------------- ElevenLabs
    def _chave_elevenlabs(self, chave: object) -> str:
        texto = _texto(chave) or self._carregar().elevenlabs_api_key
        registrar_segredos(texto)
        return texto

    @_seguro(lambda: {"ok": False, "vozes": [], "mensagem": MSG_ERRO})
    def elevenlabs_listar_vozes(self, chave: object = "") -> dict[str, Any]:
        """Vozes da conta: ``{ok, vozes: [{id, nome}], mensagem}`` (vazio = chave salva)."""
        texto = self._chave_elevenlabs(chave)
        if not texto:
            return {"ok": False, "vozes": [], "mensagem": MSG_EL_SEM_CHAVE}
        return verificacao.listar_vozes_elevenlabs(texto, transport=self._transporte_http)

    @_seguro(_falha)
    def elevenlabs_testar(self, chave: object = "", voz_id: object = "") -> dict[str, Any]:
        """Fala UMA frase curta com a voz (gasta creditos). Vazios = os valores salvos."""
        settings = self._carregar()
        texto = _texto(chave) or settings.elevenlabs_api_key
        registrar_segredos(texto)
        voz = _texto(voz_id) or settings.elevenlabs_voice_id
        if not texto:
            return {"ok": False, "mensagem": MSG_EL_SEM_CHAVE}
        resultado = verificacao.testar_voz_elevenlabs(
            texto,
            voz,
            self._tocar,
            modelo=settings.elevenlabs_model,
            transport=self._transporte_http_async,
        )
        return resultado.como_dict()

    @_seguro(_falha)
    def elevenlabs_salvar(
        self, chave: object = "", voz_id: object = "", voz_nome: object = ""
    ) -> dict[str, Any]:
        """Liga a voz do ElevenLabs (chave vazia = mantem a chave ja salva)."""
        texto = self._chave_elevenlabs(chave)
        voz = _texto(voz_id)
        if not verificacao.chave_elevenlabs_plausivel(texto):
            return {"ok": False, "mensagem": verificacao.EL_MSG_FORMATO}
        if not verificacao.voz_elevenlabs_plausivel(voz):
            return {"ok": False, "mensagem": verificacao.EL_MSG_VOZ_FORMATO}
        nome = _texto(voz_nome)[:VOZ_NOME_MAX]
        if not nome or not nome.isprintable():
            nome = voz  # nome vindo da lista do ElevenLabs; sem nome limpo, mostra o ID
        segredos = {armazenamento.ELEVENLABS_API_KEY: texto, armazenamento.ELEVENLABS_VOICE_ID: voz}
        if not armazenamento.salvar_segredos(segredos):
            return {"ok": False, "mensagem": MSG_SALVAR_FALHOU}
        # O .env do projeto (ou o ambiente) ganha do .env do usuario: se ele define outra
        # chave/voz, a escolhida aqui nao vale. Avisa e nao troca o nome mostrado.
        valendo = self._carregar()
        presa = valendo.elevenlabs_voice_id != voz or valendo.elevenlabs_api_key != texto
        alteracoes: dict[str, Any] = {preferencias.CHAVE_FONTE_VOZ: "elevenlabs"}
        if not presa:
            alteracoes[preferencias.CHAVE_ELEVENLABS_VOZ_NOME] = nome
        preferencias.atualizar(alteracoes)
        logger.info("voz do ElevenLabs salva%s", " (o .env do projeto manda)" if presa else "")
        if presa:
            return {"ok": True, "mensagem": MSG_EL_PRESA, "aviso": MSG_EL_PRESA}
        return {"ok": True, "mensagem": "Voz do ElevenLabs salva."}

    @_seguro(_falha)
    def elevenlabs_desligar(self) -> dict[str, Any]:
        """Volta para a voz do Google.

        Apaga a chave e a voz do ElevenLabs do .env do usuario e marca ``fonte_voz=google``.
        Se a chave estiver no .env do projeto (modo desenvolvedor), ela fica la guardada,
        mas o Vértice passa a usar a voz do Google; da para religar na engrenagem.
        """
        segredos: dict[str, str | None] = {
            armazenamento.ELEVENLABS_API_KEY: None,
            armazenamento.ELEVENLABS_VOICE_ID: None,
        }
        if not armazenamento.salvar_segredos(segredos):
            return {"ok": False, "mensagem": MSG_SALVAR_FALHOU}
        if not preferencias.atualizar({preferencias.CHAVE_FONTE_VOZ: "google"}):
            return {"ok": False, "mensagem": MSG_SALVAR_FALHOU}
        if not self._carregar().elevenlabs_configurado:
            preferencias.atualizar({preferencias.CHAVE_ELEVENLABS_VOZ_NOME: None})
            logger.info("voz do ElevenLabs desligada")
            return {"ok": True, "mensagem": "Voltei para a voz do Google."}
        logger.info("voz do ElevenLabs pausada (chave no .env do projeto)")
        return {
            "ok": True,
            "mensagem": "Voltei para a voz do Google. A chave do ElevenLabs continua no .env "
            "do projeto: para religar, escolha a voz do ElevenLabs em Geral.",
        }

    # ---------------------------------------------------------------- tradutor
    @_seguro(
        lambda: {
            "ok": False,
            "mensagem": MSG_ERRO,
            "tradutor_ativo": False,
            "tradutor_de": "português",
            "tradutor_para": "inglês",
        }
    )
    def tradutor_alternar(
        self, ativo: object, de: object = "", para: object = ""
    ) -> dict[str, Any]:
        """Liga/desliga o Modo Tradutor (botao da janela ou Ctrl+T).

        Ligado, o Vértice traduz tudo o que ouve entre os dois idiomas, nos
        dois sentidos, sem conversar. Idiomas vazios usam os salvos.
        """
        if not isinstance(ativo, bool):
            return {"ok": False, "mensagem": MSG_DADOS, "tradutor_ativo": False}
        from jarvis import tradutor as modulo_tradutor

        return modulo_tradutor.ESTADO.alternar(ativo, de=_texto(de), para=_texto(para))

    # ---------------------------------------------------------------- conexoes
    @_seguro(_falha)
    def salvar_conexoes(self, dados: object) -> dict[str, Any]:
        """Salva a aba Conexoes: provedores de IA, Alexa, agenda, e-mail e aparelhos.

        ``dados`` pode trazer qualquer subconjunto de: ``provedor_texto``,
        ``provedores_texto`` (ordem de reserva das IAs de texto: lista de ids
        ou texto "groq,gemini"; lista vazia volta ao padrao antigo),
        ``modelo_texto``, ``cidade``, ``camera_indice``, ``camera_qualidade``, ``chaves`` (dict
        provedor -> chave nova; vazio mantem, ``"-"`` apaga), ``alexa_comandos``
        (dict nome -> URL do gatilho), ``agenda_ics_url`` (vazio mantem,
        ``"-"`` apaga), ``email`` ({servidor, porta, usuario, senha_app}),
        ``aparelhos`` (dict nome -> {mac, url}) e ``favoritos`` (dict
        nome -> URL). Chaves e senha vao para o .env do usuario; o resto para
        preferencias/integracoes. Nada de segredo volta na resposta.
        """
        if not isinstance(dados, dict):
            return {"ok": False, "mensagem": MSG_DADOS}
        from jarvis import integracoes

        prefs: dict[str, Any] = {}
        if "provedor_texto" in dados:
            provedor = _texto(dados["provedor_texto"]).lower()
            try:
                from jarvis import provedores as modulo_provedores

                validos = set(modulo_provedores.PROVEDORES)
            except Exception:  # noqa: BLE001
                validos = {"gemini", "groq", "openrouter", "ollama", "openai", "anthropic"}
            if provedor not in validos:
                return {"ok": False, "mensagem": "Escolha um provedor de IA da lista."}
            prefs[preferencias.CHAVE_PROVEDOR_TEXTO] = provedor
            # Trocar a IA principal sem mandar a ordem nova: ela vira a
            # primeira da reserva ja montada (o resto continua de reserva),
            # para a escolha da tela nao ser ignorada pela lista antiga.
            if "provedores_texto" not in dados:
                salva = preferencias.carregar().get(preferencias.CHAVE_PROVEDORES_TEXTO)
                if isinstance(salva, list) and salva:
                    resto = [p for p in salva if isinstance(p, str) and p != provedor]
                    prefs[preferencias.CHAVE_PROVEDORES_TEXTO] = [provedor, *resto]
        if "provedores_texto" in dados:
            bruto = dados["provedores_texto"]
            try:
                from jarvis import provedores as modulo_provedores

                ordem = modulo_provedores.normalizar_ordem(bruto)
                validos = set(modulo_provedores.PROVEDORES)
            except Exception:  # noqa: BLE001
                modulo_provedores = None  # type: ignore[assignment]
                ordem = ()
                validos = {"gemini", "groq", "openrouter", "ollama", "openai", "anthropic"}
            # Vazio (lista/texto) limpa a ordem montada e volta ao padrao.
            vazio = bruto == [] or (isinstance(bruto, str) and not bruto.strip())
            if not vazio and not ordem:
                return {
                    "ok": False,
                    "mensagem": "Confira a ordem das IAs: use ids da lista ("
                    + ", ".join(sorted(validos))
                    + "), separados por vírgula.",
                }
            # Id inventado no meio da lista recusa tudo (nada salva pela metade).
            if isinstance(bruto, list) and (
                modulo_provedores is None
                or any(not modulo_provedores.normalizar_ordem([item]) for item in bruto)
            ):
                return {
                    "ok": False,
                    "mensagem": "Confira a ordem das IAs: só ids da lista ("
                    + ", ".join(sorted(validos))
                    + ").",
                }
            prefs[preferencias.CHAVE_PROVEDORES_TEXTO] = list(ordem) if ordem else None
        if "modelo_texto" in dados:
            modelo = _texto(dados["modelo_texto"])
            if len(modelo) > 120 or any(c.isspace() for c in modelo):
                return {"ok": False, "mensagem": "Confira o nome do modelo (sem espaços)."}
            prefs[preferencias.CHAVE_MODELO_TEXTO] = modelo
        if "cidade" in dados:
            cidade = _texto(dados["cidade"])
            if len(cidade) > 80:
                return {"ok": False, "mensagem": "Confira o nome da cidade."}
            prefs[preferencias.CHAVE_CIDADE] = cidade
        if "camera_indice" in dados:
            indice = dados["camera_indice"]
            if not isinstance(indice, int) or isinstance(indice, bool) or not 0 <= indice <= 9:
                return {"ok": False, "mensagem": "Confira qual câmera usar."}
            prefs[preferencias.CHAVE_CAMERA_INDICE] = indice
        if "camera_qualidade" in dados:
            qualidade = _texto(dados["camera_qualidade"]).lower()
            if qualidade not in ("leve", "normal"):
                return {"ok": False, "mensagem": "Confira a qualidade da câmera."}
            prefs[preferencias.CHAVE_CAMERA_QUALIDADE] = qualidade

        segredos: dict[str, str | None] = {}
        chaves = dados.get("chaves")
        if isinstance(chaves, dict):
            mapa = {
                "groq": armazenamento.GROQ_API_KEY,
                "openrouter": armazenamento.OPENROUTER_API_KEY,
                "openai": armazenamento.OPENAI_API_KEY,
                "anthropic": armazenamento.ANTHROPIC_API_KEY,
            }
            for provedor, variavel in mapa.items():
                if provedor not in chaves:
                    continue
                valor = _texto(chaves[provedor])
                if not valor:
                    continue  # vazio mantem a chave salva
                if valor == "-":
                    segredos[variavel] = None
                    continue
                registrar_segredos(valor)
                if not armazenamento.valor_seguro(valor) or len(valor) < 12:
                    return {
                        "ok": False,
                        "mensagem": f"Confira a chave do {provedor}: ela parece incompleta.",
                    }
                segredos[variavel] = valor

        parcial: dict[str, Any] = {}
        if isinstance(dados.get("alexa_comandos"), dict):
            parcial["alexa_comandos"] = dados["alexa_comandos"]
        if "agenda_ics_url" in dados:
            url = _texto(dados["agenda_ics_url"])
            if url == "-":
                parcial["agenda_ics_url"] = ""
            elif url:
                if integracoes.url_https(url) is None:
                    return {"ok": False, "mensagem": "Confira o link secreto da agenda (iCal)."}
                parcial["agenda_ics_url"] = url
        if isinstance(dados.get("email"), dict):
            email = dict(dados["email"])
            senha = _texto(email.pop("senha_app", ""))
            if senha == "-":
                segredos[armazenamento.EMAIL_SENHA_APP] = None
            elif senha:
                limpa = senha.replace(" ", "")
                registrar_segredos(limpa)
                if not armazenamento.valor_seguro(limpa) or len(limpa) < 8:
                    return {"ok": False, "mensagem": "Confira a senha de app do e-mail."}
                segredos[armazenamento.EMAIL_SENHA_APP] = limpa
            parcial["email"] = email
        if isinstance(dados.get("aparelhos"), dict):
            parcial["aparelhos"] = dados["aparelhos"]
        if isinstance(dados.get("favoritos"), dict):
            parcial["favoritos"] = dados["favoritos"]

        if segredos and not armazenamento.salvar_segredos(segredos):
            return {"ok": False, "mensagem": MSG_SALVAR_FALHOU}
        if prefs and not preferencias.atualizar(prefs):
            return {"ok": False, "mensagem": MSG_SALVAR_FALHOU}
        if parcial and not integracoes.salvar(parcial):
            return {"ok": False, "mensagem": MSG_SALVAR_FALHOU}
        logger.info("conexoes salvas: %s", ", ".join(sorted(dados)))
        return {
            "ok": True,
            "mensagem": "Conexões salvas. Clique em Salvar e aplicar para valer na conversa.",
            "conexoes": _estado_conexoes(self._carregar()),
        }

    @_seguro(_falha)
    def testar_conexao(self, tipo: object) -> dict[str, Any]:
        """Testa uma conexao ja salva: provedor de IA, ``agenda`` ou ``email``."""
        nome = _texto(tipo).lower()
        settings = self._carregar()
        if nome in {"groq", "openrouter", "ollama", "openai", "anthropic", "gemini"}:
            from jarvis import provedores as modulo_provedores

            ok, mensagem = modulo_provedores.testar_provedor(settings, nome)
            return {"ok": ok, "mensagem": mensagem}
        if nome == "agenda":
            from jarvis.tools.agenda_tools import AgendaTools

            texto = AgendaTools(settings).proximos_compromissos(7)
            return {"ok": not texto.startswith("Ainda não"), "mensagem": texto}
        if nome == "email":
            from jarvis.tools.agenda_tools import AgendaTools

            texto = AgendaTools(settings).ler_emails(3)
            return {"ok": not texto.startswith("Ainda não"), "mensagem": texto}
        return {"ok": False, "mensagem": MSG_DADOS}


    # --------------------------------------------------------------- calendario
    @_seguro(lambda: {"ok": False, "disponivel": False, "compromissos": [], "mensagem": MSG_ERRO})
    def calendario_listar(self, ano: object, mes: object) -> dict[str, Any]:
        """Compromissos da grade do mes (semanas completas ao redor dele).

        Devolve ``{ok, disponivel, compromissos, mensagem}``; cada compromisso e
        ``{id, titulo, data, inicio, fim, local, lembrete_minutos, repeticao}``
        (data ISO, horas "HH:MM" ou ""). Sem o modulo jarvis.calendario (ou sem
        funcao de listar), ``disponivel`` e False e a tela mostra o aviso honesto
        sobre a grade vazia, sem travar.
        """
        if (not isinstance(ano, int) or isinstance(ano, bool)
                or not isinstance(mes, int) or isinstance(mes, bool)
                or not 1970 <= ano <= 2100 or not 1 <= mes <= 12):
            return {"ok": False, "disponivel": True, "compromissos": [],
                    "mensagem": MSG_CAL_DATA}
        modulo = _modulo_calendario()
        funcao = _funcao_cal(modulo, (
            "listar_periodo", "listar_compromissos", "compromissos_periodo",
            "eventos_periodo", "listar_mes", "listar", "compromissos",
        )) if modulo is not None else None
        if funcao is None:
            return {"ok": False, "disponivel": False, "compromissos": [],
                    "mensagem": MSG_CAL_INDISPONIVEL}
        primeiro = date(ano, mes, 1)
        # Grade de 6 semanas comecando no domingo: cobre mes, semana e dia vizinhos.
        inicio_grade = primeiro - timedelta(days=(primeiro.weekday() + 1) % 7)
        fim_grade = inicio_grade + timedelta(days=42)  # fim exclusivo: grade de 42 dias
        try:
            parametros = inspect.signature(funcao).parameters
        except (TypeError, ValueError):
            parametros = {}
        quer_datas = any(nome in parametros for nome in ("inicio", "fim", "de", "ate",
                                                          "data_inicio", "data_fim"))
        quer_data_obj = any(
            "date" in str(parametros[nome].annotation)
            for nome in parametros if nome in ("inicio", "fim", "de", "ate")
        )
        if quer_datas or not any(nome in parametros for nome in ("ano", "mes")):
            valores: dict[str, Any] = {
                "inicio": inicio_grade if quer_data_obj else inicio_grade.isoformat(),
                "fim": fim_grade if quer_data_obj else fim_grade.isoformat(),
                "de": inicio_grade if quer_data_obj else inicio_grade.isoformat(),
                "ate": fim_grade if quer_data_obj else fim_grade.isoformat(),
                "data_inicio": inicio_grade.isoformat(),
                "data_fim": fim_grade.isoformat(),
                "ano": ano, "mes": mes,
            }
            # _chamar_cal casa por nome; sem assinatura legivel, manda o periodo.
            args: tuple = () if parametros else (inicio_grade.isoformat(), fim_grade.isoformat())
            valores_chamada = valores if parametros else {}
        else:
            args, valores_chamada = (), {"ano": ano, "mes": mes}
        try:
            resultado = _chamar_cal(funcao, valores_chamada) if not args else funcao(*args)
        except ValueError as erro:
            return {"ok": False, "disponivel": True, "compromissos": [],
                    "mensagem": str(erro)[:200] or MSG_ERRO}
        if isinstance(resultado, Mapping):
            if resultado.get("ok") is False:
                msg = resultado.get("mensagem")
                return {"ok": False, "disponivel": True, "compromissos": [],
                        "mensagem": msg if isinstance(msg, str) and msg else MSG_ERRO}
            itens = resultado.get("compromissos") or resultado.get("eventos") or []
        else:
            itens = resultado
        compromissos = []
        if isinstance(itens, (list, tuple)):
            for item in itens[:1000]:
                normalizado = _normalizar_compromisso(item)
                if normalizado:
                    compromissos.append(normalizado)
        compromissos.sort(key=lambda c: (c["data"], c["inicio"], c["titulo"]))
        return {"ok": True, "disponivel": True, "compromissos": compromissos, "mensagem": ""}

    @_seguro(_falha)
    def calendario_salvar(self, dados: object) -> dict[str, Any]:
        """Cria (sem ``id``) ou edita (com ``id``) um compromisso do calendario.

        ``dados``: ``{id?, titulo, data, inicio, fim, local, lembrete_minutos,
        repeticao}``. Devolve ``{ok, mensagem, compromisso?}``.
        """
        limpo, erro = _validar_compromisso(dados)
        if limpo is None:
            return {"ok": False, "mensagem": erro}
        modulo = _modulo_calendario()
        if modulo is None:
            return {"ok": False, "disponivel": False, "mensagem": MSG_CAL_INDISPONIVEL}
        if "id" in limpo:
            funcao = _funcao_cal(modulo, (
                "editar_compromisso", "editar", "atualizar_compromisso", "atualizar",
                "salvar_compromisso", "salvar",
            ))
            mensagem_ok = "Compromisso atualizado."
        else:
            funcao = _funcao_cal(modulo, (
                "criar_compromisso", "criar", "adicionar_compromisso", "adicionar",
                "salvar_compromisso", "salvar", "novo_compromisso",
            ))
            mensagem_ok = "Compromisso criado."
        if funcao is None:
            return {"ok": False, "disponivel": False, "mensagem": MSG_CAL_INDISPONIVEL}
        try:
            return _resultado_cal(_chamar_salvar_cal(funcao, limpo), mensagem_ok)
        except ValueError as erro:
            return {"ok": False, "mensagem": str(erro)[:200] or MSG_CAL_DADOS}

    @_seguro(_falha)
    def calendario_apagar(self, ident: object) -> dict[str, Any]:
        """Apaga um compromisso pelo id. Devolve ``{ok, mensagem}``."""
        if (not isinstance(ident, (str, int)) or isinstance(ident, bool)
                or not str(ident).strip() or len(str(ident)) > 64):
            return {"ok": False, "mensagem": MSG_CAL_ID}
        modulo = _modulo_calendario()
        funcao = _funcao_cal(modulo, (
            "apagar_compromisso", "apagar", "excluir_compromisso", "excluir",
            "remover_compromisso", "remover", "deletar",
        )) if modulo is not None else None
        if funcao is None:
            return {"ok": False, "disponivel": False, "mensagem": MSG_CAL_INDISPONIVEL}
        try:
            return _resultado_cal(
                _chamar_cal(funcao, {"id": str(ident)}), "Compromisso apagado.")
        except ValueError as erro:
            return {"ok": False, "mensagem": str(erro)[:200] or MSG_CAL_ID}

    # ------------------------------------------------------------------- links
    @_seguro(lambda: False)
    def abrir_link(self, nome: object) -> bool:
        """Abre um destino da lista fechada (sites no navegador padrao, pastas no Explorer)."""
        if not isinstance(nome, str):
            return False
        if nome in LINKS:
            url = LINKS[nome]
            if not url_segura(url):
                logger.warning("abrir_link %s: endereco fora da lista recusado", nome)
                return False
            aberto = bool(self._abrir_url(url))
            logger.info("abrir_link %s: %s", nome, "ok" if aberto else "falhou")
            return aberto
        if nome == "pasta_config":
            return bool(self._abrir_pasta(armazenamento.pasta_usuario()))
        if nome == "pasta_logs":
            return bool(self._abrir_pasta(self._carregar().log_file.parent))
        logger.warning("abrir_link com destino desconhecido: %r", nome[:40])
        return False


# Fabrica das funcoes da ponte, compilada num espaco de nomes VAZIO (sem modulos, sem
# builtins). O pywebview resolve o nome pedido pela pagina com getattr encadeado ("a.b.c",
# sem filtrar "__"): assim "abrir_link.__globals__" e so este dicionario descartavel, e nao
# os globais deste modulo (LINKS, os, webbrowser...). A funcao gerada nao le nenhum global:
# o metodo da ApiJs fica so na closure, que o getattr nao alcanca.
_FABRICA_FONTE = """
def fabrica(metodo):
    def chamar(*args):
        return metodo(*args)
    return chamar
"""


def _criar_chamada(metodo: Callable[..., Any], nome: str) -> Callable[..., Any]:
    caixa: dict[str, Any] = {"__builtins__": {}}
    exec(compile(_FABRICA_FONTE, "<ponte_js>", "exec"), caixa)  # noqa: S102 - texto fixo acima
    chamar = caixa.pop("fabrica")(metodo)
    caixa.clear()
    caixa["__builtins__"] = {}
    chamar.__name__ = nome
    chamar.__qualname__ = f"PonteJs.{nome}"
    chamar.__doc__ = getattr(metodo, "__doc__", None)
    return chamar


def ponte_js(api: ApiJs) -> object:
    """Objeto entregue ao pywebview: so as funcoes de ``METODOS_PUBLICOS``, e nada mais.

    O pywebview executa qualquer nome que a pagina mandar, inclusive "a.b.c" resolvido com
    getattr encadeado e nomes com ``_``/``__``. Por isso a janela nao recebe a ``ApiJs``, e
    sim esta fachada:

    - a classe nao tem nenhuma funcao Python (so ``__slots__``), entao ``__class__``,
      ``__init__``, ``__setattr__``... sao todos do proprio Python (sem ``__globals__``);
    - cada uma das funcoes fica num slot da instancia (nao vira metodo: sem ``__self__``
      nem ``__func__``) e foi criada por ``_criar_chamada``: ``__globals__`` e um dicionario
      vazio e descartavel, e a ``ApiJs`` fica so na closure.
    """
    classe = type("PonteJs", (), {"__slots__": METODOS_PUBLICOS, "__module__": "jarvis.ponte"})
    ponte = classe()
    for nome in METODOS_PUBLICOS:
        object.__setattr__(ponte, nome, _criar_chamada(getattr(api, nome), nome))
    return ponte
