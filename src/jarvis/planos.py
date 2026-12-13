"""Plano Gratis x Plano Pro do Jarvis (0.20.0) e codigos de ativacao offline.

Regras combinadas com o criador (Theo):
- Quem ja usava o Jarvis antes da 0.20.0 continua com TUDO liberado
  (``legado``): a atualizacao nunca trava quem ja estava usando.
- Instalacao nova comeca no Gratis: IA do Jarvis local sem chave, conversa,
  memoria, diversao/utilidades, tempo, lembretes e YouTube basico.
- O Pro libera tudo (controle do PC, camera, Alexa, financas, tradutor ao
  vivo, e-mail/agenda, aparelhos, arquivos avancados...). A ativacao e um
  CODIGO assinado (Ed25519) gerado no painel de admin do criador; o app so
  confere a assinatura com a chave publica embutida abaixo. Nao ha pagamento
  dentro do app: a pessoa pede o codigo ao criador (@thx31637).
- Codigo vencido ou adulterado nao ativa. Codigo revogado nao ativa se o id
  estiver na lista local de revogados (``revogados.json`` na pasta de dados);
  sem servidor, revogar nao alcanca quem ja ativou em outro PC — o painel
  avisa isso com todas as letras.

O plano fica em ``preferencias.json`` (chave ``plano``); o codigo ativado fica
em ``plano.json`` na pasta de dados. Nada aqui levanta excecao para quem chama.
"""

from __future__ import annotations

import base64
import json
import logging
import secrets
import time
from pathlib import Path
from typing import Any

from jarvis import ed25519_puro

logger = logging.getLogger(__name__)

# Chave publica do criador (a privada fica SO no PC dele, no painel de admin).
CHAVE_PUBLICA_CRIADOR = bytes.fromhex(
    "3e0e5b5620ad2e6d1a41aa37690cdf96866e8a049ee3f13578055fd785141965"
)

GRATIS = "gratis"
PRO = "pro"
LEGADO = "legado"  # quem ja usava antes da 0.20.0: tudo liberado, para sempre

PREFIXO_CODIGO = "JARVIS-PRO-"
ARQUIVO_PLANO = "plano.json"
ARQUIVO_REVOGADOS = "revogados.json"

# Ferramentas do Plano Gratis (generoso de proposito). O resto e Pro.
# Conversa e memoria nao sao ferramentas: sao sempre gratis.
FERRAMENTAS_GRATIS: frozenset[str] = frozenset(
    {
        # sempre liberadas / memoria
        "current_time",
        "lembrar",
        "esquecer",
        "o_que_voce_lembra",
        # tempo e dia a dia
        "bom_dia",
        "clima",
        "criar_lembrete",
        "listar_lembretes",
        "apagar_lembrete",
        "criar_timer",
        "listar_timers",
        "cancelar_timer",
        "iniciar_cronometro",
        "ver_cronometro",
        "parar_cronometro",
        "iniciar_pomodoro",
        "status_pomodoro",
        "parar_pomodoro",
        # abrir o basico
        "open_app",
        "close_app",
        "list_open_apps",
        "open_website",
        "abrir_favorito",
        "listar_favoritos",
        "copiar_texto",
        "ler_copiado",
        # texto e YouTube basico
        "resumir_texto",
        "resumir_copiado",
        "traduzir",
        "anotar",
        "explicar_simples",
        "ideia_video",
        "titulo_video",
        "abrir_youtube_studio",
        "abrir_meu_canal",
        # diversao e utilidades (todas as locais)
        "contar_piada",
        "charada",
        "fato_curioso",
        "cara_ou_coroa",
        "rolar_dado",
        "numero_aleatorio",
        "pedra_papel_tesoura",
        "sortear_nome",
        "trava_lingua",
        "frase_motivacional",
        "desafio_video",
        "ideia_e_se",
        "gerar_senha",
        "contar_texto",
        "inverter_texto",
        "transformar_texto",
        "soletrar",
        "sortear_cor",
        "paleta_cores",
        "calcular_idade",
        "dias_ate",
        "dia_da_semana",
        "calcular_imc",
        "regra_de_tres",
        "porcentagem",
        "media_notas",
        "tabuada",
        "calculadora",
        "converter_medida",
        "converter_moeda",
        "cambio",
        "nome_de_canal",
        "contar_historia",
        "gerador_apelido",
        "sortear_times",
        "calcular_gorjeta",
        "numero_por_extenso",
        "adivinhar_numero",
        "verdade_ou_desafio",
        "frase_do_dia",
        "horoscopo_divertido",
        "nome_de_pet",
        "rima_com",
        "converter_tempo",
        "numeros_primos",
        "emoji_do_dia",
    }
)

MSG_PRO = (
    "Essa função é do Plano Pro, senhor. No plano grátis eu continuo conversando "
    "e fazendo as funções essenciais. Para liberar tudo, peça um código Pro ao "
    "criador no Instagram @thx31637 e cole em Configurações › Plano."
)


def _pasta_dados() -> Path:
    from jarvis.armazenamento import pasta_usuario

    return pasta_usuario()


def _ler_json(caminho: Path) -> dict[str, Any]:
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8-sig"))
        return dados if isinstance(dados, dict) else {}
    except (OSError, ValueError):
        return {}


def _gravar_json(caminho: Path, dados: dict[str, Any]) -> bool:
    try:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        temporario = caminho.with_suffix(".tmp")
        temporario.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
        temporario.replace(caminho)
        return True
    except OSError:
        logger.warning("nao consegui gravar %s", caminho.name, exc_info=True)
        return False


# ------------------------------------------------------------------- codigos
def _b32(dados: bytes) -> str:
    return base64.b32encode(dados).decode("ascii").rstrip("=")


def _des_b32(texto: str) -> bytes | None:
    limpo = "".join(texto.split()).upper().replace("-", "")
    limpo += "=" * (-len(limpo) % 8)
    try:
        return base64.b32decode(limpo)
    except ValueError:
        return None


def gerar_codigo(
    semente_privada: bytes,
    *,
    dias: int = 365,
    nome: str = "",
    agora: float | None = None,
) -> tuple[str, dict[str, Any]]:
    """Gera um codigo Pro assinado (painel de admin). dias<=0 = sem validade."""
    instante = int(agora if agora is not None else time.time())
    dados: dict[str, Any] = {
        "v": 1,
        "plano": PRO,
        "id": secrets.token_hex(6),
        "emitido": instante,
        "expira": instante + dias * 86400 if dias > 0 else 0,
        "nome": nome.strip()[:60],
    }
    corpo = json.dumps(dados, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    assinatura = ed25519_puro.assinar(semente_privada, corpo)
    codigo = f"{PREFIXO_CODIGO}{_b32(corpo)}.{_b32(assinatura)}"
    return codigo, dados


def conferir_codigo(
    codigo: object,
    *,
    publica: bytes | None = None,
    agora: float | None = None,
    revogados: set[str] | None = None,
) -> tuple[bool, str, dict[str, Any]]:
    """Confere um codigo Pro. Devolve (vale, mensagem, dados). Nunca levanta."""
    if not isinstance(codigo, str) or not codigo.strip():
        return False, "Cole o código Pro primeiro, senhor.", {}
    texto = "".join(codigo.split()).upper()
    if texto.startswith(PREFIXO_CODIGO):
        texto = texto[len(PREFIXO_CODIGO) :]
    partes = texto.split(".")
    if len(partes) != 2:
        return False, "Esse código não parece um código Pro do Jarvis, senhor.", {}
    corpo = _des_b32(partes[0])
    assinatura = _des_b32(partes[1])
    if corpo is None or assinatura is None:
        return False, "Esse código está incompleto ou com letra trocada, senhor.", {}
    if not ed25519_puro.verificar(publica or CHAVE_PUBLICA_CRIADOR, corpo, assinatura):
        return False, "Esse código não foi assinado pelo criador, senhor. Não vale.", {}
    try:
        dados = json.loads(corpo.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return False, "Esse código está danificado, senhor.", {}
    if not isinstance(dados, dict) or dados.get("plano") != PRO:
        return False, "Esse código não é do Plano Pro, senhor.", {}
    instante = agora if agora is not None else time.time()
    expira = dados.get("expira") or 0
    if isinstance(expira, (int, float)) and expira and instante > expira:
        return False, "Esse código Pro já venceu, senhor. Peça um novo ao criador.", dados
    if revogados is None:
        revogados = ids_revogados()
    if str(dados.get("id", "")) in revogados:
        return False, "Esse código Pro foi cancelado pelo criador, senhor.", dados
    return True, "Plano Pro ativado, senhor! Todas as funções liberadas. 🎉", dados


def ids_revogados(pasta: Path | None = None) -> set[str]:
    """Ids revogados na lista local (a do painel de admin deste PC)."""
    dados = _ler_json((pasta or _pasta_dados()) / ARQUIVO_REVOGADOS)
    lista = dados.get("revogados")
    return {str(item) for item in lista} if isinstance(lista, list) else set()


# --------------------------------------------------------------------- plano
def plano_das_preferencias(prefs: dict[str, Any]) -> str:
    """Plano a partir das preferencias, com a regra de quem ja usava.

    - ``plano`` gravado ("gratis"/"pro"/"legado") vale como esta.
    - Sem ``plano`` mas ja configurado antes da 0.20.0 = legado (tudo liberado).
    - Sem ``plano`` e ainda nao configurado = legado ate concluir a
      configuracao (a tela inicial grava "gratis" na instalacao nova);
      assim ninguem e travado no meio do caminho.
    """
    plano = prefs.get("plano")
    if plano in (GRATIS, PRO, LEGADO):
        return str(plano)
    return LEGADO


def plano_atual() -> str:
    """Plano valendo agora, ja conferindo a validade do codigo Pro ativado."""
    try:
        from jarvis.ui import preferencias

        plano = plano_das_preferencias(preferencias.carregar())
    except Exception:  # noqa: BLE001 - plano nunca derruba o Jarvis
        logger.warning("nao consegui ler o plano; liberando tudo", exc_info=True)
        return LEGADO
    if plano != PRO:
        return plano
    dados = _ler_json(_pasta_dados() / ARQUIVO_PLANO)
    codigo = dados.get("codigo", "")
    vale, _, _ = conferir_codigo(codigo)
    if vale:
        return PRO
    logger.info("codigo Pro guardado nao vale mais (vencido/revogado); voltando ao gratis")
    return GRATIS


def tudo_liberado(plano: str) -> bool:
    return plano in (PRO, LEGADO)


def ferramenta_liberada(nome: str, plano: str) -> bool:
    """True se a ferramenta pode rodar neste plano (permissao e outra trava)."""
    return tudo_liberado(plano) or nome in FERRAMENTAS_GRATIS


def ativar_pro(codigo: object) -> tuple[bool, str]:
    """Confere e guarda o codigo Pro; grava plano=pro nas preferencias."""
    vale, mensagem, dados = conferir_codigo(codigo)
    if not vale:
        return False, mensagem
    if not _gravar_json(
        _pasta_dados() / ARQUIVO_PLANO,
        {"codigo": str(codigo).strip(), "dados": dados, "ativado_em": int(time.time())},
    ):
        return False, "Não consegui salvar a ativação no disco, senhor."
    from jarvis.ui import preferencias

    if not preferencias.atualizar({"plano": PRO}):
        return False, "Não consegui salvar o plano nas configurações, senhor."
    return True, mensagem


def estado_para_janela() -> dict[str, Any]:
    """Resumo do plano para a aba Plano (sem mostrar o codigo inteiro)."""
    plano = plano_atual()
    dados = _ler_json(_pasta_dados() / ARQUIVO_PLANO).get("dados", {})
    expira = dados.get("expira", 0) if isinstance(dados, dict) else 0
    return {
        "plano": plano,
        "tudo_liberado": tudo_liberado(plano),
        "ferramentas_gratis": len(FERRAMENTAS_GRATIS),
        "pro_expira": int(expira) if isinstance(expira, (int, float)) else 0,
        "pro_nome": str(dados.get("nome", "")) if isinstance(dados, dict) else "",
    }
