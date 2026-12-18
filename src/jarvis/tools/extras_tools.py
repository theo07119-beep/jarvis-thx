"""Funcoes da 0.24.0 (WhatsApp honesto, aparencia, utilidades) + confirmacao 0.31.0.

WhatsApp aqui e so o caminho oficial e manual, pelo WhatsApp Web no proprio
PC: abre a conversa para a pessoa ver (login/QR e dela; o Vértice NAO le as
conversas), gera o link ``wa.me`` para copiar, prepara texto com IA para
colar e oferece modelos locais. Mandar mensagem e em dois passos com
confirmacao explicita: ``whatsapp_preparar_envio`` mostra numero e texto
exatos e guarda UM rascunho so na memoria (5 minutos, nada em disco/log);
so depois do "sim" da pessoa ``whatsapp_confirmar_envio`` abre a conversa
com o texto escrito -- e quem aperta "enviar" no WhatsApp Web e a pessoa.
Nada de automacao de envio, API nao-oficial nem mensagem em massa.

Regras de sempre: lista fechada (provider + TOOL_NAMES + EXIGENCIAS), erro vira
frase simples em portugues, nada de dado inventado (internet so de APIs
publicas gratuitas sem chave: ViaCEP, BrasilAPI, Open-Meteo e CoinGecko, com
transporte httpx injetavel). Dados locais ficam em JSON na pasta do app
(``jarvis.dados``), como a memoria e as financas. IA de texto pelo provedor
configurado (``jarvis.provedores.gerar_texto``, import tardio).
"""

from __future__ import annotations

import ipaddress
import logging
import math
import os
import platform
import random
import re
import socket
import threading
import time
import unicodedata
import webbrowser
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

import httpx

from jarvis import dados

if TYPE_CHECKING:
    from jarvis.config import Settings
    from jarvis.tools.security import PathGuard

logger = logging.getLogger(__name__)

TIMEOUT = httpx.Timeout(12.0, connect=5.0)
CABECALHOS = {"User-Agent": "Vértice/1.0 (assistente pessoal)"}
URL_VIACEP = "https://viacep.com.br/ws/{cep}/json/"
URL_BRASILAPI = "https://brasilapi.com.br/api"
URL_COINGECKO = "https://api.coingecko.com/api/v3/simple/price"
URL_GEOCODING = "https://geocoding-api.open-meteo.com/v1/search"
URL_FORECAST = "https://api.open-meteo.com/v1/forecast"

MSG_REDE = "Senhor, não consegui pegar essa informação agora. Tente de novo em instantes."
MSG_SEM_IA = (
    "Para isso eu preciso da IA de texto configurada, senhor. Confira a chave nas configurações."
)
MSG_NUMERO = (
    "Não entendi o número, senhor. Diga com DDD, por exemplo: 11 98765-4321 "
    "(o código do Brasil, 55, eu coloco sozinho)."
)
MSG_ABRIR_FALHOU = "Senhor, não consegui abrir o navegador agora."
MSG_WHATS_SEM_RASCUNHO = (
    "Não tenho nenhuma mensagem de WhatsApp esperando confirmação, senhor "
    "(ou ela passou de 5 minutos e eu apaguei o rascunho). "
    "Peça para eu preparar a mensagem de novo."
)
# Rascunho de WhatsApp esperando o "sim": so na memoria, um de cada vez.
WHATSAPP_RASCUNHO_TTL_S = 300.0
_WHATS_CONFIRMA = frozenset(
    {"sim", "confirmo", "confirmado", "pode enviar", "pode mandar", "envia", "manda",
     "pode abrir", "abre"}
)
_WHATS_CANCELA = frozenset({"nao", "cancela", "cancelar", "desiste", "deixa pra la"})
MSG_SALVAR_FALHOU = "Senhor, não consegui salvar isso agora. Tente de novo."

_TEMAS_ALIASES = {
    "azul": "azul",
    "azul jarvis": "azul",
    "ciano": "azul",
    "azul claro": "azul",
    "verde": "verde",
    "roxo": "roxo",
    "violeta": "roxo",
    "lilas": "roxo",
    "vermelho": "vermelho",
    "dourado": "dourado",
    "ouro": "dourado",
    "amarelo": "dourado",
    "rosa": "rosa",
    "claro": "claro",
    "branco": "claro",
    "claro branco": "claro",
    "branco claro": "claro",
}
_TEMAS_FALADOS = {
    "azul": "azul Vértice",
    "verde": "verde",
    "roxo": "roxo",
    "vermelho": "vermelho",
    "dourado": "dourado",
    "rosa": "rosa",
    "claro": "claro (branco)",
}

_MODELOS_WHATSAPP: dict[str, str] = {
    "agradecimento": "Olá{nome}! Muito obrigado pela ajuda de hoje. Qualquer coisa, é só chamar!",
    "lembrete": "Olá{nome}! Passando para lembrar: {detalhe}. Qualquer dúvida, me chama por aqui.",
    "orcamento": (
        "Olá{nome}! Segue o orçamento: {detalhe}. Se ficar bom para você, "
        "é só confirmar por aqui que eu já organizo tudo."
    ),
    "boas-vindas": (
        "Olá{nome}, seja muito bem-vindo(a)! Qualquer dúvida, pode falar comigo por aqui."
    ),
    "confirmacao": "Olá{nome}! Está confirmado: {detalhe}. Te espero!",
    "desculpas": "Olá{nome}, desculpe a demora para responder! {detalhe}",
}
_MODELOS_ALIASES = {
    "agradecimento": "agradecimento",
    "obrigado": "agradecimento",
    "obrigada": "agradecimento",
    "lembrete": "lembrete",
    "orcamento": "orcamento",
    "preco": "orcamento",
    "boas vindas": "boas-vindas",
    "boas-vindas": "boas-vindas",
    "bem vindo": "boas-vindas",
    "confirmacao": "confirmacao",
    "confirmar": "confirmacao",
    "desculpas": "desculpas",
    "desculpa": "desculpas",
}

# simbolo nome, na ordem do numero atomico (1 a 118)
_ELEMENTOS_BRUTO = (
    "H Hidrogênio;He Hélio;Li Lítio;Be Berílio;B Boro;C Carbono;N Nitrogênio;O Oxigênio;"
    "F Flúor;Ne Neônio;Na Sódio;Mg Magnésio;Al Alumínio;Si Silício;P Fósforo;S Enxofre;"
    "Cl Cloro;Ar Argônio;K Potássio;Ca Cálcio;Sc Escândio;Ti Titânio;V Vanádio;Cr Cromo;"
    "Mn Manganês;Fe Ferro;Co Cobalto;Ni Níquel;Cu Cobre;Zn Zinco;Ga Gálio;Ge Germânio;"
    "As Arsênio;Se Selênio;Br Bromo;Kr Criptônio;Rb Rubídio;Sr Estrôncio;Y Ítrio;"
    "Zr Zircônio;Nb Nióbio;Mo Molibdênio;Tc Tecnécio;Ru Rutênio;Rh Ródio;Pd Paládio;"
    "Ag Prata;Cd Cádmio;In Índio;Sn Estanho;Sb Antimônio;Te Telúrio;I Iodo;Xe Xenônio;"
    "Cs Césio;Ba Bário;La Lantânio;Ce Cério;Pr Praseodímio;Nd Neodímio;Pm Promécio;"
    "Sm Samário;Eu Európio;Gd Gadolínio;Tb Térbio;Dy Disprósio;Ho Hólmio;Er Érbio;"
    "Tm Túlio;Yb Itérbio;Lu Lutécio;Hf Háfnio;Ta Tântalo;W Tungstênio;Re Rênio;Os Ósmio;"
    "Ir Irídio;Pt Platina;Au Ouro;Hg Mercúrio;Tl Tálio;Pb Chumbo;Bi Bismuto;Po Polônio;"
    "At Astato;Rn Radônio;Fr Frâncio;Ra Rádio;Ac Actínio;Th Tório;Pa Protactínio;"
    "U Urânio;Np Netúnio;Pu Plutônio;Am Amerício;Cm Cúrio;Bk Berquélio;Cf Califórnio;"
    "Es Einstênio;Fm Férmio;Md Mendelévio;No Nobélio;Lr Laurêncio;Rf Rutherfórdio;"
    "Db Dúbnio;Sg Seabórgio;Bh Bóhrio;Hs Hássio;Mt Meitnério;Ds Darmstádio;"
    "Rg Roentgênio;Cn Copernício;Nh Nihônio;Fl Fleróvio;Mc Moscóvio;Lv Livermório;"
    "Ts Tenesso;Og Oganessônio"
)
_ELEMENTOS: tuple[tuple[int, str, str], ...] = tuple(
    (i + 1, parte.split(" ", 1)[0], parte.split(" ", 1)[1])
    for i, parte in enumerate(_ELEMENTOS_BRUTO.split(";"))
)

_CIDADES_FUSO = {
    "sao paulo": "America/Sao_Paulo",
    "rio de janeiro": "America/Sao_Paulo",
    "brasilia": "America/Sao_Paulo",
    "manaus": "America/Manaus",
    "rio branco": "America/Rio_Branco",
    "fernando de noronha": "America/Noronha",
    "lisboa": "Europe/Lisbon",
    "londres": "Europe/London",
    "paris": "Europe/Paris",
    "madri": "Europe/Madrid",
    "berlim": "Europe/Berlin",
    "roma": "Europe/Rome",
    "nova york": "America/New_York",
    "miami": "America/New_York",
    "los angeles": "America/Los_Angeles",
    "toronto": "America/Toronto",
    "cidade do mexico": "America/Mexico_City",
    "buenos aires": "America/Argentina/Buenos_Aires",
    "santiago": "America/Santiago",
    "lima": "America/Lima",
    "bogota": "America/Bogota",
    "toquio": "Asia/Tokyo",
    "seul": "Asia/Seoul",
    "pequim": "Asia/Shanghai",
    "dubai": "Asia/Dubai",
    "sydney": "Australia/Sydney",
}

_CRIPTOS = {
    "bitcoin": "bitcoin",
    "btc": "bitcoin",
    "ethereum": "ethereum",
    "eth": "ethereum",
    "solana": "solana",
    "sol": "solana",
    "dogecoin": "dogecoin",
    "doge": "dogecoin",
    "cardano": "cardano",
    "ada": "cardano",
    "xrp": "ripple",
    "ripple": "ripple",
    "litecoin": "litecoin",
    "ltc": "litecoin",
}
_CRIPTO_NOMES = {
    "bitcoin": "Bitcoin",
    "ethereum": "Ethereum",
    "solana": "Solana",
    "dogecoin": "Dogecoin",
    "cardano": "Cardano",
    "ripple": "XRP",
    "litecoin": "Litecoin",
}

_CAPITAIS: tuple[tuple[str, str], ...] = (
    ("Brasil", "Brasília"),
    ("Argentina", "Buenos Aires"),
    ("Chile", "Santiago"),
    ("Peru", "Lima"),
    ("Colômbia", "Bogotá"),
    ("Portugal", "Lisboa"),
    ("Espanha", "Madri"),
    ("França", "Paris"),
    ("Itália", "Roma"),
    ("Alemanha", "Berlim"),
    ("Inglaterra", "Londres"),
    ("Irlanda", "Dublin"),
    ("Holanda", "Amsterdã"),
    ("Suíça", "Berna"),
    ("Áustria", "Viena"),
    ("Grécia", "Atenas"),
    ("Turquia", "Ancara"),
    ("Egito", "Cairo"),
    ("Japão", "Tóquio"),
    ("China", "Pequim"),
    ("Coreia do Sul", "Seul"),
    ("Índia", "Nova Délhi"),
    ("Austrália", "Camberra"),
    ("Canadá", "Ottawa"),
    ("México", "Cidade do México"),
    ("Estados Unidos", "Washington"),
    ("Rússia", "Moscou"),
    ("Suécia", "Estocolmo"),
    ("Noruega", "Oslo"),
    ("Finlândia", "Helsinque"),
    ("Dinamarca", "Copenhague"),
    ("Polônia", "Varsóvia"),
)

_FORCA_PALAVRAS: tuple[tuple[str, str], ...] = (
    ("computador", "máquina que você usa todo dia"),
    ("teclado", "serve para digitar"),
    ("janela", "dá para olhar a rua por ela"),
    ("biblioteca", "lugar cheio de livros"),
    ("chocolate", "doce feito de cacau"),
    ("bicicleta", "tem duas rodas e pedais"),
    ("telefone", "serve para ligar e mandar mensagem"),
    ("montanha", "bem alta, com pico"),
    ("oceano", "água salgada sem fim"),
    ("guitarra", "instrumento de cordas"),
    ("elefante", "animal grande com tromba"),
    ("borboleta", "inseto de asas coloridas"),
    ("foguete", "vai para o espaço"),
    ("dinossauro", "animal gigante do passado"),
    ("cachoeira", "água caindo da pedra"),
    ("aeroporto", "de onde os aviões saem"),
    ("sorvete", "gelado e doce"),
    ("planeta", "a Terra é um deles"),
    ("violino", "instrumento de cordas tocado com arco"),
    ("tartaruga", "anda devagar, tem casco"),
    ("pirata", "navega atrás de tesouro"),
    ("castelo", "onde morava o rei"),
    ("arvore", "tem tronco, galhos e folhas"),
    ("estrela", "brilha no céu à noite"),
)

_ALONGAMENTOS = {
    "pescoco": "incline a cabeça devagar para cada lado, 15 segundos de cada vez, sem forçar",
    "ombros": "suba os ombros até as orelhas, segure 5 segundos e solte; repita 5 vezes",
    "costas": "em pé, abrace os próprios ombros e curve as costas de leve por 20 segundos",
    "bracos": "esticar um braço na frente e puxar de leve com a outra mão, 15 segundos cada lado",
    "pernas": "em pé, segure numa cadeira e dobre um joelho para trás, 15 segundos cada perna",
    "maos": "abra e feche as mãos 10 vezes e gire os punhos devagar para os dois lados",
}
_SENHAS_COMUNS = frozenset(
    {
        "123456",
        "123456789",
        "senha",
        "password",
        "12345",
        "123123",
        "qwerty",
        "abc123",
        "111111",
        "12345678",
        "futebol",
        "brasil",
        "admin",
        "jarvis",
    }
)
_EXT_IMAGEM = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
}
_IMAGEM_MAX_BYTES = 8 * 1024 * 1024
_VARREDURA_MAX = 20_000


def _norm(texto: object) -> str:
    bruto = unicodedata.normalize("NFKD", str(texto or ""))
    sem = "".join(c for c in bruto if not unicodedata.combining(c))
    return " ".join(sem.lower().replace("-", " ").split())


def _num(valor: object) -> float | None:
    """Numero vindo da IA: aceita 1500.5, "1500,50" e "1.500,50"."""
    if isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        numero = float(valor)
    else:
        texto = str(valor or "").strip().replace("R$", "").replace("%", "").strip()
        if not texto:
            return None
        if "," in texto:
            texto = texto.replace(".", "").replace(",", ".")
        try:
            numero = float(texto)
        except ValueError:
            return None
    return numero if math.isfinite(numero) else None


def _fmt(valor: float, casas: int = 2) -> str:
    texto = f"{valor:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return texto.rstrip("0").rstrip(",") if "," in texto else texto


def _moeda(valor: float) -> str:
    texto = f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto}"


def _tamanho(bytes_: float) -> str:
    for unidade, fator in (("TB", 1e12), ("GB", 1e9), ("MB", 1e6), ("KB", 1e3)):
        if bytes_ >= fator:
            return f"{_fmt(bytes_ / fator, 1)} {unidade}"
    return f"{int(bytes_)} bytes"


def _digitos(texto: object) -> str:
    return re.sub(r"\D", "", str(texto or ""))


def _numero_whatsapp(bruto: object) -> str | None:
    """Numero so com digitos e DDI; sem DDI assume Brasil (55). None = invalido."""
    digitos = _digitos(bruto)
    if digitos.startswith("00"):
        digitos = digitos[2:]
    if len(digitos) in (10, 11):  # DDD + numero, sem DDI
        digitos = "55" + digitos
    if not 11 <= len(digitos) <= 15 or len(set(digitos)) == 1:
        return None
    if digitos.startswith("55"):
        resto = digitos[2:]
        if len(resto) not in (10, 11):
            return None
        ddd, assinante = resto[:2], resto[2:]
        if not 11 <= int(ddd) <= 99:
            return None
        if len(assinante) == 9 and not assinante.startswith("9"):
            return None
    return digitos


def _documento_valido(digitos: str, pesos: list[list[int]]) -> bool:
    """Digitos verificadores de CPF/CNPJ (pesos de cada digito)."""
    if len(set(digitos)) == 1:
        return False
    for posicao, peso in enumerate(pesos):
        soma = sum(int(d) * p for d, p in zip(digitos, peso, strict=False))
        resto = soma % 11
        esperado = 0 if resto < 2 else 11 - resto
        indice = len(digitos) - len(pesos) + posicao
        if int(digitos[indice]) != esperado:
            return False
    return True


class ExtrasTools:
    """WhatsApp, aparencia e utilidades: 50 funcoes da 0.24.0 + 3 da 0.31.0."""

    TOOL_NAMES: tuple[str, ...] = (
        # WhatsApp honesto e aparencia
        "whatsapp_abrir_conversa",
        "whatsapp_link_mensagem",
        "whatsapp_preparar_resposta",
        "whatsapp_modelos_mensagem",
        "whatsapp_preparar_envio",
        "whatsapp_confirmar_envio",
        "whatsapp_cancelar_envio",
        "mudar_tema_cor",
        "mudar_visual",
        # utilidades locais
        "validar_cpf",
        "validar_cnpj",
        "numero_romano",
        "converter_base_numerica",
        "juros_compostos",
        "parcela_financiamento",
        "dividir_conta",
        "custo_combustivel_viagem",
        "horario_em_outra_cidade",
        "formatar_telefone",
        "tempo_para_baixar",
        "converter_bytes",
        "forca_da_senha",
        # estudo
        "elemento_tabela_periodica",
        "flashcards_estudo",
        "plano_de_estudo",
        "corrigir_texto",
        "sinonimos_antonimos",
        "criar_mnemonico",
        # produtividade
        "adicionar_tarefa",
        "listar_tarefas",
        "concluir_tarefa",
        "apagar_tarefa",
        "priorizar_tarefas",
        "registrar_habito",
        "ver_habitos",
        # PC
        "info_do_sistema",
        "ping_site",
        "arquivos_grandes",
        "endereco_ip_local",
        # acessibilidade e bem-estar
        "descrever_imagem_arquivo",
        "respiracao_guiada",
        "alongamento_guiado",
        "descanso_para_os_olhos",
        # internet (APIs publicas sem chave)
        "buscar_cep",
        "consultar_ddd",
        "feriados_do_ano",
        "cotacao_cripto",
        "chuva_proximas_horas",
        "consultar_cnpj",
        # diversao
        "jogo_da_forca",
        "quiz_capitais",
        "embaralhar_palavra",
        "desafio_matematica_rapido",
    )

    def __init__(
        self,
        settings: Settings,
        guard: PathGuard | None = None,
        *,
        transporte: httpx.BaseTransport | None = None,
        pasta: Path | None = None,
        abrir: Callable[[str], object] | None = None,
        copiar: Callable[[str], bool] | None = None,
        gerar: Callable[[str], str | None] | None = None,
        aleatorio: random.Random | None = None,
        agora: Callable[[], datetime] | None = None,
        caminho_preferencias: Path | None = None,
        fabrica_gemini: Any | None = None,
        relogio: Callable[[], float] = time.monotonic,
        ip_local: Callable[[], str] | None = None,
    ) -> None:
        """Cria as ferramentas novas (tudo injetavel para testes, sem rede real).

        Args:
            settings: configuracoes (cidade padrao e chave do Google).
            guard: guarda de caminhos (arquivos grandes e imagem); None = pastas pessoais.
            transporte: transporte httpx falso nos testes.
            pasta: pasta dos dados locais (tarefas, habitos, jogos); None = pasta do app.
            abrir: abre uma URL no navegador; None usa ``webbrowser.open``.
            copiar: copia texto para a area de transferencia; None usa a do sistema.
            gerar: IA de texto (prompt -> texto); None usa o provedor configurado.
            aleatorio: sorteios (forca, capitais, matematica).
            agora: relogio de parede (habitos, feriados, chuva).
            caminho_preferencias: arquivo de preferencias alternativo (testes).
            fabrica_gemini: cria o cliente Gemini de visao (testes).
            relogio: cronometro do ping.
            ip_local: descobre o IP local (testes).
        """
        self._settings = settings
        self._guard = guard
        self._transporte = transporte
        self._pasta = pasta
        self._abrir = abrir
        self._copiar = copiar
        self._gerar_injetado = gerar
        self._aleatorio = aleatorio or random.Random()
        self._agora = agora or datetime.now
        self._caminho_pref = caminho_preferencias
        self._fabrica_gemini = fabrica_gemini
        self._relogio = relogio
        self._ip_local = ip_local
        # Rascunho de WhatsApp esperando confirmacao: {digitos, mensagem, expira}
        # ou None. So na memoria (privacidade): nunca vai para disco nem log.
        self._whats_rascunho: dict[str, Any] | None = None
        self._whats_lock = threading.Lock()

    # ------------------------------------------------------------- utilidades
    def _gerar(self, prompt: str) -> str | None:
        if self._gerar_injetado is not None:
            try:
                texto = str(self._gerar_injetado(prompt) or "").strip()
            except Exception:  # noqa: BLE001 - IA injetada/erro vira frase simples
                logger.warning("gerador de texto injetado falhou", exc_info=True)
                return None
            return texto or None
        try:
            from jarvis.provedores import gerar_texto

            resultado = gerar_texto(self._settings, prompt)
        except Exception:  # noqa: BLE001 - provedor ausente/erro vira frase simples
            logger.warning("provedor de texto indisponivel", exc_info=True)
            return None
        texto = str(resultado or "").strip()
        return texto or None

    def _gerar_detalhado(self, prompt: str) -> tuple[str | None, str]:
        """IA de texto com aviso honesto da reserva: (texto, aviso).

        Com gerador injetado (testes) o aviso e "". Sem injecao usa
        ``provedores.gerar_texto_detalhado``: se a primeira IA falhar e a
        proxima responder, o aviso conta a troca; se nenhuma responder, o
        aviso explica quem falhou e por que (sem chave/prompt no texto).
        """
        if self._gerar_injetado is not None:
            return self._gerar(prompt), ""
        try:
            from jarvis.provedores import gerar_texto_detalhado

            resultado = gerar_texto_detalhado(self._settings, prompt)
        except Exception:  # noqa: BLE001 - provedor ausente/erro vira frase simples
            logger.warning("provedor de texto indisponivel", exc_info=True)
            return None, ""
        texto = str(resultado.texto or "").strip()
        return (texto or None), str(resultado.aviso or "")

    def _get(self, url: str, params: dict[str, Any] | None = None) -> httpx.Response | None:
        try:
            with httpx.Client(
                timeout=TIMEOUT,
                transport=self._transporte,
                headers=CABECALHOS,
                follow_redirects=True,
            ) as cliente:
                return cliente.get(url, params=params)
        except Exception:  # noqa: BLE001 - rede fora vira frase simples
            logger.warning("falha de rede em %s", url, exc_info=True)
            return None

    def _json(self, resposta: httpx.Response | None) -> Any:
        if resposta is None or resposta.status_code >= 400:
            return None
        try:
            return resposta.json()
        except ValueError:
            return None

    def _copiar_texto(self, texto: str) -> bool:
        try:
            if self._copiar is not None:
                return bool(self._copiar(texto))
            from jarvis.tools.util_tools import UtilTools

            return UtilTools(self._settings, self._guard).copiar_texto(texto).startswith("Copiado")
        except Exception:  # noqa: BLE001
            logger.warning("falha ao copiar texto", exc_info=True)
            return False

    def _ler_dict(self, arquivo: str) -> dict[str, Any]:
        bruto = dados.ler(arquivo, {}, self._pasta)
        return bruto if isinstance(bruto, dict) else {}

    def _gravar_dict(self, arquivo: str, conteudo: dict[str, Any]) -> bool:
        return dados.gravar(arquivo, conteudo, self._pasta)

    # ------------------------------------------------------------- WhatsApp
    def _link_whatsapp(self, numero: object, mensagem: object) -> str | None:
        digitos = _numero_whatsapp(numero)
        if digitos is None:
            return None
        texto = str(mensagem or "").strip()[:1000]
        link = f"https://wa.me/{digitos}"
        return f"{link}?text={quote(texto)}" if texto else link

    @staticmethod
    def _formatar_digitos(digitos: str) -> str:
        """Numero para a pessoa conferir: +55 (DDD) 9XXXX-XXXX quando brasileiro."""
        if digitos.startswith("55") and len(digitos) in (12, 13):
            assinante = digitos[4:]
            return f"+55 ({digitos[2:4]}) {assinante[:-4]}-{assinante[-4:]}"
        return f"+{digitos}"

    def _guardar_rascunho(self, digitos: str, mensagem: str) -> str:
        """Guarda UM rascunho na memoria e devolve a previa para confirmar."""
        with self._whats_lock:
            self._whats_rascunho = {
                "digitos": digitos,
                "mensagem": mensagem,
                "expira": self._relogio() + WHATSAPP_RASCUNHO_TTL_S,
            }
        return (
            "Mensagem pronta para conferir, senhor — ainda NÃO enviei nada.\n"
            f"Para: {self._formatar_digitos(digitos)}\n"
            f'Mensagem: "{mensagem}"\n'
            'Se o número e o texto estiverem certos, diga "sim, pode enviar" que eu '
            "abro a conversa no WhatsApp Web com o texto já escrito; lá o senhor "
            'aperta enviar. Se não estiver, diga "cancela". '
            "O rascunho fica só na memória por 5 minutos."
        )

    def _rascunho_valido(self) -> dict[str, Any] | None:
        """O rascunho esperando confirmacao, ou None (ausente/expirado = apaga)."""
        with self._whats_lock:
            rascunho = self._whats_rascunho
            if rascunho is not None and self._relogio() > float(rascunho["expira"]):
                self._whats_rascunho = None
                return None
            return dict(rascunho) if rascunho is not None else None

    def _apagar_rascunho(self) -> bool:
        with self._whats_lock:
            tinha = self._whats_rascunho is not None
            self._whats_rascunho = None
            return tinha

    def whatsapp_preparar_envio(self, numero: str, mensagem: str) -> str:
        """Prepara uma mensagem de WhatsApp e mostra para confirmar. NAO envia.

        Primeiro passo do envio seguro: guarda um rascunho so na memoria
        (5 minutos) e devolve numero e texto exatos para a pessoa conferir.
        So depois do "sim" dela, whatsapp_confirmar_envio abre a conversa no
        WhatsApp Web com o texto escrito (quem aperta enviar e a pessoa).

        Args:
            numero: telefone com DDD (o 55 do Brasil entra sozinho se faltar).
            mensagem: o texto exato que a pessoa quer mandar.
        """
        digitos = _numero_whatsapp(numero)
        if digitos is None:
            return MSG_NUMERO
        texto = str(mensagem or "").strip()[:1000]
        if not texto:
            return "Qual é a mensagem, senhor? Dite o texto que eu deixo pronto para conferir."
        return self._guardar_rascunho(digitos, texto)

    def whatsapp_confirmar_envio(self, confirmacao: str = "") -> str:
        """Com o "sim" explicito da pessoa, abre a conversa com o texto pronto.

        Segundo passo: so abre o WhatsApp Web (link oficial wa.me) com a
        mensagem ja escrita -- quem aperta o botao de enviar e a pessoa.
        Sem rascunho, com rascunho vencido ou sem confirmacao clara, nao
        abre nada. "Nao"/"cancela" apaga o rascunho.

        Args:
            confirmacao: o que a pessoa disse, ex.: "sim, pode enviar".
        """
        dito = _norm(confirmacao)
        if dito in _WHATS_CANCELA or dito.startswith("nao "):
            self._apagar_rascunho()
            return "Cancelado, senhor. Apaguei o rascunho e não enviei nada."
        rascunho = self._rascunho_valido()
        if rascunho is None:
            return MSG_WHATS_SEM_RASCUNHO
        if dito not in _WHATS_CONFIRMA and "pode enviar" not in dito and "pode mandar" not in dito:
            return (
                "Não abri nada ainda, senhor. Para eu abrir a conversa com a mensagem "
                'pronta, diga "sim, pode enviar"; para desistir, diga "cancela".'
            )
        link = self._link_whatsapp(rascunho["digitos"], rascunho["mensagem"])
        if link is None:  # nao acontece (validado ao preparar); cinto e suspensorio
            self._apagar_rascunho()
            return MSG_NUMERO
        try:
            aberto = (self._abrir or webbrowser.open)(link)
        except Exception:  # noqa: BLE001 - numero/texto nunca vao para o log
            logger.warning("falha ao abrir conversa do WhatsApp", exc_info=True)
            aberto = False
        if aberto is False:
            return (
                f"{MSG_ABRIR_FALHOU} O rascunho continua guardado por alguns minutos: "
                'diga "sim, pode enviar" para tentar de novo, ou "cancela".'
            )
        self._apagar_rascunho()
        return (
            "Abri a conversa no WhatsApp Web com a mensagem já escrita, senhor. "
            "Confira e aperte enviar quando estiver pronto — eu não envio sozinho. "
            "Se pedir o QR code, escaneie com o celular: o login é seu, "
            "e eu não leio suas conversas."
        )

    def whatsapp_cancelar_envio(self) -> str:
        """Apaga a mensagem de WhatsApp que estava esperando confirmacao."""
        if self._apagar_rascunho():
            return "Cancelado, senhor. Apaguei o rascunho e não enviei nada."
        return "Não tinha nenhuma mensagem esperando confirmação, senhor."

    def whatsapp_abrir_conversa(self, numero: str, mensagem: str = "") -> str:
        """Abre a conversa do WhatsApp Web para ver; com mensagem, pede confirmacao.

        Sem mensagem: abre a conversa no navegador para a pessoa ver (o
        login/QR e dela; o Vértice nao le as conversas). Com mensagem: NAO
        abre nem envia -- vira rascunho para conferir e confirmar com
        whatsapp_confirmar_envio, igual a whatsapp_preparar_envio.

        Args:
            numero: telefone com DDD (o 55 do Brasil entra sozinho se faltar).
            mensagem: texto que a pessoa quer mandar (opcional).
        """
        if str(mensagem or "").strip():
            return self.whatsapp_preparar_envio(numero, mensagem)
        link = self._link_whatsapp(numero, "")
        if link is None:
            return MSG_NUMERO
        try:
            aberto = (self._abrir or webbrowser.open)(link)
        except Exception:  # noqa: BLE001
            logger.warning("falha ao abrir conversa do WhatsApp", exc_info=True)
            return MSG_ABRIR_FALHOU
        if aberto is False:
            return MSG_ABRIR_FALHOU
        return (
            "Abri a conversa no WhatsApp Web, senhor. Se pedir o QR code, escaneie "
            "com o celular — eu não leio suas conversas. Para responder, me conte "
            "o que a pessoa escreveu que eu preparo o texto para o senhor conferir."
        )

    def whatsapp_link_mensagem(self, numero: str, mensagem: str = "") -> str:
        """Gera o link wa.me da conversa (com mensagem pronta) e copia para colar onde quiser.

        Args:
            numero: telefone com DDD (o 55 do Brasil entra sozinho se faltar).
            mensagem: texto que abre escrito para quem clicar (opcional).
        """
        link = self._link_whatsapp(numero, mensagem)
        if link is None:
            return MSG_NUMERO
        copiado = " Já copiei: é só colar com Ctrl+V." if self._copiar_texto(link) else ""
        return (
            f"Link do WhatsApp pronto, senhor: {link}.{copiado} "
            "Nada é enviado até a pessoa abrir o link e apertar enviar."
        )

    def whatsapp_preparar_resposta(
        self, contexto: str, tom: str = "educado", numero: str = ""
    ) -> str:
        """Prepara uma resposta de WhatsApp com IA. Nao envia nada sozinho.

        Sem numero: devolve o texto pronto e copiado, para colar na conversa
        ja aberta no WhatsApp Web. Com numero: o texto vira rascunho para
        conferir (numero + mensagem exatos) e so abre a conversa depois do
        "sim" da pessoa, via whatsapp_confirmar_envio. O contexto e o trecho
        que a pessoa ditou/colou -- o Vértice nao le a conversa sozinho.

        Args:
            contexto: o que a pessoa escreveu ou o que precisa ser respondido.
            tom: jeito da resposta (educado, curto, engracado, formal...).
            numero: telefone de quem vai receber, com DDD (opcional).
        """
        assunto = " ".join(str(contexto or "").split())[:2000]
        if not assunto:
            return "Me conte o que a pessoa escreveu, senhor, que eu preparo a resposta."
        digitos = _numero_whatsapp(numero) if str(numero or "").strip() else None
        if str(numero or "").strip() and digitos is None:
            return MSG_NUMERO
        jeito = " ".join(str(tom or "educado").split())[:40] or "educado"
        prompt = (
            "Escreva uma resposta curta de WhatsApp em português do Brasil, em tom "
            f"{jeito}, para esta situação: {assunto}\n"
            "Devolva só o texto da mensagem, sem aspas e sem explicação."
        )
        texto, aviso = self._gerar_detalhado(prompt)
        if texto is None:
            if aviso:
                return (
                    f"{aviso} Se quiser, dite a resposta com suas palavras que eu "
                    "deixo pronta para conferir e colar."
                )
            return MSG_SEM_IA
        texto = texto.strip().strip('"')[:1000]
        extra = f" {aviso}" if aviso else ""
        if digitos is not None:
            return self._guardar_rascunho(digitos, texto) + extra
        copiado = " Já copiei: é só colar na conversa." if self._copiar_texto(texto) else ""
        return (
            f"Resposta pronta para colar, senhor (eu não envio nada): {texto}"
            f"{copiado} Cole na conversa aberta no WhatsApp Web, confira e aperte "
            f"enviar quando estiver pronto.{extra}"
        )

    def whatsapp_modelos_mensagem(self, tipo: str = "", nome: str = "", detalhe: str = "") -> str:
        """Modelos prontos de mensagem (agradecimento, lembrete, orcamento...) para copiar.

        Args:
            tipo: agradecimento, lembrete, orcamento, boas-vindas, confirmacao ou desculpas.
                Vazio lista os modelos.
            nome: nome da pessoa, para comecar com "Ola, nome!" (opcional).
            detalhe: o assunto da mensagem, ex.: "a reuniao de amanha as 10h" (opcional).
        """
        chave = _MODELOS_ALIASES.get(_norm(tipo))
        if chave is None:
            opcoes = ", ".join(_MODELOS_WHATSAPP)
            return f"Tenho estes modelos, senhor: {opcoes}. Qual deles?"
        quem = " ".join(str(nome or "").split())[:40]
        assunto = " ".join(str(detalhe or "").split())[:300]
        texto = _MODELOS_WHATSAPP[chave].format(
            nome=f", {quem}" if quem else "",
            detalhe=assunto or "o que combinamos",
        )
        copiado = " Já copiei: é só colar na conversa." if self._copiar_texto(texto) else ""
        return f"Modelo de {chave} pronto, senhor: {texto}{copiado}"

    # ------------------------------------------------------------- aparencia
    def mudar_tema_cor(self, cor: str) -> str:
        """Muda a cor do tema do Vértice (azul, verde, roxo, vermelho, dourado, rosa ou claro).

        Args:
            cor: a cor desejada, ex.: "roxo", "azul jarvis" ou "claro".
        """
        tema = _TEMAS_ALIASES.get(_norm(cor))
        if tema is None:
            opcoes = ", ".join(_TEMAS_FALADOS.values())
            return f"Não tenho essa cor, senhor. As cores do tema são: {opcoes}."
        try:
            from jarvis.ui import preferencias

            salvar = getattr(preferencias, "salvar_tema_cor", None)
            if callable(salvar):
                salvou = bool(salvar(tema, self._caminho_pref))
            else:
                salvou = preferencias.atualizar({"tema_cor": tema}, self._caminho_pref)
        except Exception:  # noqa: BLE001
            logger.warning("falha ao salvar o tema de cor", exc_info=True)
            salvou = False
        if not salvou:
            return MSG_SALVAR_FALHOU
        return f"Tema {_TEMAS_FALADOS[tema]} salvo, senhor. A janela já usa a cor nova."

    def mudar_visual(self, visual: str) -> str:
        """Troca o visual do orbe do Vértice pelo nome (galaxia, globo, reator, aurora...).

        Args:
            visual: nome do visual desejado.
        """
        pedido = _norm(visual).replace(" ", "")
        try:
            from jarvis.ui import preferencias

            visuais = tuple(preferencias.VISUAIS)
            escolhido = pedido if pedido in visuais else None
            if escolhido is None and pedido:
                candidatos = [v for v in visuais if v.startswith(pedido) or pedido in v]
                escolhido = candidatos[0] if len(candidatos) == 1 else None
            if escolhido is None:
                return "Não achei esse visual, senhor. Os visuais são: " + ", ".join(visuais) + "."
            salvou = preferencias.salvar_visual(escolhido, self._caminho_pref)
        except Exception:  # noqa: BLE001
            logger.warning("falha ao trocar o visual", exc_info=True)
            return MSG_SALVAR_FALHOU
        if not salvou:
            return MSG_SALVAR_FALHOU
        return f"Visual {escolhido} salvo, senhor. O orbe já muda para ele."

    # ------------------------------------------------------------- utilidades locais
    def validar_cpf(self, cpf: str) -> str:
        """Confere se um CPF e valido pelos digitos verificadores (sem consultar a internet).

        Args:
            cpf: o CPF, com ou sem pontos e traco.
        """
        digitos = _digitos(cpf)
        if len(digitos) != 11:
            return "Um CPF tem 11 dígitos, senhor. Confira o número e tente de novo."
        pesos = [list(range(10, 1, -1)), list(range(11, 1, -1))]
        if _documento_valido(digitos, pesos):
            return "Esse CPF é válido, senhor (os dígitos verificadores conferem)."
        return "Esse CPF não é válido, senhor: os dígitos verificadores não conferem."

    def validar_cnpj(self, cnpj: str) -> str:
        """Confere se um CNPJ e valido pelos digitos verificadores (sem consultar a internet).

        Args:
            cnpj: o CNPJ, com ou sem pontos, barra e traco.
        """
        digitos = _digitos(cnpj)
        if len(digitos) != 14:
            return "Um CNPJ tem 14 dígitos, senhor. Confira o número e tente de novo."
        pesos = [
            [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2],
            [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2],
        ]
        if _documento_valido(digitos, pesos):
            return "Esse CNPJ é válido, senhor (os dígitos verificadores conferem)."
        return "Esse CNPJ não é válido, senhor: os dígitos verificadores não conferem."

    def numero_romano(self, valor: str) -> str:
        """Converte numero para algarismo romano e algarismo romano para numero.

        Args:
            valor: um numero de 1 a 3999 (ex.: "2026") ou um romano (ex.: "MMXXVI").
        """
        texto = str(valor or "").strip().upper()
        tabela = (
            (1000, "M"),
            (900, "CM"),
            (500, "D"),
            (400, "CD"),
            (100, "C"),
            (90, "XC"),
            (50, "L"),
            (40, "XL"),
            (10, "X"),
            (9, "IX"),
            (5, "V"),
            (4, "IV"),
            (1, "I"),
        )
        if texto.isdigit():
            numero = int(texto)
            if not 1 <= numero <= 3999:
                return "Só converto de 1 a 3999, senhor."
            romano, resto = "", numero
            for valor_base, letra in tabela:
                while resto >= valor_base:
                    romano += letra
                    resto -= valor_base
            return f"{numero} em algarismo romano é {romano}, senhor."
        if re.fullmatch(r"M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})", texto) and texto:
            valores = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
            total = 0
            for atual, proximo in zip(texto, texto[1:] + "I", strict=False):
                total += -valores[atual] if valores[atual] < valores[proximo] else valores[atual]
            return f"{texto} em número é {total}, senhor."
        return "Diga um número de 1 a 3999 ou um algarismo romano, senhor, ex.: 2026 ou MMXXVI."

    def converter_base_numerica(self, valor: str, de_base: str, para_base: str) -> str:
        """Converte um numero entre binario, octal, decimal e hexadecimal.

        Args:
            valor: o numero, ex.: "255" ou "FF".
            de_base: base de origem (binario, octal, decimal, hexadecimal ou 2, 8, 10, 16).
            para_base: base de destino, no mesmo formato.
        """
        bases = {
            "binario": 2,
            "2": 2,
            "octal": 8,
            "8": 8,
            "decimal": 10,
            "10": 10,
            "hexadecimal": 16,
            "hexa": 16,
            "16": 16,
        }
        origem = bases.get(_norm(de_base))
        destino = bases.get(_norm(para_base))
        texto = str(valor or "").strip().upper().replace("0X", "").replace("0B", "")
        if origem is None or destino is None or not texto or len(texto) > 64:
            return (
                "Uso as bases binário, octal, decimal e hexadecimal, senhor. "
                "Ex.: 255 decimal para hexadecimal."
            )
        try:
            numero = int(texto, origem)
        except ValueError:
            return f"Esse valor não parece estar em base {origem}, senhor. Confira e tente de novo."
        if numero < 0:
            return "Só converto números positivos, senhor."
        convertido = {
            2: format(numero, "b"),
            8: format(numero, "o"),
            10: str(numero),
            16: format(numero, "X"),
        }[destino]
        nomes = {2: "binário", 8: "octal", 10: "decimal", 16: "hexadecimal"}
        return f"{texto} em {nomes[origem]} é {convertido} em {nomes[destino]}, senhor."

    def juros_compostos(
        self,
        valor_inicial: float,
        taxa_mensal_pct: float,
        meses: int,
        aporte_mensal: float = 0,
    ) -> str:
        """Calcula juros compostos: quanto vira um valor guardado todo mes.

        Args:
            valor_inicial: quanto comeca guardado, em reais.
            taxa_mensal_pct: rendimento por mes em porcentagem, ex.: 0.8.
            meses: por quantos meses.
            aporte_mensal: quanto guarda a mais todo mes (opcional).
        """
        inicial, taxa = _num(valor_inicial), _num(taxa_mensal_pct)
        aporte, periodo = _num(aporte_mensal) or 0.0, _num(meses)
        if inicial is None or taxa is None or periodo is None or inicial < 0 or aporte < 0:
            return (
                "Diga o valor inicial, a taxa ao mês e os meses, senhor. "
                "Ex.: 1000 reais, 0,8% ao mês, 12 meses."
            )
        periodo_int = int(periodo)
        if not 1 <= periodo_int <= 600 or not -50 <= taxa <= 100:
            return "Uso de 1 a 600 meses e taxa entre -50% e 100% ao mês, senhor."
        fator = (1 + taxa / 100) ** periodo_int
        montante = inicial * fator
        if taxa:
            montante += aporte * ((fator - 1) / (taxa / 100))
        else:
            montante += aporte * periodo_int
        guardado = inicial + aporte * periodo_int
        return (
            f"Guardando {_moeda(guardado)} no total, a {_fmt(taxa)}% ao mês por "
            f"{periodo_int} meses, vira {_moeda(montante)}, senhor: "
            f"{_moeda(montante - guardado)} só de juros."
        )

    def parcela_financiamento(self, valor: float, taxa_mensal_pct: float, meses: int) -> str:
        """Calcula a parcela fixa de um financiamento (tabela Price) e o total pago.

        Args:
            valor: valor financiado, em reais.
            taxa_mensal_pct: juros por mes em porcentagem, ex.: 1.5.
            meses: numero de parcelas.
        """
        total, taxa, periodo = _num(valor), _num(taxa_mensal_pct), _num(meses)
        if total is None or taxa is None or periodo is None or total <= 0:
            return (
                "Diga o valor, a taxa ao mês e as parcelas, senhor. "
                "Ex.: 20000 reais, 1,5% ao mês, 24 meses."
            )
        periodo_int = int(periodo)
        if not 1 <= periodo_int <= 600 or not 0 <= taxa <= 100:
            return "Uso de 1 a 600 parcelas e taxa entre 0% e 100% ao mês, senhor."
        if taxa == 0:
            parcela = total / periodo_int
        else:
            i = taxa / 100
            parcela = total * i / (1 - (1 + i) ** -periodo_int)
        pago = parcela * periodo_int
        return (
            f"São {periodo_int} parcelas de {_moeda(parcela)}, senhor. "
            f"No total sai {_moeda(pago)}: {_moeda(pago - total)} de juros."
        )

    def dividir_conta(self, total: float, pessoas: int, gorjeta_pct: float = 0) -> str:
        """Divide uma conta entre as pessoas, com gorjeta opcional.

        Args:
            total: valor da conta, em reais.
            pessoas: quantas pessoas vao dividir.
            gorjeta_pct: gorjeta em porcentagem (opcional, ex.: 10).
        """
        valor, gente, gorjeta = _num(total), _num(pessoas), _num(gorjeta_pct) or 0.0
        if valor is None or gente is None or valor <= 0 or not 1 <= int(gente) <= 1000:
            return "Diga o total e quantas pessoas, senhor. Ex.: 180 reais para 4 pessoas."
        if not 0 <= gorjeta <= 100:
            return "A gorjeta fica entre 0% e 100%, senhor."
        com_gorjeta = valor * (1 + gorjeta / 100)
        cada = com_gorjeta / int(gente)
        extra = (
            f" Com {_fmt(gorjeta)}% de gorjeta, a conta vai para {_moeda(com_gorjeta)}."
            if gorjeta
            else ""
        )
        return f"Dá {_moeda(cada)} para cada uma das {int(gente)} pessoas, senhor.{extra}"

    def custo_combustivel_viagem(
        self, distancia_km: float, consumo_km_por_litro: float, preco_litro: float
    ) -> str:
        """Calcula quantos litros e quanto custa o combustivel de uma viagem.

        Args:
            distancia_km: distancia da viagem em quilometros.
            consumo_km_por_litro: quantos km o carro faz com 1 litro.
            preco_litro: preco do litro, em reais.
        """
        distancia = _num(distancia_km)
        consumo, preco = _num(consumo_km_por_litro), _num(preco_litro)
        if None in (distancia, consumo, preco) or min(distancia, consumo, preco) <= 0:  # type: ignore[arg-type]
            return (
                "Diga a distância, o consumo do carro e o preço do litro, senhor. "
                "Ex.: 300 km, 12 km por litro, 6 reais."
            )
        litros = distancia / consumo  # type: ignore[operator]
        return (
            f"Para {_fmt(distancia, 0)} km, senhor, são cerca de {_fmt(litros, 1)} litros, "
            f"custando {_moeda(litros * preco)}."  # type: ignore[operator]
        )

    def horario_em_outra_cidade(self, cidade: str) -> str:
        """Diz que horas sao agora em outra cidade (lista de cidades conhecidas).

        Args:
            cidade: ex.: "Lisboa", "Nova York", "Toquio" ou "Manaus".
        """
        fuso = _CIDADES_FUSO.get(_norm(cidade))
        if fuso is None:
            opcoes = (
                "Lisboa, Londres, Nova York, Los Angeles, Tóquio, Manaus, Buenos Aires e outras"
            )
            return f"Não conheço o fuso dessa cidade, senhor. Conheço {opcoes}."
        try:
            from zoneinfo import ZoneInfo

            agora = datetime.now(ZoneInfo(fuso))
            aqui = datetime.now().astimezone()
        except Exception:  # noqa: BLE001 - sem dados de fuso, frase simples
            logger.warning("fuso horario indisponivel: %s", fuso, exc_info=True)
            return "Não consegui ver o horário dessa cidade agora, senhor."
        diferenca = round((agora.utcoffset() - aqui.utcoffset()).total_seconds() / 3600)  # type: ignore[operator]
        if diferenca == 0:
            relacao = "o mesmo horário daqui"
        elif diferenca > 0:
            relacao = f"{diferenca}h na frente daqui"
        else:
            relacao = f"{abs(diferenca)}h atrás daqui"
        nome = " ".join(str(cidade).split()).title()
        return f"Em {nome} são {agora:%H:%M} de {agora:%d/%m}, senhor: {relacao}."

    def formatar_telefone(self, numero: str) -> str:
        """Formata um telefone brasileiro no padrao +55 (DDD) 9XXXX-XXXX.

        Args:
            numero: o telefone, com ou sem formatacao.
        """
        digitos = _numero_whatsapp(numero)
        if digitos is None:
            return MSG_NUMERO
        if digitos.startswith("55") and len(digitos) in (12, 13):
            ddd, assinante = digitos[2:4], digitos[4:]
            meio = assinante[:-4]
            return f"+55 ({ddd}) {meio}-{assinante[-4:]}, senhor."
        return f"+{digitos}, senhor."

    def tempo_para_baixar(self, tamanho_gb: float, velocidade_mbps: float) -> str:
        """Estima quanto tempo leva para baixar um arquivo com a velocidade da internet.

        Args:
            tamanho_gb: tamanho do arquivo em GB (aceita fracao, ex.: 0.5).
            velocidade_mbps: velocidade do download em Mbps.
        """
        tamanho, velocidade = _num(tamanho_gb), _num(velocidade_mbps)
        if tamanho is None or velocidade is None or tamanho <= 0 or velocidade <= 0:
            return "Diga o tamanho em GB e a velocidade em Mbps, senhor. Ex.: 10 GB a 100 Mbps."
        segundos = tamanho * 8000 / velocidade
        if segundos < 90:
            tempo = f"{_fmt(segundos, 0)} segundos"
        elif segundos < 5400:
            tempo = f"{_fmt(segundos / 60, 0)} minutos"
        else:
            horas = int(segundos // 3600)
            minutos = round((segundos % 3600) / 60)
            tempo = f"{horas}h{minutos:02d}"
        return (
            f"Baixar {_fmt(tamanho)} GB a {_fmt(velocidade, 0)} Mbps leva cerca de "
            f"{tempo}, senhor (se a velocidade ficar cheia o tempo todo)."
        )

    def converter_bytes(self, valor: float, de: str, para: str) -> str:
        """Converte tamanhos de arquivo entre bytes, KB, MB, GB e TB.

        Args:
            valor: a quantidade, ex.: 2.5.
            de: unidade de origem (bytes, KB, MB, GB ou TB).
            para: unidade de destino.
        """
        fatores = {
            "bytes": 1.0,
            "byte": 1.0,
            "b": 1.0,
            "kb": 1e3,
            "mb": 1e6,
            "gb": 1e9,
            "tb": 1e12,
            "kib": 1024.0,
            "mib": 1024.0**2,
            "gib": 1024.0**3,
            "tib": 1024.0**4,
        }
        quantidade = _num(valor)
        origem = fatores.get(_norm(de).replace(" ", ""))
        destino = fatores.get(_norm(para).replace(" ", ""))
        if quantidade is None or quantidade < 0 or origem is None or destino is None:
            return "Converto entre bytes, KB, MB, GB e TB, senhor. Ex.: 2,5 GB para MB."
        convertido = quantidade * origem / destino
        return (
            f"{_fmt(quantidade)} {str(de).strip().upper()} são "
            f"{_fmt(convertido, 3)} {str(para).strip().upper()}, senhor."
        )

    def forca_da_senha(self, senha: str) -> str:
        """Avalia se uma senha e forte (so olha aqui no PC; nao guarda nem envia nada).

        Args:
            senha: a senha para avaliar.
        """
        texto = str(senha or "")
        if not texto:
            return "Diga a senha para eu avaliar, senhor. Não guardo nada."
        dicas: list[str] = []
        pontos = 0
        if len(texto) >= 12:
            pontos += 2
        elif len(texto) >= 8:
            pontos += 1
        else:
            dicas.append("use pelo menos 12 caracteres")
        classes = sum(
            (
                any(c.islower() for c in texto),
                any(c.isupper() for c in texto),
                any(c.isdigit() for c in texto),
                any(not c.isalnum() for c in texto),
            )
        )
        pontos += classes - 1 if classes else 0
        if classes < 3:
            dicas.append("misture letras maiúsculas, minúsculas, números e símbolos")
        if _norm(texto) in _SENHAS_COMUNS or texto.isdigit():
            pontos = 0
            dicas.append("essa é uma das senhas mais adivinhadas do mundo; troque já")
        nivel = (
            "muito fraca"
            if pontos <= 1
            else "fraca"
            if pontos == 2
            else "boa"
            if pontos == 3
            else "forte"
            if pontos == 4
            else "excelente"
        )
        extra = f" Para melhorar: {'; '.join(dicas)}." if dicas else " Pode usar sem medo."
        return f"Essa senha é {nivel}, senhor.{extra}"

    # ------------------------------------------------------------- estudo
    def elemento_tabela_periodica(self, elemento: str) -> str:
        """Diz numero atomico, simbolo e nome de um elemento da tabela periodica.

        Args:
            elemento: nome ("ferro"), simbolo ("Fe") ou numero atomico ("26").
        """
        pedido = str(elemento or "").strip()
        achado: tuple[int, str, str] | None = None
        if pedido.isdigit() and 1 <= int(pedido) <= len(_ELEMENTOS):
            achado = _ELEMENTOS[int(pedido) - 1]
        else:
            for numero, simbolo, nome in _ELEMENTOS:
                if pedido.lower() == simbolo.lower() or _norm(pedido) == _norm(nome):
                    achado = (numero, simbolo, nome)
                    break
        if achado is None:
            return (
                "Não achei esse elemento, senhor. Diga o nome, o símbolo ou o "
                "número, ex.: ferro, Fe ou 26."
            )
        numero, simbolo, nome = achado
        return f"{nome}, senhor: símbolo {simbolo}, número atômico {numero}."

    def _ia_estudo(self, pedido: str, tema: str, instrucao: str) -> str:
        assunto = " ".join(str(tema or "").split())[:300]
        if not assunto:
            return pedido
        return self._gerar(instrucao.format(assunto=assunto)) or MSG_SEM_IA

    def flashcards_estudo(self, tema: str, quantidade: int = 5) -> str:
        """Cria flashcards de estudo (pergunta e resposta) sobre um tema, com IA.

        Args:
            tema: assunto, ex.: "capitais do Brasil" ou "fracoes".
            quantidade: quantos cartoes (1 a 10; padrao 5).
        """
        try:
            total = max(1, min(10, int(quantidade)))
        except (TypeError, ValueError):
            total = 5
        return self._ia_estudo(
            "Flashcards sobre qual tema, senhor?",
            tema,
            "Crie " + str(total) + " flashcards de estudo em português do Brasil sobre "
            "{assunto}, no formato 'Pergunta: ... / Resposta: ...', um por linha, "
            "curtos e diretos.",
        )

    def plano_de_estudo(self, tema: str, dias: int = 7) -> str:
        """Monta um plano de estudo dia a dia sobre um tema, com IA.

        Args:
            tema: o que vai estudar, ex.: "matematica para a prova".
            dias: em quantos dias (1 a 30; padrao 7).
        """
        try:
            total = max(1, min(30, int(dias)))
        except (TypeError, ValueError):
            total = 7
        return self._ia_estudo(
            "Plano de estudo de qual tema, senhor?",
            tema,
            "Monte um plano de estudo de " + str(total) + " dias em português do Brasil "
            "para {assunto}: uma linha por dia ('Dia 1: ...'), do básico ao avançado, "
            "com uma revisão no último dia. Seja prático e curto.",
        )

    def corrigir_texto(self, texto: str) -> str:
        """Corrige ortografia e gramatica de um texto com IA, sem mudar o sentido.

        Args:
            texto: o texto para corrigir.
        """
        bruto = str(texto or "").strip()[:4000]
        if not bruto:
            return "Diga o texto para corrigir, senhor."
        prompt = (
            "Corrija a ortografia, a acentuação e a gramática do texto abaixo em "
            "português do Brasil, sem mudar o sentido nem o tom. Devolva só o texto "
            f"corrigido.\n\nTexto:\n{bruto}"
        )
        corrigido = self._gerar(prompt)
        if corrigido is None:
            return MSG_SEM_IA
        copiado = " Já copiei o texto corrigido." if self._copiar_texto(corrigido) else ""
        return f"Texto corrigido, senhor: {corrigido}{copiado}"

    def sinonimos_antonimos(self, palavra: str) -> str:
        """Diz sinonimos e antonimos de uma palavra, com IA.

        Args:
            palavra: a palavra, ex.: "feliz".
        """
        return self._ia_estudo(
            "Sinônimos de qual palavra, senhor?",
            palavra,
            "Diga em português do Brasil, numa frase curta, 4 sinônimos e 3 antônimos "
            "da palavra '{assunto}'. Formato: 'Sinônimos: ... Antônimos: ...'.",
        )

    def criar_mnemonico(self, lista: str) -> str:
        """Cria uma frase mnemonica engracada para decorar uma lista, com IA.

        Args:
            lista: o que precisa decorar, ex.: "ordem dos planetas" ou os itens separados.
        """
        return self._ia_estudo(
            "Decorar o quê, senhor? Diga a lista ou o assunto.",
            lista,
            "Crie uma frase mnemônica curta e engraçada em português do Brasil para "
            "decorar isto: {assunto}. Explique em uma frase como ela ajuda.",
        )

    # ------------------------------------------------------------- produtividade
    def _tarefas(self) -> list[dict[str, Any]]:
        itens = self._ler_dict("tarefas.json").get("tarefas")
        validas: list[dict[str, Any]] = []
        for item in itens if isinstance(itens, list) else []:
            if isinstance(item, dict) and str(item.get("texto") or "").strip():
                validas.append(
                    {
                        "texto": " ".join(str(item["texto"]).split())[:200],
                        "feita": item.get("feita") is True,
                        "criada_em": str(item.get("criada_em") or ""),
                    }
                )
        return validas[:200]

    def _salvar_tarefas(self, tarefas: list[dict[str, Any]]) -> bool:
        return self._gravar_dict("tarefas.json", {"tarefas": tarefas[:200]})

    def adicionar_tarefa(self, texto: str) -> str:
        """Adiciona uma tarefa na lista local de tarefas.

        Args:
            texto: o que precisa fazer, ex.: "estudar matematica".
        """
        limpo = " ".join(str(texto or "").split())[:200]
        if not limpo:
            return "Qual é a tarefa, senhor?"
        tarefas = self._tarefas()
        if len(tarefas) >= 200:
            return "Sua lista já tem 200 tarefas, senhor. Conclua ou apague algumas primeiro."
        tarefas.append(
            {
                "texto": limpo,
                "feita": False,
                "criada_em": self._agora().isoformat(timespec="seconds"),
            }
        )
        if not self._salvar_tarefas(tarefas):
            return MSG_SALVAR_FALHOU
        abertas = sum(1 for t in tarefas if not t["feita"])
        return f"Tarefa anotada, senhor: {limpo}. Você tem {abertas} tarefa(s) aberta(s)."

    def listar_tarefas(self) -> str:
        """Lista as tarefas abertas (e quantas ja foram concluidas)."""
        tarefas = self._tarefas()
        abertas = [t for t in tarefas if not t["feita"]]
        feitas = len(tarefas) - len(abertas)
        if not abertas:
            extra = f" Já concluiu {feitas}." if feitas else ""
            return f"Nenhuma tarefa aberta, senhor. Lista limpa!{extra}"
        linhas = "; ".join(f"{i}. {t['texto']}" for i, t in enumerate(abertas, 1))
        extra = f" ({feitas} já concluída(s).)" if feitas else ""
        return f"Suas tarefas abertas, senhor: {linhas}.{extra}"

    def _achar_tarefa(self, tarefas: list[dict[str, Any]], referencia: str) -> int | None:
        """Indice da tarefa aberta pelo numero da lista ou por trecho do texto."""
        abertas = [i for i, t in enumerate(tarefas) if not t["feita"]]
        pedido = " ".join(str(referencia or "").split())
        if pedido.isdigit():
            posicao = int(pedido) - 1
            return abertas[posicao] if 0 <= posicao < len(abertas) else None
        alvo = _norm(pedido)
        if not alvo:
            return None
        for i in abertas:
            if alvo in _norm(tarefas[i]["texto"]):
                return i
        return None

    def concluir_tarefa(self, referencia: str) -> str:
        """Marca uma tarefa como concluida, pelo numero da lista ou pelo texto.

        Args:
            referencia: numero da tarefa na lista ou um trecho dela.
        """
        tarefas = self._tarefas()
        indice = self._achar_tarefa(tarefas, referencia)
        if indice is None:
            return "Não achei essa tarefa aberta, senhor. Peça para eu listar as tarefas."
        tarefas[indice]["feita"] = True
        if not self._salvar_tarefas(tarefas):
            return MSG_SALVAR_FALHOU
        abertas = sum(1 for t in tarefas if not t["feita"])
        return (
            f"Tarefa concluída, senhor: {tarefas[indice]['texto']}. "
            f"Restam {abertas} aberta(s). Bom trabalho!"
        )

    def apagar_tarefa(self, referencia: str) -> str:
        """Apaga uma tarefa da lista, pelo numero ou pelo texto (sem concluir).

        Args:
            referencia: numero da tarefa na lista ou um trecho dela.
        """
        tarefas = self._tarefas()
        indice = self._achar_tarefa(tarefas, referencia)
        if indice is None:
            return "Não achei essa tarefa aberta, senhor. Peça para eu listar as tarefas."
        texto = tarefas[indice]["texto"]
        del tarefas[indice]
        if not self._salvar_tarefas(tarefas):
            return MSG_SALVAR_FALHOU
        return f"Tarefa apagada, senhor: {texto}."

    def priorizar_tarefas(self) -> str:
        """Organiza as tarefas abertas por prioridade, com IA (sem apagar nada)."""
        abertas = [t["texto"] for t in self._tarefas() if not t["feita"]]
        if not abertas:
            return "Nenhuma tarefa aberta para priorizar, senhor. Lista limpa!"
        lista = "\n".join(f"- {texto}" for texto in abertas)
        prompt = (
            "Organize estas tarefas em português do Brasil da mais urgente para a "
            "menos urgente, numeradas, com um motivo bem curto em cada uma. "
            f"Não invente tarefas novas.\n\n{lista}"
        )
        texto = self._gerar(prompt)
        if texto is None:
            linhas = "; ".join(f"{i}. {t}" for i, t in enumerate(abertas, 1))
            return f"Sem a IA agora, senhor, suas tarefas abertas são: {linhas}."
        return f"Suas tarefas por prioridade, senhor:\n{texto}"

    def _habitos(self) -> list[dict[str, str]]:
        itens = self._ler_dict("habitos.json").get("registros")
        registros: list[dict[str, str]] = []
        for item in itens if isinstance(itens, list) else []:
            if isinstance(item, dict) and item.get("habito") and item.get("data"):
                registros.append(
                    {"habito": str(item["habito"])[:60], "data": str(item["data"])[:10]}
                )
        return registros[-1000:]

    def registrar_habito(self, habito: str) -> str:
        """Registra que fez um habito hoje (estudar, exercicio, ler...) e conta a sequencia.

        Args:
            habito: nome do habito, ex.: "estudar" ou "exercicio".
        """
        nome = " ".join(str(habito or "").split())[:60]
        if not nome:
            return "Qual hábito o senhor fez hoje?"
        hoje = self._agora().date()
        registros = self._habitos()
        chave = _norm(nome)
        if any(_norm(r["habito"]) == chave and r["data"] == hoje.isoformat() for r in registros):
            return f"Esse hábito já está registrado hoje, senhor: {nome}."
        registros.append({"habito": nome, "data": hoje.isoformat()})
        if not self._gravar_dict("habitos.json", {"registros": registros}):
            return MSG_SALVAR_FALHOU
        dias = {r["data"] for r in registros if _norm(r["habito"]) == chave}
        sequencia, dia = 0, hoje
        while dia.isoformat() in dias:
            sequencia += 1
            dia -= timedelta(days=1)
        return (
            f"Hábito registrado, senhor: {nome}. "
            f"Sequência de {sequencia} dia(s) seguidos. Continue assim!"
        )

    def ver_habitos(self) -> str:
        """Mostra os habitos registrados, quantos dias cada um e a sequencia atual."""
        registros = self._habitos()
        if not registros:
            return "Nenhum hábito registrado ainda, senhor. Diga algo como: registrei estudar."
        hoje = self._agora().date()
        por_habito: dict[str, set[str]] = {}
        nomes: dict[str, str] = {}
        for registro in registros:
            chave = _norm(registro["habito"])
            nomes.setdefault(chave, registro["habito"])
            por_habito.setdefault(chave, set()).add(registro["data"])
        partes = []
        for chave, dias in sorted(por_habito.items()):
            sequencia, dia = 0, hoje
            if dia.isoformat() not in dias:
                dia -= timedelta(days=1)
            while dia.isoformat() in dias:
                sequencia += 1
                dia -= timedelta(days=1)
            partes.append(f"{nomes[chave]}: {len(dias)} dia(s), sequência de {sequencia}")
        return "Seus hábitos, senhor: " + "; ".join(partes) + "."

    # ------------------------------------------------------------- PC
    def info_do_sistema(self) -> str:
        """Diz o sistema operacional, o processador, a memoria e o tempo ligado do PC."""
        sistema = platform.system() or "desconhecido"
        versao = platform.release()
        maquina = platform.machine()
        nucleos = os.cpu_count() or 0
        partes = [f"Sistema {sistema} {versao} ({maquina})".strip()]
        if nucleos:
            partes.append(f"processador com {nucleos} núcleos")
        ram = self._ram_total()
        if ram:
            partes.append(f"{_tamanho(ram)} de memória RAM")
        ligado = self._tempo_ligado()
        if ligado:
            partes.append(f"ligado há {ligado}")
        nome_pc = platform.node()
        extra = f" Nome do computador: {nome_pc}." if nome_pc else ""
        return "Seu PC, senhor: " + ", ".join(partes) + "." + extra

    @staticmethod
    def _ram_total() -> float:
        try:
            if platform.system() == "Windows":
                import ctypes

                class Memoria(ctypes.Structure):
                    _fields_ = [
                        ("tamanho", ctypes.c_ulong),
                        ("carga", ctypes.c_ulong),
                        ("total", ctypes.c_ulonglong),
                        ("livre", ctypes.c_ulonglong),
                        ("total_pagina", ctypes.c_ulonglong),
                        ("livre_pagina", ctypes.c_ulonglong),
                        ("total_virtual", ctypes.c_ulonglong),
                        ("livre_virtual", ctypes.c_ulonglong),
                        ("livre_virtual_estendida", ctypes.c_ulonglong),
                    ]

                memoria = Memoria()
                memoria.tamanho = ctypes.sizeof(Memoria)
                ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memoria))  # type: ignore[attr-defined]
                return float(memoria.total)
            for linha in Path("/proc/meminfo").read_text().splitlines():
                if linha.startswith("MemTotal:"):
                    return float(linha.split()[1]) * 1024
        except Exception:  # noqa: BLE001
            logger.debug("sem informacao de RAM", exc_info=True)
        return 0.0

    @staticmethod
    def _tempo_ligado() -> str:
        segundos = 0.0
        try:
            if platform.system() == "Windows":
                import ctypes

                segundos = ctypes.windll.kernel32.GetTickCount64() / 1000  # type: ignore[attr-defined]
            else:
                segundos = float(Path("/proc/uptime").read_text().split()[0])
        except Exception:  # noqa: BLE001
            logger.debug("sem tempo ligado", exc_info=True)
            return ""
        if segundos < 3600:
            return f"{max(1, round(segundos / 60))} minutos"
        horas = int(segundos // 3600)
        minutos = round((segundos % 3600) / 60)
        return f"{horas}h{minutos:02d}"

    def ping_site(self, site: str) -> str:
        """Mede em quanto tempo um site responde (ping pelo navegador, sem terminal).

        Args:
            site: endereco do site, ex.: "youtube.com" ou "google.com".
        """
        bruto = str(site or "").strip().lower()
        bruto = re.sub(r"^https?://", "", bruto).split("/")[0].split(":")[0].strip(".")
        try:
            endereco = ipaddress.ip_address(bruto)
        except ValueError:
            endereco = None
        if (
            bruto == "localhost"
            or bruto.endswith(".local")
            or (endereco is not None and not endereco.is_global)
        ):
            return "Só meço sites públicos da internet, senhor."
        if not re.fullmatch(r"[a-z0-9][a-z0-9.-]*\.[a-z]{2,}", bruto):
            return "Diga um site válido, senhor, ex.: youtube.com."
        inicio = self._relogio()
        resposta = self._get(f"https://{bruto}/")
        if resposta is None:
            return (
                f"O site {bruto} não respondeu agora, senhor. "
                "Pode estar fora do ar ou sem internet."
            )
        milissegundos = max(0.0, (self._relogio() - inicio) * 1000)
        qualidade = (
            "rapidinho"
            if milissegundos < 300
            else "normal"
            if milissegundos < 1000
            else "meio lento"
        )
        return (
            f"O site {bruto} respondeu em {_fmt(milissegundos, 0)} milissegundos, "
            f"senhor: {qualidade}."
        )

    def arquivos_grandes(self, pasta: str = "documentos") -> str:
        """Lista os maiores arquivos de uma pasta pessoal, para achar o que ocupa espaco.

        Args:
            pasta: documentos, downloads, area de trabalho, imagens ou um caminho pessoal.
        """
        pedido = str(pasta or "documentos").strip()
        try:
            if self._guard is not None:
                raiz = self._guard.resolve(pedido)
            else:
                atalhos = {
                    "documentos": "Documents",
                    "downloads": "Downloads",
                    "area de trabalho": "Desktop",
                    "imagens": "Pictures",
                }
                nome = atalhos.get(_norm(pedido))
                raiz = Path.home() / nome if nome else Path(pedido).expanduser()
                if not raiz.resolve().is_relative_to(Path.home().resolve()):
                    return "Só olho dentro das suas pastas pessoais, senhor."
        except Exception:  # noqa: BLE001 - caminho recusado vira frase simples
            logger.info("pasta recusada em arquivos_grandes: %s", pedido)
            return "Não posso olhar essa pasta, senhor. Tente documentos, downloads ou imagens."
        if self._guard is not None and self._guard.is_protected(raiz):
            return "Essa pasta é protegida, senhor. Tente documentos, downloads ou imagens."
        if not raiz.is_dir():
            return "Não achei essa pasta, senhor. Tente documentos, downloads ou imagens."
        maiores: list[tuple[int, Path]] = []
        vistos = 0
        for atual, subpastas, arquivos in os.walk(raiz, followlinks=False):
            subpastas[:] = [s for s in subpastas if not s.startswith(".")]
            for nome in arquivos:
                vistos += 1
                if vistos > _VARREDURA_MAX:
                    break
                caminho = Path(atual) / nome
                try:
                    if caminho.is_symlink():
                        continue
                    maiores.append((caminho.stat().st_size, caminho))
                except OSError:
                    continue
            if vistos > _VARREDURA_MAX:
                break
        if not maiores:
            return "Não achei arquivos nessa pasta, senhor."
        maiores.sort(reverse=True)
        linhas = "; ".join(
            f"{caminho.name} ({_tamanho(tamanho)})" for tamanho, caminho in maiores[:8]
        )
        return f"Os maiores arquivos aí, senhor: {linhas}."

    def endereco_ip_local(self) -> str:
        """Diz o endereco IP deste computador na rede de casa."""
        try:
            if self._ip_local is not None:
                ip = str(self._ip_local()).strip()
            else:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as rede:
                    rede.settimeout(2)
                    rede.connect(("8.8.8.8", 80))  # UDP: nao envia nada, so escolhe a placa
                    ip = str(rede.getsockname()[0])
        except Exception:  # noqa: BLE001
            logger.warning("falha ao descobrir o IP local", exc_info=True)
            return (
                "Não consegui descobrir o IP deste PC agora, senhor. Confira se ele está na rede."
            )
        if not ip:
            return "Não consegui descobrir o IP deste PC agora, senhor."
        return f"O IP deste computador na sua rede é {ip}, senhor."

    # ------------------------------------------------------------- acessibilidade
    def descrever_imagem_arquivo(self, caminho: str) -> str:
        """Descreve uma imagem guardada numa pasta pessoal, para quem nao pode ve-la.

        Args:
            caminho: onde a imagem esta, ex.: "imagens/foto.jpg" ou o caminho completo.
        """
        if not str(getattr(self._settings, "api_key", "") or "").strip():
            return "Para descrever imagens eu preciso da chave do Google configurada, senhor."
        pedido = str(caminho or "").strip()
        if not pedido:
            return "Qual imagem, senhor? Diga onde ela está, ex.: imagens/foto.jpg."
        try:
            if self._guard is not None:
                arquivo = self._guard.resolve(pedido)
                if self._guard.is_protected(arquivo) or not self._guard.is_personal(arquivo):
                    return "Só descrevo imagens das suas pastas pessoais, senhor."
            else:
                arquivo = Path(pedido).expanduser()
                if not arquivo.resolve().is_relative_to(Path.home().resolve()):
                    return "Só descrevo imagens das suas pastas pessoais, senhor."
        except Exception:  # noqa: BLE001
            logger.info("imagem recusada: %s", pedido)
            return "Não posso abrir esse caminho, senhor. Tente imagens/nome-da-foto.jpg."
        mime = _EXT_IMAGEM.get(arquivo.suffix.lower())
        if mime is None:
            return "Isso não parece uma imagem, senhor. Aceito JPG, PNG, WebP, GIF e BMP."
        try:
            if not arquivo.is_file():
                return "Não achei essa imagem, senhor. Confira o nome e a pasta."
            if arquivo.stat().st_size > _IMAGEM_MAX_BYTES:
                return "Essa imagem é grande demais para mim, senhor (mais de 8 MB)."
            conteudo = arquivo.read_bytes()
        except OSError:
            logger.warning("falha ao ler imagem %s", arquivo, exc_info=True)
            return "Não consegui abrir essa imagem agora, senhor."
        try:
            if self._fabrica_gemini is not None:
                cliente = self._fabrica_gemini()
            else:
                from google import genai
                from google.genai import types

                cliente = genai.Client(
                    api_key=self._settings.api_key,
                    http_options=types.HttpOptions(
                        timeout=20_000,
                        retry_options=types.HttpRetryOptions(attempts=1),
                    ),
                )
            from google.genai import types as genai_types

            resposta = cliente.models.generate_content(
                model=getattr(self._settings, "text_model", "gemini-3.5-flash-lite"),
                contents=[
                    genai_types.Part.from_bytes(data=conteudo, mime_type=mime),
                    (
                        "Descreva esta imagem em português do Brasil para uma pessoa "
                        "que não pode vê-la: o que aparece, onde, cores principais e "
                        "qualquer texto legível. Poucas frases, direto."
                    ),
                ],
            )
            texto = str(getattr(resposta, "text", "") or "").strip()
            return texto or "Não consegui descrever essa imagem agora, senhor."
        except Exception:  # noqa: BLE001
            logger.warning("falha ao descrever imagem", exc_info=True)
            return "Não consegui descrever essa imagem agora, senhor. Tente de novo em instantes."

    def respiracao_guiada(self, tecnica: str = "") -> str:
        """Guia uma respiracao calma passo a passo (4-4-4, caixa ou 4-7-8).

        Args:
            tecnica: "4-4-4", "caixa" ou "4-7-8" (vazio usa a 4-4-4).
        """
        pedido = _norm(tecnica).replace(" ", "-")
        tecnicas = {
            "": (
                "4-4-4",
                "inspire pelo nariz contando até 4, segure o ar contando "
                "até 4 e solte pela boca contando até 4",
            ),
            "4-4-4": (
                "4-4-4",
                "inspire pelo nariz contando até 4, segure o ar contando "
                "até 4 e solte pela boca contando até 4",
            ),
            "caixa": (
                "caixa",
                "inspire contando até 4, segure até 4, solte até 4 e "
                "fique sem ar até 4, como os lados de um quadrado",
            ),
            "4-7-8": (
                "4-7-8",
                "inspire pelo nariz contando até 4, segure o ar até 7 "
                "e solte bem devagar pela boca até 8",
            ),
        }
        achada = tecnicas.get(pedido)
        if achada is None:
            return "Conheço as respirações 4-4-4, caixa e 4-7-8, senhor. Qual delas?"
        nome, passos = achada
        return (
            f"Vamos lá, senhor, respiração {nome}: sente-se confortável, feche os "
            f"olhos se quiser e {passos}. Repita 4 vezes, sem pressa. "
            "Se ficar tonto, pare e respire normal."
        )

    def alongamento_guiado(self, parte: str = "") -> str:
        """Sugere um alongamento leve para pescoco, ombros, costas, bracos, pernas ou maos.

        Args:
            parte: a parte do corpo (vazio sugere uma).
        """
        pedido = _norm(parte)
        if pedido and pedido not in _ALONGAMENTOS:
            opcoes = ", ".join(_ALONGAMENTOS)
            return f"Posso guiar alongamento de: {opcoes}, senhor."
        escolhida = pedido or self._aleatorio.choice(sorted(_ALONGAMENTOS))
        falada = {"pescoco": "pescoço", "bracos": "braços", "maos": "mãos"}.get(
            escolhida, escolhida
        )
        return (
            f"Alongamento de {falada}, senhor: {_ALONGAMENTOS[escolhida]}. "
            "Devagar e sem dor: alongar não é forçar."
        )

    def descanso_para_os_olhos(self) -> str:
        """Lembra a regra 20-20-20 para descansar os olhos da tela."""
        return (
            "Regra 20-20-20, senhor: a cada 20 minutos de tela, olhe por 20 segundos "
            "para algo a uns 6 metros de distância (a janela serve). Pisque bastante "
            "e, se der, levante para pegar água. Seus olhos agradecem."
        )

    # ------------------------------------------------------------- internet
    def buscar_cep(self, cep: str) -> str:
        """Busca o endereco de um CEP (rua, bairro, cidade e estado) pelo ViaCEP.

        Args:
            cep: o CEP, com ou sem traco.
        """
        digitos = _digitos(cep)
        if len(digitos) != 8:
            return "Um CEP tem 8 dígitos, senhor. Ex.: 01310-100."
        resposta = self._get(URL_VIACEP.format(cep=digitos))
        dados_cep = self._json(resposta)
        if not isinstance(dados_cep, dict):
            return MSG_REDE
        if dados_cep.get("erro"):
            return "Não achei esse CEP, senhor. Confira os números."
        partes = [
            str(dados_cep.get(chave) or "").strip()
            for chave in ("logradouro", "bairro", "localidade", "uf")
        ]
        endereco = ", ".join(p for p in partes if p)
        if not endereco:
            return "Não achei esse CEP, senhor. Confira os números."
        return f"O CEP {digitos[:5]}-{digitos[5:]} é: {endereco}, senhor."

    def consultar_ddd(self, ddd: str) -> str:
        """Diz de qual estado e de quais cidades e um DDD, pela BrasilAPI.

        Args:
            ddd: o DDD com 2 digitos, ex.: "11".
        """
        digitos = _digitos(ddd)
        if len(digitos) != 2:
            return "Um DDD tem 2 dígitos, senhor. Ex.: 11."
        resposta = self._get(f"{URL_BRASILAPI}/ddd/v1/{digitos}")
        if resposta is not None and resposta.status_code == 404:
            return f"O DDD {digitos} não existe, senhor."
        dados_ddd = self._json(resposta)
        if not isinstance(dados_ddd, dict):
            return MSG_REDE
        estado = str(dados_ddd.get("state") or "").strip()
        cidades = [str(c) for c in dados_ddd.get("cities") or [] if str(c).strip()]
        if not estado and not cidades:
            return f"O DDD {digitos} não existe, senhor."
        amostra = ", ".join(cidades[:6])
        resto = f" e mais {len(cidades) - 6} cidades" if len(cidades) > 6 else ""
        return f"O DDD {digitos} é de {estado}, senhor: {amostra}{resto}."

    def feriados_do_ano(self, ano: int = 0) -> str:
        """Lista os feriados nacionais do ano (ou os proximos, se for o ano atual).

        Args:
            ano: o ano desejado (0 = ano atual).
        """
        try:
            ano_int = int(ano) or self._agora().year
        except (TypeError, ValueError):
            ano_int = self._agora().year
        if not 2000 <= ano_int <= 2100:
            return "Consigo ver feriados de 2000 a 2100, senhor."
        resposta = self._get(f"{URL_BRASILAPI}/feriados/v1/{ano_int}")
        lista = self._json(resposta)
        if not isinstance(lista, list) or not lista:
            return MSG_REDE
        hoje = self._agora().date()
        itens: list[tuple[str, str]] = []
        for item in lista:
            if not isinstance(item, dict):
                continue
            data_bruta = str(item.get("date") or "")[:10]
            nome = str(item.get("name") or "").strip()
            try:
                quando = datetime.strptime(data_bruta, "%Y-%m-%d").date()
            except ValueError:
                continue
            if ano_int == hoje.year and quando < hoje:
                continue
            if nome:
                itens.append((quando.strftime("%d/%m"), nome))
        if not itens:
            return f"Não restam feriados nacionais em {ano_int}, senhor."
        linhas = "; ".join(f"{data} {nome}" for data, nome in itens[:15])
        titulo = "Próximos feriados" if ano_int == hoje.year else f"Feriados de {ano_int}"
        return f"{titulo}, senhor: {linhas}."

    def cotacao_cripto(self, moeda: str = "bitcoin") -> str:
        """Diz o preco de uma criptomoeda em reais e dolares, com a variacao de 24h.

        Args:
            moeda: bitcoin, ethereum, solana, dogecoin, cardano, xrp ou litecoin.
        """
        cripto = _CRIPTOS.get(_norm(moeda))
        if cripto is None:
            return "Acompanho bitcoin, ethereum, solana, dogecoin, cardano, xrp e litecoin, senhor."
        resposta = self._get(
            URL_COINGECKO,
            {
                "ids": cripto,
                "vs_currencies": "brl,usd",
                "include_24hr_change": "true",
            },
        )
        dados_cripto = self._json(resposta)
        valores = dados_cripto.get(cripto) if isinstance(dados_cripto, dict) else None
        if not isinstance(valores, dict) or valores.get("brl") is None:
            return MSG_REDE
        reais = _num(valores.get("brl"))
        dolares = _num(valores.get("usd"))
        variacao = _num(valores.get("brl_24h_change"))
        if reais is None:
            return MSG_REDE
        preco = _moeda(reais) if reais >= 0.01 else f"R$ {_fmt(reais, 4)}"
        partes = [f"{_CRIPTO_NOMES[cripto]} está {preco}"]
        if dolares is not None:
            partes.append(f"US$ {_fmt(dolares, 2)}")
        if variacao is not None:
            sinal = "subiu" if variacao > 0 else "caiu" if variacao < 0 else "ficou igual"
            partes.append(f"{sinal} {_fmt(abs(variacao), 1)}% nas últimas 24 horas")
        return ", ".join(partes) + ", senhor."

    def chuva_proximas_horas(self, cidade: str = "") -> str:
        """Diz a chance de chuva nas proximas horas numa cidade (Open-Meteo).

        Args:
            cidade: nome da cidade (vazio usa a cidade salva nas configuracoes).
        """
        nome = (
            " ".join(str(cidade or "").split())
            or str(getattr(self._settings, "cidade", "") or "").strip()
        )
        if not nome:
            return "Qual cidade, senhor? Diga o nome ou salve a sua cidade nas configurações."
        resposta = self._get(
            URL_GEOCODING,
            {
                "name": nome,
                "count": 1,
                "language": "pt",
                "format": "json",
            },
        )
        lugares = self._json(resposta)
        resultados = lugares.get("results") if isinstance(lugares, dict) else None
        if not resultados:
            if resposta is None or resposta.status_code >= 400:
                return MSG_REDE
            return f"Não achei a cidade {nome}, senhor. Confira o nome."
        lugar = resultados[0]
        try:
            latitude, longitude = float(lugar["latitude"]), float(lugar["longitude"])
            nome_lugar = str(lugar.get("name") or nome)
        except (KeyError, TypeError, ValueError):
            return MSG_REDE
        resposta = self._get(
            URL_FORECAST,
            {
                "latitude": latitude,
                "longitude": longitude,
                "hourly": "precipitation_probability",
                "forecast_days": 2,
                "timezone": "auto",
            },
        )
        previsao = self._json(resposta)
        horario = previsao.get("hourly") if isinstance(previsao, dict) else None
        if not isinstance(horario, dict):
            return MSG_REDE
        horas = horario.get("time") or []
        chances = horario.get("precipitation_probability") or []
        agora_texto = self._agora().strftime("%Y-%m-%dT%H")
        inicio = next((i for i, h in enumerate(horas) if str(h)[:13] >= agora_texto), 0)
        proximas: list[tuple[str, float]] = []
        for hora, chance in zip(
            horas[inicio : inicio + 6], chances[inicio : inicio + 6], strict=False
        ):
            valor = _num(chance)
            if valor is not None:
                proximas.append((str(hora)[11:16], valor))
        if not proximas:
            return MSG_REDE
        maior_hora, maior = max(proximas, key=lambda item: item[1])
        if maior < 20:
            return (
                f"Em {nome_lugar}, senhor, a chance de chuva nas próximas 6 horas "
                f"é baixa (no máximo {_fmt(maior, 0)}%). Pode sair tranquilo."
            )
        return (
            f"Em {nome_lugar}, senhor, a maior chance de chuva nas próximas 6 horas "
            f"é de {_fmt(maior, 0)}%, por volta das {maior_hora}. Melhor levar guarda-chuva."
        )

    def consultar_cnpj(self, cnpj: str) -> str:
        """Consulta os dados publicos de um CNPJ (empresa, cidade e situacao) na BrasilAPI.

        Args:
            cnpj: o CNPJ, com ou sem formatacao.
        """
        digitos = _digitos(cnpj)
        if len(digitos) != 14:
            return "Um CNPJ tem 14 dígitos, senhor. Confira o número e tente de novo."
        pesos = [[5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2], [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]]
        if not _documento_valido(digitos, pesos):
            return "Esse CNPJ não é válido, senhor: os dígitos verificadores não conferem."
        resposta = self._get(f"{URL_BRASILAPI}/cnpj/v1/{digitos}")
        if resposta is not None and resposta.status_code == 404:
            return "Não achei esse CNPJ na base pública, senhor."
        empresa = self._json(resposta)
        if not isinstance(empresa, dict):
            return MSG_REDE
        razao = str(empresa.get("razao_social") or "").strip()
        fantasia = str(empresa.get("nome_fantasia") or "").strip()
        municipio = str(empresa.get("municipio") or "").strip()
        uf = str(empresa.get("uf") or "").strip()
        situacao = str(
            empresa.get("descricao_situacao_cadastral") or empresa.get("situacao_cadastral") or ""
        ).strip()
        if not razao:
            return "Não achei esse CNPJ na base pública, senhor."
        nome = razao + (f" ({fantasia})" if fantasia and fantasia != razao else "")
        onde = f", de {municipio}/{uf}" if municipio else ""
        estado = f", situação {situacao.lower()}" if situacao else ""
        return f"Esse CNPJ é da empresa {nome}{onde}{estado}, senhor."

    # ------------------------------------------------------------- diversao
    def _jogos(self) -> dict[str, Any]:
        return self._ler_dict("jogos.json")

    def _salvar_jogo(self, chave: str, estado: dict[str, Any] | None) -> bool:
        jogos = self._jogos()
        if estado is None:
            jogos.pop(chave, None)
        else:
            jogos[chave] = estado
        return self._gravar_dict("jogos.json", jogos)

    def jogo_da_forca(self, letra: str = "") -> str:
        """Jogo da forca: sem letra comeca um jogo novo; com uma letra, tenta acertar.

        Args:
            letra: a letra do chute (vazio comeca um jogo novo).
        """
        chute = _norm(letra).replace(" ", "")
        estado = self._jogos().get("forca")
        if not chute or not isinstance(estado, dict) or not estado.get("palavra"):
            palavra, dica = self._aleatorio.choice(_FORCA_PALAVRAS)
            estado = {"palavra": palavra, "dica": dica, "letras": [], "erros": 0}
            self._salvar_jogo("forca", estado)
            desenho = " ".join("_" for _ in palavra)
            return (
                f"Jogo da forca, senhor! Palavra com {len(palavra)} letras: {desenho}. "
                f"Dica: {dica}. Diga uma letra!"
            )
        if len(chute) != 1 or not chute.isalpha():
            return "Diga uma letra só, senhor."
        palavra = str(estado["palavra"])
        letras = [str(item) for item in estado.get("letras") or []]
        erros = int(estado.get("erros") or 0)
        if chute in letras:
            return f"A letra {chute.upper()} já foi tentada, senhor. Outra!"
        letras.append(chute)
        acertou = chute in palavra
        if not acertou:
            erros += 1
        desenho = " ".join(c.upper() if c in letras else "_" for c in palavra)
        if all(c in letras for c in palavra):
            self._salvar_jogo("forca", None)
            return f"Você venceu, senhor! A palavra era {palavra.upper()}. Parabéns!"
        if erros >= 6:
            self._salvar_jogo("forca", None)
            return f"Fim de jogo, senhor: a palavra era {palavra.upper()}. Quer outra rodada?"
        estado = {
            "palavra": palavra,
            "dica": estado.get("dica", ""),
            "letras": letras,
            "erros": erros,
        }
        self._salvar_jogo("forca", estado)
        recado = "Boa, tem essa letra!" if acertou else "Não tem essa letra."
        return f"{recado} {desenho}. Erros: {erros} de 6. Próxima letra, senhor?"

    def quiz_capitais(self, resposta: str = "") -> str:
        """Quiz de capitais: sem resposta faz uma pergunta; com resposta, confere.

        Args:
            resposta: a capital respondida (vazio faz uma pergunta nova).
        """
        estado = self._jogos().get("capitais")
        chute = " ".join(str(resposta or "").split())
        if chute and isinstance(estado, dict) and estado.get("capital"):
            certa = str(estado["capital"])
            pais = str(estado.get("pais") or "")
            self._salvar_jogo("capitais", None)
            if _norm(chute) == _norm(certa) or _norm(certa) in _norm(chute):
                return f"Isso mesmo, senhor! A capital de {pais} é {certa}. Quer outra?"
            return f"Quase, senhor: a capital de {pais} é {certa}. Quer outra?"
        pais, capital = self._aleatorio.choice(_CAPITAIS)
        self._salvar_jogo("capitais", {"pais": pais, "capital": capital})
        return f"Quiz de capitais, senhor: qual é a capital de {pais}?"

    def embaralhar_palavra(self, palavra: str) -> str:
        """Embaralha as letras de uma palavra para virar desafio de anagrama.

        Args:
            palavra: a palavra para embaralhar.
        """
        limpa = _norm(palavra).replace(" ", "")
        if len(limpa) < 3 or not limpa.isalpha():
            return "Diga uma palavra com pelo menos 3 letras, senhor."
        letras = list(limpa)
        for _ in range(10):
            self._aleatorio.shuffle(letras)
            if "".join(letras) != limpa:
                break
        return f"Desafio, senhor: que palavra é {'-'.join(letras).upper()}?"

    def desafio_matematica_rapido(self, resposta: str = "") -> str:
        """Desafio de matematica: sem resposta faz uma conta; com resposta, confere.

        Args:
            resposta: o resultado da conta anterior (vazio faz uma conta nova).
        """
        estado = self._jogos().get("matematica")
        chute = _num(resposta)
        if chute is not None and isinstance(estado, dict) and "resultado" in estado:
            certa = _num(estado.get("resultado"))
            conta = str(estado.get("conta") or "")
            self._salvar_jogo("matematica", None)
            if certa is not None and abs(chute - certa) < 0.001:
                return f"Isso mesmo, senhor! {conta} = {_fmt(certa, 0)}. Quer outra?"
            return f"Quase, senhor: {conta} = {_fmt(certa or 0, 0)}. Quer outra?"
        tipo = self._aleatorio.choice(("soma", "subtracao", "multiplicacao"))
        if tipo == "multiplicacao":
            a, b = self._aleatorio.randint(3, 15), self._aleatorio.randint(3, 12)
            conta, resultado = f"{a} x {b}", a * b
        elif tipo == "subtracao":
            a, b = self._aleatorio.randint(20, 99), self._aleatorio.randint(5, 19)
            conta, resultado = f"{a} - {b}", a - b
        else:
            a, b = self._aleatorio.randint(15, 99), self._aleatorio.randint(15, 99)
            conta, resultado = f"{a} + {b}", a + b
        self._salvar_jogo("matematica", {"conta": conta, "resultado": resultado})
        return f"Desafio rápido, senhor: quanto é {conta}?"
