"""Ferramentas de diversão e utilidades rápidas (0.17.0 e 0.18.0): tudo local.

Piadas, charadas, dados, sorteios, senha forte (só mostra, nunca salva), contas
rápidas de estudo (idade, IMC, regra de três, porcentagem, média, tabuada),
texto (contar, inverter, soletrar), cores, palavra em inglês do dia, Ideias
para o canal e bloquear a tela do Windows. Nenhuma ferramenta levanta excecao:
entrada estranha vira uma frase simples pedindo o dado de novo.
"""

from __future__ import annotations

import colorsys
import logging
import random
import re
import secrets
import string
import sys
from datetime import date, datetime

logger = logging.getLogger(__name__)

MSG_DATA = "Diga a data assim, senhor: dia, mês e ano. Exemplo: 14 de fevereiro de 2013."
MSG_NUMERO = "Diga um número válido, senhor."
MSG_TEXTO_VAZIO = "Diga o texto, senhor."

_DIAS_SEMANA = (
    "segunda-feira",
    "terça-feira",
    "quarta-feira",
    "quinta-feira",
    "sexta-feira",
    "sábado",
    "domingo",
)
_MESES = {
    "janeiro": 1,
    "fevereiro": 2,
    "marco": 3,
    "abril": 4,
    "maio": 5,
    "junho": 6,
    "julho": 7,
    "agosto": 8,
    "setembro": 9,
    "outubro": 10,
    "novembro": 11,
    "dezembro": 12,
}

_PIADAS = (
    "Por que o computador foi ao médico? Porque estava com vírus!",
    "O que o zero disse para o oito? Que cinto maneiro!",
    "Por que a galinha atravessou a rua? Para chegar do outro lado!",
    "Qual e o contrário de volátil? Vem ca, sobrinho!",
    "Por que o livro de matemática estava triste? Porque tinha muitos problemas!",
    "O que o tomate foi fazer no banco? Tirar extrato!",
    "Por que o robo foi de férias? Para recarregar as baterias!",
    "Qual e o animal mais antigo? A zebra, porque ela e em preto e branco!",
    "O que um semáforo disse para o outro? Não olhe, estou mudando!",
    "Por que a vaca foi para o espaço? Para ver a Via Láctea!",
    "Como o Batman faz para entrar na Batcaverna? Ele bat-na porta!",
    "Por que o programador confunde Halloween com Natal? Porque OCT 31 e igual a DEC 25!",
)
_CHARADAS = (
    ("O que é, o que é: tem cabeça e tem dente, mas não e bicho nem gente?", "o alho"),
    ("O que é, o que é: quanto mais se tira, maior fica?", "o buraco"),
    ("O que é, o que é: tem pes mas não anda, tem costas mas não deita?", "a cadeira"),
    ("O que é, o que é: entra na água e não se molha?", "a sombra"),
    ("O que é, o que é: tem olho mas não ve?", "a agulha"),
    ("O que é, o que é: corre sem pernas e voa sem asas?", "o vento"),
    ("O que é, o que é: está sempre na sua frente, mas você nunca ve?", "o futuro"),
    ("O que é, o que é: tem chaves mas não abre porta nenhuma?", "o piano"),
    ("O que é, o que é: quanto mais seca, mais molhada fica?", "a toalha"),
    ("O que é, o que é: nasce grande e morre pequeno?", "a vela"),
)
_FATOS = (
    "O coração de um camarão fica na cabeça dele.",
    "Polvos tem três corações e sangue azul.",
    "A Lua está se afastando da Terra cerca de 4 centímetros por ano.",
    "Um dia em Venus dura mais do que um ano em Venus.",
    "As abelhas conseguem reconhecer rostos humanos.",
    "O som viaja cerca de 4 vezes mais rápido na água do que no ar.",
    "Existem mais combinações possíveis num baralho embaralhado do que átomos na Terra.",
    "O primeiro videogame da história foi criado em 1958 e era um tenis bem simples.",
    "Girafas dormem só uns 30 minutos por dia, em cochilos curtinhos.",
    "A água quente pode congelar mais rápido do que a água fria. Isso se chama efeito Mpemba.",
    "O cérebro humano gera eletricidade suficiente para acender uma lâmpada pequena.",
    "Flamingos nascem cinzentos; eles ficam rosas por causa da comida.",
)
_TRAVA_LINGUAS = (
    "O rato roeu a roupa do rei de Roma.",
    "Três pratos de trigo para três tigres tristes.",
    "A aranha arranha a rã, a rã arranha a aranha.",
    "Num ninho de mafagafos ha sete mafagafinhos.",
    "O peito do pe de Pedro e preto.",
    "Fala, arara loura. A arara loura falara.",
    "Casa suja, chão sujo.",
    "Luzia lustrava o lustre listrado.",
)
_FRASES = (
    "Você não precisa ser o melhor hoje, só melhor do que ontem.",
    "Quem tenta já está na frente de quem nem começou.",
    "Erro não e fracasso, e o mapa do caminho certo.",
    "Pequenos passos todo dia vencem grandes planos parados.",
    "Acredite: o seu eu do futuro está torcendo por você agora.",
    "Coragem e fazer mesmo com um friozinho na barriga.",
    "Ninguém nasce sabendo; todo craque já foi iniciante.",
    "Se cansar, descanse. Só não desista.",
    "O segredo e começar antes de se sentir pronto.",
    "Você e mais capaz do que imagina, senhor.",
)
_PALAVRAS_INGLES = (
    ("brave", "corajoso", "You are brave! (Você e corajoso!)"),
    ("dream", "sonho", "Follow your dream. (Siga o seu sonho.)"),
    ("friend", "amigo", "You are my friend. (Você e meu amigo.)"),
    ("happy", "feliz", "I am happy today. (Estou feliz hoje.)"),
    ("learn", "aprender", "I love to learn. (Eu adoro aprender.)"),
    ("strong", "forte", "Stay strong! (Continue forte!)"),
    ("light", "luz", "Turn on the light. (Acenda a luz.)"),
    ("game", "jogo", "This game is fun. (Este jogo e divertido.)"),
    ("future", "futuro", "The future is bright. (O futuro e brilhante.)"),
    ("music", "música", "I like this music. (Eu gosto desta música.)"),
    ("world", "mundo", "Hello, world! (Ola, mundo!)"),
    ("star", "estrela", "You are a star. (Você e uma estrela.)"),
    ("power", "poder/força", "Knowledge is power. (Conhecimento e poder.)"),
    ("smile", "sorriso", "Smile! (Sorria!)"),
)
_DESAFIOS_VIDEO = (
    "Grave um video usando só objetos da cor azul.",
    "Explique um tema difícil em exatamente 30 segundos.",
    "Mostre seu setup em 3 ângulos diferentes, estilo cinema.",
    "Reaja ao seu video mais antigo e compare o que mudou.",
    "Ensine algo que você sabe para alguem que nunca ouviu falar disso.",
    "Faca um ranking dos seus 5 jogos favoritos, do pior ao melhor.",
    "Grave a abertura do video de trás para frente e inverta na edição.",
    "Responda as 5 perguntas que mais te fazem, sem enrolar.",
    "Monte o PC dos sonhos com um orçamento imaginário de 1 milhao.",
    "Conte uma história engraçada que aconteceu com você jogando.",
)
_E_SE = (
    "E se os gatos mandassem no mundo por um dia?",
    "E se você acordasse com o poder de voar, mas só por 1 hora?",
    "E se os videogames fossem a escola oficial?",
    "E se a Lua fosse feita de queijo de verdade?",
    "E se você pudesse conversar com o seu eu de 30 anos?",
    "E se chovesse suco de laranja uma vez por semana?",
    "E se os robôs tivessem sonhos?",
    "E se você fosse o dono do YouTube por um dia?",
)
_CORES = (
    ("vermelho", "#E53935"),
    ("azul", "#1E88E5"),
    ("verde", "#43A047"),
    ("amarelo", "#FDD835"),
    ("roxo", "#8E24AA"),
    ("laranja", "#FB8C00"),
    ("rosa", "#EC407A"),
    ("turquesa", "#00ACC1"),
    ("lima", "#C0CA33"),
    ("índigo", "#3949AB"),
    ("coral", "#FF7043"),
    ("menta", "#26A69A"),
)

_HISTORIAS = (
    "Era uma vez um robozinho que tinha medo do escuro. Toda noite ele acendia a própria "
    "luzinha e contava as estrelas até dormir. Um dia, uma estrela piscou de volta para ele. "
    "Desde então, ele nunca mais teve medo: sabia que tinha uma amiga no céu.",
    "Numa vila bem pequena, um gato chamado Biscoito aprendeu a abrir a porta da padaria. "
    "Em vez de roubar pão, ele passou a entregar os pedidos dos vizinhos. Virou o entregador "
    "mais rápido da vila e ganhava um biscoito por entrega.",
    "Uma menina guardava sonhos numa caixa de sapato. Toda vez que um sonho se realizava, "
    "ela colocava uma pedrinha brilhante no lugar. Quando a caixa encheu de pedrinhas, ela "
    "percebeu que tinha realizado mais sonhos do que imaginava.",
    "O velho farol estava cansado de ficar sozinho. Um dia, um passarinho fez ninho no topo "
    "dele e passou a contar as histórias do mar. O farol continuou guiando os navios, mas "
    "agora sempre com companhia.",
    "Um dragãozinho soltava bolhas de sabão em vez de fogo, e todos riam dele. Até o dia em "
    "que a festa da cidade precisou de bolhas gigantes para enfeitar a praça. Ele virou a "
    "estrela da festa, do jeitinho que era.",
)
_VERDADES = (
    "Qual foi a coisa mais engraçada que já aconteceu com você?",
    "Qual é o seu maior talento escondido?",
    "Se pudesse ter um superpoder, qual seria?",
    "Qual comida você comeria todo dia sem enjoar?",
    "Qual foi o melhor dia da sua vida até agora?",
    "O que você faria se ganhasse um milhão de reais?",
)
_DESAFIOS_LEVES = (
    "Imite um animal até alguém adivinhar qual é.",
    "Fale uma frase inteira sem usar a letra A.",
    "Dance por 10 segundos sem música.",
    "Faça a careta mais engraçada que conseguir.",
    "Conte uma piada; se ninguém rir, faça 5 polichinelos.",
    "Equilibre um livro na cabeça e ande 5 passos.",
)
_FRASES_DIA = (
    "Quem planta paciência, colhe resultado.",
    "A pressa é inimiga da perfeição, mas amiga de quem já treinou.",
    "Um sorriso abre portas que a força não abre.",
    "Aprender é o único tesouro que ninguém rouba.",
    "O rio não tem pressa, mas chega ao mar.",
    "Gentileza gera gentileza.",
    "Quem ouve aprende duas vezes.",
    "A curiosidade é a mãe de todas as invenções.",
    "Pequenas vitórias também merecem comemoração.",
    "O melhor momento para começar era ontem; o segundo melhor é agora.",
    "Amigo de verdade é quem torce por você em voz alta.",
    "A imaginação é a oficina da mente.",
    "Quem cuida do hoje, colhe o amanhã.",
    "Errar tentando vale mais que acertar sem tentar.",
)
_HOROSCOPO = (
    "Hoje é um ótimo dia para aprender algo novo, senhor.",
    "A sorte favorece quem ajuda os amigos hoje.",
    "Uma ideia boa pode aparecer do nada: anote antes de esquecer.",
    "Dia perfeito para organizar suas coisas e achar o que estava perdido.",
    "Alguém vai te fazer rir hoje. Aproveite!",
    "Sua criatividade está em alta: crie alguma coisa.",
    "Um pequeno esforço hoje vira uma grande vitória depois.",
    "Dia de recarregar as energias e descansar a cabeça.",
)
_SIGNOS = (
    "aries",
    "touro",
    "gemeos",
    "cancer",
    "leao",
    "virgem",
    "libra",
    "escorpiao",
    "sagitario",
    "capricornio",
    "aquario",
    "peixes",
)
_PETS = (
    "Biscoito",
    "Pipoca",
    "Thor",
    "Mel",
    "Fumaça",
    "Bolinha",
    "Zeca",
    "Luna",
    "Simba",
    "Nina",
    "Caramelo",
    "Estrela",
    "Pingo",
    "Frida",
    "Trovão",
    "Cacau",
)
_EMOJIS = ("🚀", "🎮", "🤖", "⭐", "🔥", "🎧", "⚽", "🍕", "🐱", "🌈", "💡", "🏆")
_RIMAS = {
    "ao": ("coração", "avião", "balão", "canção", "limão"),
    "or": ("amor", "flor", "calor", "tambor", "valor"),
    "eu": ("céu", "chapéu", "véu", "troféu", "meu"),
    "ia": ("alegria", "magia", "poesia", "melodia", "energia"),
    "ade": ("cidade", "amizade", "verdade", "saudade", "liberdade"),
    "ento": ("vento", "momento", "pensamento", "movimento", "talento"),
    "ar": ("mar", "sonhar", "brilhar", "cantar", "lugar"),
    "ez": ("vez", "talvez", "xadrez", "rapidez", "timidez"),
}
_EXTENSO_UNIDADES = (
    "zero",
    "um",
    "dois",
    "três",
    "quatro",
    "cinco",
    "seis",
    "sete",
    "oito",
    "nove",
    "dez",
    "onze",
    "doze",
    "treze",
    "quatorze",
    "quinze",
    "dezesseis",
    "dezessete",
    "dezoito",
    "dezenove",
)
_EXTENSO_DEZENAS = (
    "",
    "",
    "vinte",
    "trinta",
    "quarenta",
    "cinquenta",
    "sessenta",
    "setenta",
    "oitenta",
    "noventa",
)
_EXTENSO_CENTENAS = (
    "",
    "cento",
    "duzentos",
    "trezentos",
    "quatrocentos",
    "quinhentos",
    "seiscentos",
    "setecentos",
    "oitocentos",
    "novecentos",
)


def _extenso_ate_999(numero: int) -> str:
    if numero == 100:
        return "cem"
    partes = []
    centena, resto = divmod(numero, 100)
    if centena:
        partes.append(_EXTENSO_CENTENAS[centena])
    if resto:
        if resto < 20:
            partes.append(_EXTENSO_UNIDADES[resto])
        else:
            dezena, unidade = divmod(resto, 10)
            partes.append(_EXTENSO_DEZENAS[dezena])
            if unidade:
                partes.append(_EXTENSO_UNIDADES[unidade])
    return " e ".join(partes) if partes else "zero"


def _sem_acento(texto: str) -> str:
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def _numero(valor: float | int | str) -> float | None:
    try:
        return float(
            str(valor).strip().replace(".", "").replace(",", ".")
            if isinstance(valor, str) and "," in valor
            else valor
        )
    except (TypeError, ValueError):
        return None


def _data(texto: str) -> date | None:
    limpo = _sem_acento(str(texto).strip().lower())
    for formato in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%y"):
        try:
            return datetime.strptime(limpo, formato).date()
        except ValueError:
            pass
    achado = re.search(r"(\d{1,2})\s+de\s+([a-z]+)\s+de\s+(\d{4})", limpo)
    if achado and achado.group(2) in _MESES:
        try:
            return date(int(achado.group(3)), _MESES[achado.group(2)], int(achado.group(1)))
        except ValueError:
            return None
    return None


def _fmt(valor: float) -> str:
    if valor == int(valor):
        return str(int(valor))
    return f"{valor:.2f}".rstrip("0").rstrip(".").replace(".", ",")


class DiversaoTools:
    """Diversão e utilidades rápidas: tudo local, sem internet e sem arquivos."""

    TOOL_NAMES: tuple[str, ...] = (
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
        "palavra_ingles_do_dia",
        "nome_de_canal",
        "desafio_video",
        "ideia_e_se",
        "bloquear_tela",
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
    )

    def __init__(self, rng: random.Random | None = None) -> None:
        """Cria as ferramentas (rng injetavel para os testes serem previsiveis)."""
        self._rng = rng or random.Random()
        self._segredo: int | None = None  # jogo de adivinhar número em andamento
        self._tentativas = 0

    # ------------------------------------------------------------- diversão
    def contar_piada(self) -> str:
        """Conta uma piada curta e engraçada."""
        return self._rng.choice(_PIADAS)

    def charada(self) -> str:
        """Faz uma charada (o que e, o que e) para o senhor tentar adivinhar."""
        pergunta, resposta = self._rng.choice(_CHARADAS)
        return (
            f"Charada, senhor: {pergunta} "
            f"(Resposta secreta: {resposta}. Só revele se ele desistir ou pedir.)"
        )

    def fato_curioso(self) -> str:
        """Conta um fato curioso e verdadeiro sobre o mundo."""
        return "Fato curioso, senhor: " + self._rng.choice(_FATOS)

    def cara_ou_coroa(self) -> str:
        """Joga uma moeda: cara ou coroa."""
        return f"Jogando a moeda... caiu {self._rng.choice(('CARA', 'COROA'))}, senhor!"

    def rolar_dado(self, lados: int = 6, quantidade: int = 1) -> str:
        """Rola dados (ex.: um dado de 20 lados, ou dois dados de 6).

        Args:
            lados: quantos lados tem o dado (2 a 1000). Padrão 6.
            quantidade: quantos dados rolar (1 a 20). Padrão 1.
        """
        lados = max(2, min(1000, int(lados or 6)))
        quantidade = max(1, min(20, int(quantidade or 1)))
        resultados = [self._rng.randint(1, lados) for _ in range(quantidade)]
        if quantidade == 1:
            return f"Rolando o dado de {lados} lados... saiu {resultados[0]}, senhor!"
        lista = ", ".join(str(r) for r in resultados)
        return (
            f"Rolando {quantidade} dados de {lados} lados... saiu {lista}. "
            f"Total: {sum(resultados)}, senhor!"
        )

    def numero_aleatorio(self, minimo: int = 1, maximo: int = 100) -> str:
        """Sorteia um número inteiro entre o minimo e o maximo.

        Args:
            minimo: menor número possível. Padrão 1.
            maximo: maior número possível. Padrão 100.
        """
        minimo, maximo = int(minimo), int(maximo)
        if minimo > maximo:
            minimo, maximo = maximo, minimo
        sorteado = self._rng.randint(minimo, maximo)
        return f"Número sorteado entre {minimo} e {maximo}: {sorteado}, senhor!"

    def pedra_papel_tesoura(self, escolha: str) -> str:
        """Joga pedra, papel e tesoura contra o senhor.

        Args:
            escolha: o que o senhor jogou: "pedra", "papel" ou "tesoura".
        """
        sua = _sem_acento(str(escolha).strip().lower())
        if sua not in ("pedra", "papel", "tesoura"):
            return "Escolha pedra, papel ou tesoura, senhor."
        minha = self._rng.choice(("pedra", "papel", "tesoura"))
        vence = {"pedra": "tesoura", "tesoura": "papel", "papel": "pedra"}
        if sua == minha:
            fim = "Empate!"
        elif vence[sua] == minha:
            fim = "O senhor venceu, parabéns!"
        else:
            fim = "Eu venci desta vez, senhor!"
        return f"O senhor jogou {sua} e eu joguei {minha}. {fim}"

    def sortear_nome(self, nomes: str) -> str:
        """Sorteia um nome de uma lista separada por vírgulas.

        Args:
            nomes: os nomes separados por vírgula, ex.: "Ana, Bruno, Carla".
        """
        lista = [n.strip() for n in re.split(r"[,;]", str(nomes)) if n.strip()]
        if len(lista) < 2:
            return "Diga pelo menos dois nomes separados por vírgula, senhor."
        return f"Sorteando entre {len(lista)} nomes... o escolhido foi: {self._rng.choice(lista)}!"

    def trava_lingua(self) -> str:
        """Fala um trava-lingua para o senhor tentar repetir rápido."""
        return "Tente repetir três vezes rápido, senhor: " + self._rng.choice(_TRAVA_LINGUAS)

    def frase_motivacional(self) -> str:
        """Fala uma frase motivacional para animar o senhor."""
        return self._rng.choice(_FRASES)

    # ------------------------------------------------------------ utilidades
    def gerar_senha(self, tamanho: int = 16) -> str:
        """Gera uma senha forte e mostra (não salva em lugar nenhum).

        Args:
            tamanho: quantos caracteres a senha tera (8 a 64). Padrão 16.
        """
        tamanho = max(8, min(64, int(tamanho or 16)))
        alfabeto = string.ascii_letters + string.digits + "!@#$%&*+-_=?"
        senha = "".join(secrets.choice(alfabeto) for _ in range(tamanho))
        return (
            f"Senha forte gerada, senhor: {senha} "
            "Guarde num lugar seguro; eu não salvei ela em lugar nenhum."
        )

    def contar_texto(self, texto: str) -> str:
        """Conta palavras, caracteres e frases de um texto.

        Args:
            texto: o texto para contar.
        """
        texto = str(texto)
        if not texto.strip():
            return MSG_TEXTO_VAZIO
        palavras = len(texto.split())
        frases = len([f for f in re.split(r"[.!?]+", texto) if f.strip()])
        return (
            f"O texto tem {palavras} palavra(s), {len(texto)} caracteres "
            f"({len(texto.replace(' ', ''))} sem espaços) e {frases} frase(s), senhor."
        )

    def inverter_texto(self, texto: str) -> str:
        """Inverte um texto, de trás para frente.

        Args:
            texto: o texto para inverter.
        """
        texto = str(texto).strip()
        if not texto:
            return MSG_TEXTO_VAZIO
        return f"De trás para frente fica: {texto[::-1]}"

    def transformar_texto(self, texto: str, modo: str = "maiúsculas") -> str:
        """Transforma o texto em maiúsculas, minúsculas ou começando cada palavra grande.

        Args:
            texto: o texto para transformar.
            modo: "maiúsculas", "minúsculas" ou "título".
        """
        texto = str(texto).strip()
        if not texto:
            return MSG_TEXTO_VAZIO
        modo = _sem_acento(str(modo).strip().lower())
        if modo.startswith("mai"):
            return texto.upper()
        if modo.startswith("min"):
            return texto.lower()
        if modo.startswith("tit"):
            return texto.title()
        return "Diga o modo, senhor: maiúsculas, minúsculas ou título."

    def soletrar(self, palavra: str) -> str:
        """Soletra uma palavra letra por letra.

        Args:
            palavra: a palavra para soletrar.
        """
        palavra = str(palavra).strip()
        if not palavra:
            return "Diga a palavra para soletrar, senhor."
        letras = "-".join(c.upper() for c in palavra if not c.isspace())
        return f"{palavra}: {letras}."

    def sortear_cor(self) -> str:
        """Sorteia uma cor, com o código dela para usar em desenhos e sites."""
        nome, codigo = self._rng.choice(_CORES)
        return f"Cor sorteada: {nome} (código {codigo}), senhor!"

    def paleta_cores(self) -> str:
        """Cria uma paleta de 5 cores que combinam, com os codigos."""
        base = self._rng.random()
        codigos = []
        for passo in (0.0, 0.08, 0.16, 0.5, 0.58):
            r, g, b = colorsys.hsv_to_rgb((base + passo) % 1.0, 0.65, 0.9)
            codigos.append(f"#{int(r * 255):02X}{int(g * 255):02X}{int(b * 255):02X}")
        return "Paleta criada, senhor: " + ", ".join(codigos) + "."

    # ---------------------------------------------------------------- datas
    def calcular_idade(self, data_nascimento: str) -> str:
        """Calcula a idade exata a partir da data de nascimento.

        Args:
            data_nascimento: ex.: "14/02/2013" ou "14 de fevereiro de 2013".
        """
        nascimento = _data(data_nascimento)
        if nascimento is None or nascimento > date.today():
            return MSG_DATA
        hoje = date.today()
        anos = (
            hoje.year
            - nascimento.year
            - ((hoje.month, hoje.day) < (nascimento.month, nascimento.day))
        )
        dias = (hoje - nascimento).days
        return (
            f"Quem nasceu em {nascimento.strftime('%d/%m/%Y')} tem {anos} anos "
            f"(são {dias} dias de vida), senhor."
        )

    def dias_ate(self, data_alvo: str) -> str:
        """Conta quantos dias faltam até uma data (aniversário, férias, lançamento).

        Args:
            data_alvo: ex.: "25/12/2026" ou "25 de dezembro de 2026".
        """
        alvo = _data(data_alvo)
        if alvo is None:
            return MSG_DATA
        diferenca = (alvo - date.today()).days
        quando = alvo.strftime("%d/%m/%Y")
        if diferenca == 0:
            return f"E hoje, senhor! {quando} chegou."
        if diferenca > 0:
            return f"Faltam {diferenca} dia(s) até {quando}, senhor."
        return f"{quando} já passou faz {-diferenca} dia(s), senhor."

    def dia_da_semana(self, data_alvo: str) -> str:
        """Diz em que dia da semana cai uma data.

        Args:
            data_alvo: ex.: "25/12/2026" ou "25 de dezembro de 2026".
        """
        alvo = _data(data_alvo)
        if alvo is None:
            return MSG_DATA
        return f"{alvo.strftime('%d/%m/%Y')} cai numa {_DIAS_SEMANA[alvo.weekday()]}, senhor."

    # ---------------------------------------------------------------- contas
    def calcular_imc(self, peso_kg: float, altura_m: float) -> str:
        """Calcula o IMC (índice de massa corporal) a partir do peso e da altura.

        Args:
            peso_kg: peso em quilos, ex.: 45.
            altura_m: altura em metros, ex.: 1.60.
        """
        peso, altura = _numero(peso_kg), _numero(altura_m)
        if not peso or not altura or peso <= 0 or altura <= 0:
            return "Diga o peso em quilos e a altura em metros, senhor. Exemplo: 45 quilos e 1,60."
        if altura > 3:  # provavelmente falou em centímetros
            altura = altura / 100
        imc = peso / (altura * altura)
        if imc < 18.5:
            faixa = "abaixo da faixa de referência dos adultos"
        elif imc < 25:
            faixa = "dentro da faixa de referência dos adultos"
        elif imc < 30:
            faixa = "acima da faixa de referência dos adultos"
        else:
            faixa = "bem acima da faixa de referência dos adultos"
        return (
            f"O IMC é {_fmt(round(imc, 1))}, senhor ({faixa}). "
            "Para crianças e adolescentes a leitura e diferente: vale conversar com um médico."
        )

    def regra_de_tres(self, a: float, b: float, c: float) -> str:
        """Resolve regra de três: se A vale B, quanto vale C?

        Args:
            a: primeiro valor conhecido.
            b: valor que corresponde ao A.
            c: valor novo, que quer descobrir o correspondente.
        """
        va, vb, vc = _numero(a), _numero(b), _numero(c)
        if va is None or vb is None or vc is None or va == 0:
            return MSG_NUMERO
        resultado = vb * vc / va
        return (
            f"Se {_fmt(va)} vale {_fmt(vb)}, então {_fmt(vc)} "
            f"vale {_fmt(round(resultado, 2))}, senhor."
        )

    def porcentagem(self, percentual: float, valor: float) -> str:
        """Calcula quanto e X por cento de um valor.

        Args:
            percentual: a porcentagem, ex.: 15 para 15%.
            valor: o valor total, ex.: 200.
        """
        pct, total = _numero(percentual), _numero(valor)
        if pct is None or total is None:
            return MSG_NUMERO
        resultado = total * pct / 100
        return f"{_fmt(pct)}% de {_fmt(total)} é {_fmt(round(resultado, 2))}, senhor."

    def media_notas(self, notas: str) -> str:
        """Calcula a média de notas separadas por vírgula ou espaço.

        Args:
            notas: as notas, ex.: "8, 7.5, 9" ou "8 7,5 9".
        """
        partes = re.findall(r"\d+(?:[.,]\d+)?", str(notas))
        valores = [_numero(p) for p in partes]
        valores = [v for v in valores if v is not None]
        if not valores:
            return "Diga as notas, senhor. Exemplo: 8, 7 e meio, 9."
        media = sum(valores) / len(valores)
        return f"A média de {len(valores)} nota(s) é {_fmt(round(media, 2))}, senhor."

    def tabuada(self, numero: int) -> str:
        """Fala a tabuada de um número, do 1 ao 10.

        Args:
            número: o número da tabuada, ex.: 7.
        """
        valor = _numero(numero)
        if valor is None:
            return MSG_NUMERO
        linhas = [f"{_fmt(valor)} x {i} = {_fmt(valor * i)}" for i in range(1, 11)]
        return "Tabuada do " + _fmt(valor) + ", senhor: " + "; ".join(linhas) + "."

    # ------------------------------------------------------- estudos e canal
    def palavra_ingles_do_dia(self) -> str:
        """Ensina a palavra em inglês do dia, com tradução e exemplo."""
        índice = date.today().toordinal() % len(_PALAVRAS_INGLES)
        palavra, tradução, exemplo = _PALAVRAS_INGLES[índice]
        return f"Palavra do dia, senhor: {palavra}, que significa {tradução}. Exemplo: {exemplo}"

    def nome_de_canal(self, tema: str = "") -> str:
        """Sugere nomes criativos para um canal ou perfil.

        Args:
            tema: o tema do canal, ex.: "jogos", "tech", "futebol". Pode ficar vazio.
        """
        base = str(tema).strip().title() or "Play"
        modelos = (
            f"{base}verso",
            f"Mundo {base}",
            f"{base} Sem Limites",
            f"Planeta {base}",
            f"{base} na Veia",
            f"Central {base}",
            f"{base} em Chamas",
            f"Turbo {base}",
        )
        escolhidos = self._rng.sample(modelos, 5)
        return "Ideias de nome, senhor: " + ", ".join(escolhidos) + "."

    def desafio_video(self) -> str:
        """Sugere um desafio divertido para gravar um video."""
        return "Desafio de video, senhor: " + self._rng.choice(_DESAFIOS_VIDEO)

    def ideia_e_se(self) -> str:
        """Lanca uma pergunta criativa 'e se...' para imaginar ou virar video."""
        return self._rng.choice(_E_SE)

    # ------------------------------------------------- diversão e utilidades (0.18.0)
    def contar_historia(self) -> str:
        """Conta uma história curta, com começo, meio e fim."""
        return self._rng.choice(_HISTORIAS)

    def gerador_apelido(self, nome: str) -> str:
        """Inventa apelidos divertidos a partir de um nome.

        Args:
            nome: o nome da pessoa, ex.: "Theo".
        """
        base = str(nome).strip().title()
        if not base:
            return "Diga o nome para eu inventar o apelido, senhor."
        modelos = (
            f"{base} Turbo",
            f"Capitão {base}",
            f"{base} das Galáxias",
            f"Mestre {base}",
            f"{base} Relâmpago",
            f"Super {base}",
            f"{base} Lendário",
            f"Doutor {base}",
        )
        escolhidos = ", ".join(self._rng.sample(modelos, 4))
        return f"Apelidos para {base}, senhor: {escolhidos}."

    def sortear_times(self, nomes: str) -> str:
        """Divide uma lista de nomes em dois times sorteados.

        Args:
            nomes: os nomes separados por vírgula, ex.: "Ana, Bruno, Carla, Davi".
        """
        lista = [n.strip() for n in re.split(r"[,;]", str(nomes)) if n.strip()]
        if len(lista) < 2:
            return "Diga pelo menos dois nomes separados por vírgula, senhor."
        embaralhados = lista[:]
        self._rng.shuffle(embaralhados)
        meio = (len(embaralhados) + 1) // 2
        return (
            "Times sorteados, senhor! Time 1: "
            + ", ".join(embaralhados[:meio])
            + ". Time 2: "
            + ", ".join(embaralhados[meio:])
            + ". Bom jogo!"
        )

    def calcular_gorjeta(self, valor_conta: float, percentual: float = 10) -> str:
        """Calcula a gorjeta de uma conta e o total a pagar.

        Args:
            valor_conta: valor da conta, ex.: 80.
            percentual: porcentagem da gorjeta. Padrão 10.
        """
        conta, pct = _numero(valor_conta), _numero(percentual)
        if conta is None or pct is None or conta < 0 or pct < 0:
            return "Diga o valor da conta, senhor. Exemplo: conta de 80 reais."
        gorjeta = conta * pct / 100
        return (
            f"Gorjeta de {_fmt(pct)}% sobre {_fmt(conta)}: {_fmt(round(gorjeta, 2))}. "
            f"Total a pagar: {_fmt(round(conta + gorjeta, 2))}, senhor."
        )

    def numero_por_extenso(self, numero: int) -> str:
        """Escreve um número por extenso, de 0 até 999999.

        Args:
            numero: o número, ex.: 2026.
        """
        valor = _numero(numero)
        if valor is None or valor != int(valor) or not 0 <= valor <= 999999:
            return "Diga um número inteiro de 0 até 999999, senhor."
        inteiro = int(valor)
        if inteiro < 1000:
            texto = _extenso_ate_999(inteiro)
        else:
            milhar, resto = divmod(inteiro, 1000)
            texto = "mil" if milhar == 1 else _extenso_ate_999(milhar) + " mil"
            if resto:
                ligacao = " e " if resto < 100 or resto % 100 == 0 else ", "
                texto += ligacao + _extenso_ate_999(resto)
        return f"{inteiro} por extenso: {texto}, senhor."

    def adivinhar_numero(self, palpite: int = 0) -> str:
        """Jogo de adivinhar o número secreto de 1 a 100, com dicas de maior ou menor.

        Args:
            palpite: o número chutado. Use 0 para começar um jogo novo.
        """
        chute = int(_numero(palpite) or 0)
        if chute == 0 or self._segredo is None:
            self._segredo = self._rng.randint(1, 100)
            self._tentativas = 0
            if chute == 0:
                return "Pensei num número de 1 a 100, senhor. Diga seu primeiro palpite!"
        if not 1 <= chute <= 100:
            return "O número secreto fica entre 1 e 100, senhor. Tente de novo."
        self._tentativas += 1
        if chute == self._segredo:
            tentativas = self._tentativas
            self._segredo = None
            return (
                f"Acertou, senhor! O número era {chute}. Foram {tentativas} tentativa(s). Parabéns!"
            )
        dica = "maior" if chute < self._segredo else "menor"
        return f"Não é {chute}, senhor. O número secreto é {dica} que isso. Tente de novo!"

    def verdade_ou_desafio(self, escolha: str = "") -> str:
        """Verdade ou desafio, versão leve e para toda a família.

        Args:
            escolha: "verdade" ou "desafio". Vazio sorteia um dos dois.
        """
        tipo = _sem_acento(str(escolha).strip().lower())
        if tipo not in ("verdade", "desafio"):
            tipo = self._rng.choice(("verdade", "desafio"))
        if tipo == "verdade":
            return "Verdade, senhor: " + self._rng.choice(_VERDADES)
        return "Desafio, senhor: " + self._rng.choice(_DESAFIOS_LEVES)

    def frase_do_dia(self) -> str:
        """Fala a frase do dia (a mesma o dia inteiro, muda amanhã)."""
        frase = _FRASES_DIA[date.today().toordinal() % len(_FRASES_DIA)]
        return "Frase do dia, senhor: " + frase

    def horoscopo_divertido(self, signo: str) -> str:
        """Horóscopo de brincadeira do dia para um signo (só diversão, sem prever nada).

        Args:
            signo: o signo, ex.: "leão", "aquário", "peixes".
        """
        limpo = _sem_acento(str(signo).strip().lower())
        if limpo not in _SIGNOS:
            return (
                "Diga um signo válido, senhor: áries, touro, gêmeos, câncer, leão, "
                "virgem, libra, escorpião, sagitário, capricórnio, aquário ou peixes."
            )
        indice = (date.today().toordinal() + _SIGNOS.index(limpo)) % len(_HOROSCOPO)
        return (
            f"Horóscopo de brincadeira para {signo.strip().title()}, senhor: "
            + _HOROSCOPO[indice]
            + " (É só diversão, não é previsão de verdade.)"
        )

    def nome_de_pet(self, tipo: str = "") -> str:
        """Sugere nomes fofos para um bichinho de estimação.

        Args:
            tipo: o bicho, ex.: "cachorro", "gato". Pode ficar vazio.
        """
        nomes = ", ".join(self._rng.sample(_PETS, 5))
        bicho = str(tipo).strip().lower()
        alvo = f"para o seu {bicho}" if bicho else "para o bichinho"
        return f"Ideias de nome {alvo}, senhor: {nomes}."

    def rima_com(self, palavra: str) -> str:
        """Sugere palavras que rimam, para poema, música ou rap.

        Args:
            palavra: a palavra que precisa de rima, ex.: "coração".
        """
        limpa = _sem_acento(str(palavra).strip().lower())
        if not limpa:
            return "Diga a palavra para eu achar rimas, senhor."
        for final, rimas in _RIMAS.items():
            if limpa.endswith(final):
                return f"Rimas com {palavra.strip()}, senhor: " + ", ".join(rimas) + "."
        return (
            f"Não achei rima pronta para {palavra.strip()}, senhor. "
            "Tente uma palavra terminada em ão, or, eu, ia, ade, ento, ar ou ez."
        )

    def converter_tempo(self, valor: float, de: str, para: str) -> str:
        """Converte tempo entre segundos, minutos, horas e dias.

        Args:
            valor: a quantidade, ex.: 90.
            de: unidade de origem: "segundos", "minutos", "horas" ou "dias".
            para: unidade de destino, mesmas opções.
        """
        fatores = {"segundo": 1, "minuto": 60, "hora": 3600, "dia": 86400}

        def unidade(texto: str) -> str | None:
            limpo = _sem_acento(str(texto).strip().lower()).rstrip("s")
            return limpo if limpo in fatores else None

        origem, destino = unidade(de), unidade(para)
        quantidade = _numero(valor)
        if origem is None or destino is None or quantidade is None:
            return (
                "Diga assim, senhor: 90 minutos em horas. "
                "Unidades: segundos, minutos, horas e dias."
            )
        resultado = quantidade * fatores[origem] / fatores[destino]
        return (
            f"{_fmt(quantidade)} {origem}(s) são {_fmt(round(resultado, 4))} {destino}(s), senhor."
        )

    def numeros_primos(self, ate: int = 50) -> str:
        """Lista os números primos até um limite (máximo 500).

        Args:
            ate: o limite, ex.: 50. Padrão 50.
        """
        limite = int(_numero(ate) or 0)
        if limite < 2:
            return "Diga um limite de 2 para cima, senhor. Exemplo: primos até 50."
        limite = min(limite, 500)
        primos = [
            n
            for n in range(2, limite + 1)
            if all(n % divisor for divisor in range(2, int(n**0.5) + 1))
        ]
        return (
            f"Números primos até {limite}, senhor ({len(primos)} no total): "
            + ", ".join(str(p) for p in primos)
            + "."
        )

    def emoji_do_dia(self) -> str:
        """Mostra o emoji do dia (o mesmo o dia inteiro, muda amanhã)."""
        emoji = _EMOJIS[date.today().toordinal() % len(_EMOJIS)]
        return f"O emoji do dia é {emoji}, senhor!"

    # ------------------------------------------------------------------- pc
    def bloquear_tela(self) -> str:
        """Bloqueia a tela (Win+L no Windows; loginctl no Linux)."""
        if sys.platform.startswith("linux"):
            from jarvis.os_integration import linux as linux_os

            if linux_os.bloquear_tela():
                return "Tela bloqueada, senhor."
            return "Senhor, não consegui bloquear a tela neste Linux agora."
        if sys.platform != "win32":
            return "Bloquear a tela só funciona no Windows e no Linux, senhor."
        try:
            import ctypes

            ctypes.windll.user32.LockWorkStation()  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001 - nunca derrubar o Jarvis
            logger.warning("não consegui bloquear a tela", exc_info=True)
            return "Senhor, não consegui bloquear a tela agora."
        return "Tela bloqueada, senhor."
