"""Ferramentas de YouTube do Jarvis: ideias, titulos, roteiros e links do canal.

As ferramentas de TEXTO pedem ao Gemini (o mesmo cliente de texto do projeto) e devolvem
o texto pronto; para salvar, o Jarvis encadeia com ``create_text_file`` (veja a persona).
As de ABRIR so abrem enderecos no navegador padrao: o Studio e o canal configurado em
``Settings.canal_youtube`` (engrenagem > Geral); sem canal configurado, abre a pagina
"Voce" do YouTube e pede para configurar.
"""

from __future__ import annotations

import logging
import webbrowser
from collections.abc import Callable
from typing import TYPE_CHECKING

from google import genai
from google.genai import types

if TYPE_CHECKING:
    from jarvis.config import Settings

logger = logging.getLogger(__name__)

STUDIO_URL = "https://studio.youtube.com"
CANAL_PADRAO_URL = "https://www.youtube.com/feed/you"
TEMA_MAX_CHARS = 200
MSG_TEMA_VAZIO = "Diga o tema, senhor: por exemplo, placa de vídeo barata."
MSG_TEMA_LONGO = "Esse tema é comprido demais. Diga em poucas palavras."
MSG_GOOGLE_FALHOU = "Senhor, não consegui falar com o Google agora. Tente de novo em instantes."

PROMPT_IDEIAS = (
    "Você é um estrategista de YouTube. Sugira 5 ideias de vídeo sobre: {tema}. "
    "Para cada ideia: um título provisório e uma frase dizendo por que ela funciona para o "
    "público do canal. Responda em português do Brasil, direto e curto."
)
PROMPT_TITULOS = (
    "Crie 5 títulos chamativos para um vídeo do YouTube sobre: {tema}. "
    "Títulos curtos (até 60 caracteres), em português do Brasil, sem clickbait mentiroso. "
    "Devolva só a lista numerada."
)
PROMPT_ROTEIRO = (
    "Escreva um roteiro de Shorts de uns 30 segundos sobre: {tema}. Estrutura: gancho "
    "forte nos 2 primeiros segundos; 3 blocos curtos com a informação principal; pergunta "
    "final para os comentários. Escreva as falas prontas para gravar, em português do "
    "Brasil, frases curtas."
)
PROMPT_DESCRICAO = (
    "Escreva a descrição e as hashtags de um vídeo do YouTube sobre: {tema}. "
    "Descrição: 2 ou 3 frases convidando a assistir e a se inscrever. Depois, 8 hashtags em "
    "português, numa linha. Responda em português do Brasil."
)
PROMPT_THUMBNAIL = (
    "Crie 5 textos curtos e chamativos para a thumbnail de um vídeo do YouTube sobre: "
    "{tema}. Cada texto com no máximo 5 palavras, em português do Brasil, em caixa "
    "alta, sem clickbait mentiroso. Devolva só a lista numerada."
)
PROMPT_ROTEIRO_LONGO = (
    "Escreva um roteiro estruturado de vídeo longo (8 a 10 minutos) sobre: {tema}. "
    "Estrutura: introdução com gancho forte; 3 a 4 blocos com os pontos principais; "
    "conclusão com chamada para se inscrever no canal. Escreva as falas prontas para "
    "gravar, em português do Brasil, frases curtas."
)
PROMPT_PLANO_SEMANA = (
    "Crie um plano de postagem de 1 semana para um canal do YouTube, sobre: {tema}. "
    "O plano tem 3 Shorts e 1 vídeo longo na semana. Para cada vídeo, diga o dia da "
    "semana, o formato (Shorts ou vídeo longo), o título e o gancho. Devolva como uma "
    "lista, em português do Brasil, direto e curto."
)


def _gerar_com_gemini(settings: Settings, prompt: str) -> str:
    """Uma pergunta ao Gemini (texto); erro vira mensagem simples, nunca excecao."""
    try:
        cliente = genai.Client(
            api_key=settings.api_key,
            http_options=types.HttpOptions(
                timeout=12_000,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        resposta = cliente.models.generate_content(model=settings.text_model, contents=prompt)
        texto = (resposta.text or "").strip()
        return texto or MSG_GOOGLE_FALHOU
    except Exception:  # noqa: BLE001 - a ferramenta nunca levanta (o safe_tool tambem cobre)
        logger.warning("falha ao gerar texto de YouTube", exc_info=True)
        return MSG_GOOGLE_FALHOU


def _abrir_no_navegador(url: str) -> None:
    webbrowser.open(url)


def _tema(tema: object) -> tuple[str | None, str]:
    """Tema limpo e curto, ou (None, mensagem) quando nao da para usar."""
    texto = " ".join(str(tema).split())
    if not texto:
        return None, MSG_TEMA_VAZIO
    if len(texto) > TEMA_MAX_CHARS:
        return None, MSG_TEMA_LONGO
    return texto, ""


class YouTubeTools:
    """Ideias, titulos, roteiros e links do canal do YouTube configurado."""

    TOOL_NAMES: tuple[str, ...] = (
        "ideia_video",
        "titulo_video",
        "roteiro_shorts",
        "descricao_hashtags",
        "ideia_thumbnail",
        "roteiro_video_longo",
        "planejar_semana",
        "abrir_youtube_studio",
        "abrir_meu_canal",
    )

    def __init__(
        self,
        settings: Settings,
        gerador: Callable[[str], str] | None = None,
        abrir: Callable[[str], object] | None = None,
    ) -> None:
        """Cria as ferramentas de YouTube.

        Args:
            settings: configuracoes (chave e modelo de texto do Gemini; canal_youtube
                e o endereco do canal de quem usa, vazio se nao configurou).
            gerador: gera texto a partir de um prompt (injetavel em testes). None usa o Gemini.
            abrir: abre uma URL (injetavel em testes). None usa o navegador padrao.
        """
        self._settings = settings
        self._gerador = gerador or (lambda prompt: _gerar_com_gemini(settings, prompt))
        self._abrir = abrir

    def _abrir_url(self, url: str) -> None:
        (self._abrir or _abrir_no_navegador)(url)

    def _texto(self, modelo: str, tema: object) -> str:
        texto, erro = _tema(tema)
        if texto is None:
            return erro
        try:
            return self._gerador(modelo.format(tema=texto))
        except Exception:  # noqa: BLE001 - a ferramenta nunca levanta
            logger.warning("falha ao gerar texto de YouTube", exc_info=True)
            return MSG_GOOGLE_FALHOU

    def ideia_video(self, tema: str) -> str:
        """Sugere 5 ideias de vídeo sobre um tema, para o seu canal.

        Args:
            tema: o assunto do vídeo, ex.: "placa de vídeo barata".
        """
        return self._texto(PROMPT_IDEIAS, tema)

    def titulo_video(self, tema: str) -> str:
        """Cria 5 títulos chamativos para um vídeo sobre um tema.

        Args:
            tema: o assunto do vídeo, ex.: "RX 6600".
        """
        return self._texto(PROMPT_TITULOS, tema)

    def roteiro_shorts(self, tema: str) -> str:
        """Cria um roteiro de Shorts de uns 30 segundos sobre um tema.

        Args:
            tema: o assunto do Shorts, ex.: "placa de vídeo barata".
        """
        return self._texto(PROMPT_ROTEIRO, tema)

    def descricao_hashtags(self, tema: str) -> str:
        """Cria a descrição e as hashtags de um vídeo sobre um tema.

        Args:
            tema: o assunto do vídeo, ex.: "montar PC gamer barato".
        """
        return self._texto(PROMPT_DESCRICAO, tema)

    def ideia_thumbnail(self, tema: str) -> str:
        """Cria 5 textos curtos e chamativos para a thumbnail de um vídeo sobre um tema.

        Args:
            tema: o assunto do vídeo, ex.: "RX 6600".
        """
        return self._texto(PROMPT_THUMBNAIL, tema)

    def roteiro_video_longo(self, tema: str) -> str:
        """Cria um roteiro de vídeo longo (8 a 10 minutos) sobre um tema.

        Args:
            tema: o assunto do vídeo, ex.: "montar PC gamer barato".
        """
        return self._texto(PROMPT_ROTEIRO_LONGO, tema)

    def planejar_semana(self, tema: str) -> str:
        """Cria um plano de postagem de 1 semana (3 Shorts + 1 vídeo longo) sobre um tema.

        Args:
            tema: o assunto da semana, ex.: "placa de vídeo barata".
        """
        return self._texto(PROMPT_PLANO_SEMANA, tema)

    def abrir_youtube_studio(self) -> str:
        """Abre o YouTube Studio no navegador padrão."""
        self._abrir_url(STUDIO_URL)
        logger.info("YouTube Studio aberto")
        return "YouTube Studio aberto no navegador."

    def abrir_meu_canal(self) -> str:
        """Abre o seu canal do YouTube (o configurado em Geral) no navegador padrão."""
        canal = (self._settings.canal_youtube or "").strip()
        if canal:
            self._abrir_url(canal)
            logger.info("canal do YouTube aberto")
            return "Seu canal aberto no navegador."
        self._abrir_url(CANAL_PADRAO_URL)
        logger.info("canal nao configurado; pagina Voce do YouTube aberta")
        return (
            "Abri a sua página no YouTube, senhor. Para abrir direto o seu canal, "
            'configure o endereço dele na engrenagem, em Geral, em "Seu canal no YouTube".'
        )
