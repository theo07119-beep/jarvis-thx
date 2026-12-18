"""Vozes prontas do Google (Gemini Live) que a janela de configuracao oferece.

A lista e fixa (30 vozes — sao TODAS as vozes prontas do Gemini; nao existem
outras para adicionar). Para variar mais, ``PERFIS_VOZ`` traz 12 perfis prontos:
cada um combina uma dessas vozes com um estilo de fala, que entra na instrucao
do sistema da sessao Live (veja ``assistants/live_assistant.py``).
So estes ids podem ser salvos pela janela. O botao "Ouvir"
toca uma amostra curta da voz (``FRASE_AMOSTRA``). As 8 primeiras vozes ja vem com a amostra no
pacote (``ui/amostras/<Voz>.wav``); as demais geram a amostra na hora do primeiro clique,
com o TTS do Gemini e a chave do proprio usuario, e guardam em
``%APPDATA%\\Jarvis\\amostras\\`` para as proximas vezes. Sem chave ou sem internet, o
botao mostra uma mensagem simples e nada quebra.
"""

from __future__ import annotations

import base64
import io
import logging
import os
import re
import wave
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeGuard

from jarvis.config import pasta_pacote

logger = logging.getLogger(__name__)

# (id, descricao curta) na ordem dos cartoes.
# Genero e estilo conferidos na documentacao oficial do Gemini TTS (tabela de vozes).
VOZES: tuple[tuple[str, str], ...] = (
    ("Charon", "Masculina, grave e calma (padrão)"),
    ("Puck", "Masculina, animada"),
    ("Kore", "Feminina, firme"),
    ("Fenrir", "Masculina, empolgada"),
    ("Aoede", "Feminina, leve"),
    ("Leda", "Feminina, jovem"),
    ("Orus", "Masculina, firme"),
    ("Zephyr", "Feminina, clara"),
    ("Achernar", "Feminina, suave"),
    ("Algenib", "Masculina, rouca"),
    ("Autonoe", "Feminina, brilhante"),
    ("Callirhoe", "Feminina, tranquila"),
    ("Enceladus", "Masculina, soprosa"),
    ("Gacrux", "Feminina, madura"),
    ("Iapetus", "Masculina, clara"),
    ("Laomedeia", "Feminina, animada"),
    ("Pulcherrima", "Feminina, confiante"),
    ("Sadaltager", "Masculina, culta"),
    ("Sulafat", "Feminina, acolhedora"),
    ("Umbriel", "Masculina, tranquila"),
    ("Algieba", "Masculina, suave"),
    ("Despina", "Feminina, suave"),
    ("Erinome", "Feminina, clara"),
    ("Rasalgethi", "Masculina, explicativa"),
    ("Alnilam", "Masculina, firme"),
    ("Schedar", "Masculina, equilibrada"),
    ("Achird", "Masculina, amigável"),
    ("Zubenelgenubi", "Masculina, casual"),
    ("Vindemiatrix", "Feminina, delicada"),
    ("Sadachbia", "Masculina, viva"),
)
VOZ_PADRAO = "Charon"

# Perfis de voz prontos: (id, nome amigavel, voz do Gemini, descricao curta, estilo de fala).
# O estilo e uma instrucao curta para o modelo (nao e uma voz nova: a voz e sempre
# uma das 30 acima). Escolher um perfil define voz + estilo; escolher uma voz
# avulsa limpa o perfil (preferencia "perfil_voz" vazia).
PERFIS_VOZ: tuple[tuple[str, str, str, str, str], ...] = (
    (
        "mordomo",
        "Mordomo clássico",
        "Charon",
        "Formal e cordial, como um mordomo britânico",
        "Fale como um mordomo clássico: educado, formal e cordial, com frases "
        "curtas e elegantes, sem exagerar no personagem.",
    ),
    (
        "locutor",
        "Locutor animado",
        "Puck",
        "Energia de locutor de rádio",
        "Fale como um locutor animado: energia alta, ritmo vivo e entusiasmo, "
        "sem gritar e sem virar propaganda.",
    ),
    (
        "professora",
        "Professora calma",
        "Kore",
        "Explica com paciência, passo a passo",
        "Fale como uma professora calma: paciente, clara e organizada, "
        "explicando passo a passo e confirmando se ficou claro.",
    ),
    (
        "narrador",
        "Narrador de documentário",
        "Sadaltager",
        "Tom grave e pausado de documentário",
        "Fale como um narrador de documentário: tom pausado e envolvente, "
        "frases bem construídas, sem dramatizar demais.",
    ),
    (
        "amiga",
        "Amiga acolhedora",
        "Sulafat",
        "Calorosa e próxima, como uma amiga",
        "Fale como uma amiga acolhedora: calorosa, próxima e bem-humorada, "
        "com linguagem simples do dia a dia.",
    ),
    (
        "parceiro",
        "Parceiro empolgado",
        "Fenrir",
        "Empolgado com cada ideia",
        "Fale como um parceiro empolgado: animado com as ideias, incentivando "
        "e comemorando as conquistas, sem ser cansativo.",
    ),
    (
        "serena",
        "Voz serena",
        "Achernar",
        "Suave e tranquila, para relaxar",
        "Fale de forma serena: suave, tranquila e sem pressa, com frases curtas e tom acolhedor.",
    ),
    (
        "professor",
        "Professor explicativo",
        "Rasalgethi",
        "Didático, com exemplos do dia a dia",
        "Fale como um professor explicativo: didático, usando exemplos "
        "simples do dia a dia antes dos detalhes técnicos.",
    ),
    (
        "jovem",
        "Amigo jovem e casual",
        "Zubenelgenubi",
        "Descontraído, linguagem informal",
        "Fale como um amigo jovem e casual: descontraído e informal, com "
        "gírias leves e sem forçar a barra.",
    ),
    (
        "apresentadora",
        "Apresentadora confiante",
        "Pulcherrima",
        "Segura e direta, como na TV",
        "Fale como uma apresentadora confiante: segura, direta e clara, indo ao ponto sem rodeios.",
    ),
    (
        "tranquila",
        "Companheira tranquila",
        "Callirhoe",
        "Calma e boa de conversar",
        "Fale como uma companheira tranquila: calma, atenciosa e boa de "
        "conversar, sem pressa nas respostas.",
    ),
    (
        "contador",
        "Contador de histórias",
        "Gacrux",
        "Madura e envolvente, conta como história",
        "Fale como um contador de histórias: envolvente e expressivo, "
        "transformando explicações em pequenas histórias quando ajudar.",
    ),
)
PERFIS_VOZ = PERFIS_VOZ + (
    ("mordomo_ferro", "Mordomo de ferro", "Charon", "Grave, elegante e seco, mordomo de alta tecnologia",
     "Fale como um mordomo britânico de alta tecnologia: voz grave, calma, elegante, humor seco e frases precisas, chamando a pessoa de senhor, sem imitar nenhum ator."),
    ("criador", "Criador animado", "Puck", "Jovem, rápido e animado, estilo criador de vídeos",
     "Fale como um criador de vídeos jovem: rápido, animado e direto, com energia, sem gritar."),
    ("cinema", "Voz de cinema", "Fenrir", "Impactante, trailer de filme",
     "Fale como narrador de trailer de cinema: grave, pausado e impactante, sem exagerar."),
)
PERFIS_POR_ID: dict[str, tuple[str, str, str, str, str]] = {p[0]: p for p in PERFIS_VOZ}
IDS: tuple[str, ...] = tuple(id_voz for id_voz, _ in VOZES)
DESCRICOES: dict[str, str] = dict(VOZES)

AMOSTRA_MAX_BYTES = 3_000_000  # amostra de ~3 s em WAV e bem menor; acima disso, algo esta errado
FRASE_AMOSTRA = "Olá, senhor. Eu sou o Vértice, seu assistente pessoal."
ESTILO_AMOSTRA = (
    "mordomo britânico educado, calmo e cordial, falando português do Brasil com sotaque brasileiro"
)
# Mesmo modelo de TTS do scripts/gerar_amostras_voz.py.
MODELO_TTS = "gemini-3.8-flash-tts"
MSG_SEM_CHAVE = "amostra indisponível: falta a chave do Google"
MSG_GERAR_FALHOU = "amostra indisponível agora: confira a internet e tente de novo"

_TAXA_PADRAO = 24_000  # PCM 16-bit, 24 kHz, mono (saida dos modelos de TTS)


def voz_valida(id_voz: object) -> TypeGuard[str]:
    """Diz se ``id_voz`` e um dos ids da lista fixa (com a mesma grafia)."""
    return isinstance(id_voz, str) and id_voz in DESCRICOES


def pasta_amostras() -> Path:
    """Pasta das amostras do pacote (funciona em desenvolvimento e no programa instalado)."""
    return pasta_pacote() / "ui" / "amostras"


def pasta_amostras_usuario() -> Path:
    """Pasta das amostras geradas na hora (``%APPDATA%\\Jarvis\\amostras``)."""
    from jarvis import armazenamento

    return armazenamento.pasta_usuario() / "amostras"


def caminho_amostra(id_voz: object) -> Path | None:
    """Caminho da amostra do pacote, ou None se o id for invalido. Nao garante que exista."""
    if not voz_valida(id_voz):
        return None
    assert isinstance(id_voz, str)
    return pasta_amostras() / f"{id_voz}.wav"


def caminho_amostra_usuario(id_voz: object, pasta: Path | None = None) -> Path | None:
    """Caminho da amostra gerada na hora, ou None se o id for invalido."""
    if not voz_valida(id_voz):
        return None
    assert isinstance(id_voz, str)
    return (pasta or pasta_amostras_usuario()) / f"{id_voz}.wav"


def _ler_wav(caminho: Path | None) -> bytes | None:
    """Bytes do WAV se ele existir, couber no limite e comecar com RIFF; senao None."""
    if caminho is None:
        return None
    try:
        if not caminho.is_file() or caminho.stat().st_size > AMOSTRA_MAX_BYTES:
            return None
        dados = caminho.read_bytes()
    except OSError:
        logger.warning("nao consegui ler a amostra %s", caminho.name, exc_info=True)
        return None
    return dados if dados.startswith(b"RIFF") else None


def tem_amostra(id_voz: object, pasta_usuario: Path | None = None) -> bool:
    """True se a amostra ja existe (no pacote ou gerada antes na pasta do usuario)."""
    return (
        _ler_wav(caminho_amostra(id_voz)) is not None
        or _ler_wav(caminho_amostra_usuario(id_voz, pasta_usuario)) is not None
    )


def _taxa_do_mime(mime: str | None) -> int:
    """Extrai a taxa de amostragem de um mime como 'audio/L16;codec=pcm;rate=24000'."""
    achado = re.search(r"rate=(\d+)", mime or "")
    return int(achado.group(1)) if achado else _TAXA_PADRAO


def _wav_de_audio(dados: bytes, mime: str | None) -> bytes:
    """Normaliza o audio do Gemini para WAV (modelos novos ja devolvem WAV; antigos, PCM)."""
    if dados[:4] == b"RIFF":
        with wave.open(io.BytesIO(dados), "rb") as origem:
            canais = origem.getnchannels()
            largura = origem.getsampwidth()
            taxa = origem.getframerate()
            quadros = origem.readframes(origem.getnframes())
    else:
        canais, largura, taxa, quadros = 1, 2, _taxa_do_mime(mime), dados
    if not quadros:
        raise ValueError("o Google devolveu um audio vazio")
    saida = io.BytesIO()
    with wave.open(saida, "wb") as destino:
        destino.setnchannels(canais)
        destino.setsampwidth(largura)
        destino.setframerate(taxa)
        destino.writeframes(quadros)
    return saida.getvalue()


def _gerar_com_gemini(chave: str, id_voz: str, fabrica: Callable[[str], Any] | None, texto: str = FRASE_AMOSTRA, estilo: str = ESTILO_AMOSTRA) -> bytes:
    """Pede um texto ao TTS do Gemini e devolve o WAV pronto. Levanta em erro."""
    from google.genai import types

    if fabrica is not None:
        cliente = fabrica(chave)
    else:
        from google import genai

        cliente = genai.Client(
            api_key=chave,
            http_options=types.HttpOptions(
                timeout=30_000,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
    # Gemini 3.8 TTS: o texto e lido ao pe da letra; o tom vai em speech_metadata.style.
    # Modelos/SDKs sem esses campos usam o formato antigo (estilo no texto).
    campos_voz = getattr(types.VoiceConfig, "model_fields", {})
    campos_parte = getattr(types.Part, "model_fields", {})
    if "voice" in campos_voz and "speech_metadata" in campos_parte:
        voice_config = types.VoiceConfig(voice=id_voz)
        parte = types.Part(
            text=texto, speech_metadata=types.SpeechMetadata(style=estilo)
        )
    else:
        voice_config = types.VoiceConfig(
            prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=id_voz)
        )
        parte = types.Part(text=f"Fale como um {estilo}: {texto}")
    resposta = cliente.models.generate_content(
        model=MODELO_TTS,
        contents=[types.Content(role="user", parts=[parte])],
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(voice_config=voice_config),
        ),
    )
    inline = resposta.candidates[0].content.parts[0].inline_data
    dados = inline.data
    if isinstance(dados, str):
        dados = base64.b64decode(dados)
    if not dados:
        raise ValueError("a resposta do Google veio sem audio")
    return _wav_de_audio(dados, getattr(inline, "mime_type", None))


def gerar_amostra(
    id_voz: object,
    chave: str,
    *,
    fabrica: Callable[[str], Any] | None = None,
    pasta_usuario: Path | None = None,
) -> bytes | None:
    """Gera a amostra com o TTS do Gemini e guarda na pasta do usuario. None se falhar.

    A chave e a do proprio usuario (a mesma do Vértice); nunca e registrada em log.
    """
    destino = caminho_amostra_usuario(id_voz, pasta_usuario)
    if destino is None or not chave:
        return None
    assert isinstance(id_voz, str)
    try:
        wav = _gerar_com_gemini(chave, id_voz, fabrica)
        if len(wav) > AMOSTRA_MAX_BYTES:
            logger.warning("amostra gerada da voz %s grande demais; descartada", id_voz)
            return None
        destino.parent.mkdir(parents=True, exist_ok=True)
        temporario = destino.with_suffix(".wav.tmp")
        temporario.write_bytes(wav)
        os.replace(temporario, destino)
    except Exception:  # noqa: BLE001 - gerar amostra nunca derruba a janela
        logger.warning("nao consegui gerar a amostra da voz %s", id_voz, exc_info=True)
        return None
    logger.info("amostra da voz %s gerada e guardada", id_voz)
    return wav


def amostra_data_url(
    id_voz: object,
    chave: str = "",
    *,
    fabrica: Callable[[str], Any] | None = None,
    pasta_usuario: Path | None = None,
) -> tuple[str | None, str]:
    """Amostra como ``data:audio/wav;base64,...`` e a mensagem (vazia quando deu certo).

    Ordem: amostra do pacote, amostra ja gerada na pasta do usuario e, por ultimo,
    gerar agora com o TTS do Gemini usando a chave do usuario (e guardar para depois).
    """
    if not voz_valida(id_voz):
        return None, "amostra indisponível"
    dados = _ler_wav(caminho_amostra(id_voz)) or _ler_wav(
        caminho_amostra_usuario(id_voz, pasta_usuario)
    )
    if dados is None:
        if not chave:
            return None, MSG_SEM_CHAVE
        dados = gerar_amostra(id_voz, chave, fabrica=fabrica, pasta_usuario=pasta_usuario)
        if dados is None:
            return None, MSG_GERAR_FALHOU
    return "data:audio/wav;base64," + base64.b64encode(dados).decode("ascii"), ""


def lista_para_janela() -> list[dict[str, object]]:
    """``[{id, descricao, tem_amostra}]`` na ordem dos cartoes.

    ``tem_amostra`` e sempre True: toda voz da para ouvir (a amostra vem no pacote, ja
    foi gerada antes ou e gerada na hora do clique com a chave do usuario).
    """
    return [
        {"id": id_voz, "descricao": descricao, "tem_amostra": True} for id_voz, descricao in VOZES
    ]


def perfil_valido(id_perfil: object) -> TypeGuard[str]:
    """Diz se ``id_perfil`` e um dos ids de ``PERFIS_VOZ`` (com a mesma grafia)."""
    return isinstance(id_perfil, str) and id_perfil in PERFIS_POR_ID


def perfil_por_id(id_perfil: object) -> dict[str, str] | None:
    """Perfil como ``{id, nome, voz, descricao, estilo}``, ou None se nao existir."""
    if not perfil_valido(id_perfil):
        return None
    id_, nome, voz, descricao, estilo = PERFIS_POR_ID[id_perfil]
    return {"id": id_, "nome": nome, "voz": voz, "descricao": descricao, "estilo": estilo}


def lista_perfis_para_janela() -> list[dict[str, str]]:
    """Perfis de voz para a engrenagem, na ordem dos cartoes (sem o estilo inteiro)."""
    return [
        {"id": id_, "nome": nome, "voz": voz, "descricao": descricao}
        for id_, nome, voz, descricao, _estilo in PERFIS_VOZ
    ]


def gerar_fala(texto: str, id_voz: str, estilo: str, chave: str, fabrica: Any = None) -> bytes | None:
    """Narra um texto qualquer com o TTS do Gemini (chave do usuário). None se falhar."""
    limpo = " ".join(str(texto or "").split())[:1200]
    if not limpo or not chave or not voz_valida(id_voz):
        return None
    try:
        return _gerar_com_gemini(chave, id_voz, fabrica, limpo, estilo or ESTILO_AMOSTRA)
    except Exception:  # noqa: BLE001
        logger.warning("TTS falhou para a voz %s", id_voz, exc_info=True)
        return None
