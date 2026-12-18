"""Calendario proprio do Vértice: compromissos locais, sem login e sem internet.

O arquivo fica em ``pasta_usuario()/calendario.json`` (a mesma pasta das
preferencias, da memoria e das financas) e nada sai do computador. Formato:
``{"versao": 1, "eventos": [ {...}, ... ]}``.

Cada evento (serie) e um dicionario com:
- ``id``: codigo curto e unico (ex.: ``"a1b2c3d4"``);
- ``titulo``, ``local``, ``descricao``, ``categoria`` e ``cor``: textos;
- ``inicio`` e ``fim``: datas ISO locais (``"2026-12-20T15:00:00"``). Em evento
  de ``dia_inteiro``, ``inicio`` e a meia-noite do dia e ``fim`` e a meia-noite
  do dia seguinte (fim exclusivo, como no ICS);
- ``dia_inteiro``: bool;
- ``lembrete_minutos_antes``: int (0 a 43200) ou None (sem lembrete);
- ``repeticao``: ``"nenhuma"``, ``"diaria"``, ``"semanal"``, ``"mensal"`` ou
  ``"anual"``; ``repeticao_intervalo``: de quantas em quantas (padrao 1);
- ``repetir_ate``: ultima data da repeticao (ISO, inclusiva) ou None (sem fim);
- ``criado_em`` / ``atualizado_em``: ISO; ``uid_externo``: UID vindo de um ICS
  importado (para nao importar o mesmo evento duas vezes), quando houver.

Regras (mesmo padrao de ``memoria.py``/``dados.py``):
- escrita atomica (temporario na mesma pasta + ``os.replace``);
- arquivo ausente/corrompido/grande demais vale como calendario vazio e nunca
  derruba o Vértice; eventos invalidos dentro do arquivo sao ignorados;
- datas sao locais e sem fuso (``datetime`` com fuso e convertido para a hora
  local); repeticao mensal/anual prende o dia no fim do mes (31/01 mensal vira
  28/02 e volta a 31/03; 29/02 anual vira 28/02 nos anos sem bissexto);
- dado invalido em criar/editar levanta ``ValueError`` com frase simples em
  pt-BR (as ferramentas de voz transformam em frase falavel); falha ao gravar
  levanta ``OSError``. Ler nunca levanta.
"""

from __future__ import annotations

import calendar as _calendar
import json
import logging
import os
import re
import tempfile
import threading
import unicodedata
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from jarvis.armazenamento import pasta_usuario

logger = logging.getLogger(__name__)

ARQUIVO = "calendario.json"
VERSAO = 1
MAX_EVENTOS = 5000
ARQUIVO_MAX_BYTES = 4 * 1024 * 1024
ICS_MAX_CHARS = 2 * 1024 * 1024
TITULO_MAX = 200
LOCAL_MAX = 200
DESCRICAO_MAX = 2000
CATEGORIA_MAX = 60
COR_MAX = 30
LEMBRETE_MAX_MINUTOS = 30 * 24 * 60  # 30 dias
DURACAO_MAX = timedelta(days=366)
OCORRENCIAS_MAX = 20000  # teto de seguranca ao expandir uma serie

REPETICOES = ("nenhuma", "diaria", "semanal", "mensal", "anual")
_ALIASES_REPETICAO = {
    "": "nenhuma",
    "nenhuma": "nenhuma",
    "nenhum": "nenhuma",
    "nao": "nenhuma",
    "unica": "nenhuma",
    "unico": "nenhuma",
    "none": "nenhuma",
    "diaria": "diaria",
    "diario": "diaria",
    "todo dia": "diaria",
    "todos os dias": "diaria",
    "daily": "diaria",
    "semanal": "semanal",
    "toda semana": "semanal",
    "todas as semanas": "semanal",
    "weekly": "semanal",
    "mensal": "mensal",
    "todo mes": "mensal",
    "todos os meses": "mensal",
    "monthly": "mensal",
    "anual": "anual",
    "todo ano": "anual",
    "todos os anos": "anual",
    "yearly": "anual",
}
_FREQ_ICS = {"DAILY": "diaria", "WEEKLY": "semanal", "MONTHLY": "mensal", "YEARLY": "anual"}
_FREQ_ICS_INVERSO = {valor: chave for chave, valor in _FREQ_ICS.items()}
_DIA_ICS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}
_CAMPOS_EDITAVEIS = frozenset(
    {
        "titulo",
        "inicio",
        "fim",
        "dia_inteiro",
        "local",
        "descricao",
        "categoria",
        "cor",
        "lembrete_minutos_antes",
        "repeticao",
        "repeticao_intervalo",
        "repetir_ate",
    }
)
_COR_VALIDA = re.compile(r"^(#[0-9a-fA-F]{3,8}|[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ ]{0,29})$")
_ID_VALIDO = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


# ------------------------------------------------------------------ utilidades


def caminho_calendario(pasta: Path | None = None) -> Path:
    """Caminho do ``calendario.json`` (pasta do usuario, ou ``pasta`` dada)."""
    return (pasta or pasta_usuario()) / ARQUIVO


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def _limpar_texto(valor: object, maximo: int) -> str:
    if not isinstance(valor, str):
        return ""
    texto = " ".join(valor.split())
    texto = "".join(c for c in texto if unicodedata.category(c) not in {"Cc", "Cf", "Cs"})
    return texto.strip()[:maximo]


def _limpar_descricao(valor: object) -> str:
    """Descricao mantem as quebras de linha (o ICS exporta como \\n)."""
    if not isinstance(valor, str):
        return ""
    texto = valor.replace("\r\n", "\n").replace("\r", "\n")
    texto = "".join(
        c for c in texto if c == "\n" or unicodedata.category(c) not in {"Cc", "Cf", "Cs"}
    )
    linhas = [" ".join(linha.split()) for linha in texto.split("\n")]
    return "\n".join(linhas).strip()[:DESCRICAO_MAX]


def _hora(texto: str) -> tuple[int, int] | None:
    """``"15"``, ``"15h"``, ``"15h30"`` ou ``"15:30"`` -> (hora, minuto)."""
    achado = re.fullmatch(r"(\d{1,2})(?:[:h](\d{2})?)?", texto.strip())
    if not achado:
        return None
    hora, minuto = int(achado.group(1)), int(achado.group(2) or 0)
    if hora > 23 or minuto > 59:
        return None
    return hora, minuto


def _analisar_data(valor: object, agora: datetime | None = None) -> tuple[datetime, bool] | None:
    """Data falada/ISO -> (momento local sem fuso, era_so_a_data). None se invalida.

    Aceita ISO (``2026-12-20``, ``2026-12-20T15:00``, com fuso/Z), brasileiro
    (``20/12/2026 15:00``, ``20/12 15h30``, ``20-12-2026``) e ``hoje`` /
    ``amanha`` / ``depois de amanha`` com hora opcional (``amanha as 15h``).
    """
    if isinstance(valor, datetime):
        momento = valor.astimezone().replace(tzinfo=None) if valor.tzinfo else valor
        return momento.replace(microsecond=0), False
    if isinstance(valor, date):
        return datetime.combine(valor, datetime.min.time()), True
    if not isinstance(valor, str) or not valor.strip():
        return None
    texto = " ".join(valor.strip().split())
    referencia = agora or datetime.now()

    # ISO (com ou sem hora/fuso).
    try:
        momento = datetime.fromisoformat(texto.replace("Z", "+00:00").replace("z", "+00:00"))
    except ValueError:
        momento = None
    if momento is not None and re.match(r"\d{4}-\d{2}-\d{2}", texto):
        if momento.tzinfo:
            momento = momento.astimezone().replace(tzinfo=None)
        so_data = "T" not in texto and " " not in texto
        return momento.replace(microsecond=0), so_data

    simples = _sem_acento(texto).lower()
    for palavra, dias in (("depois de amanha", 2), ("amanha", 1), ("hoje", 0)):
        if simples == palavra or simples.startswith(palavra + " "):
            resto = simples[len(palavra) :].strip().removeprefix("as ").strip()
            dia = referencia.date() + timedelta(days=dias)
            if not resto:
                return datetime.combine(dia, datetime.min.time()), True
            hora = _hora(resto)
            if hora is None:
                return None
            return datetime.combine(dia, datetime.min.time()).replace(
                hour=hora[0], minute=hora[1]
            ), False

    achado = re.fullmatch(
        r"(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?(?:\s+(?:as\s+)?(\d{1,2}(?:[:h]\d{0,2})?))?",
        simples,
    )
    if not achado:
        return None
    dia, mes = int(achado.group(1)), int(achado.group(2))
    ano_bruto = achado.group(3)
    ano = int(ano_bruto) if ano_bruto else referencia.year
    if ano < 100:
        ano += 2000
    try:
        base = datetime(ano, mes, dia)
    except ValueError:
        return None
    if not achado.group(4):
        return base, True
    hora = _hora(achado.group(4))
    if hora is None:
        return None
    return base.replace(hour=hora[0], minute=hora[1]), False


def interpretar_data(valor: object, agora: datetime | None = None) -> datetime | None:
    """Interpreta uma data simples (ISO, ``dd/mm/aaaa hh:mm``, ``amanha 15h``).

    Devolve ``datetime`` local sem fuso, ou None se nao der para entender.
    """
    analisada = _analisar_data(valor, agora)
    return analisada[0] if analisada else None


def normalizar_repeticao(valor: object) -> str | None:
    """Repeticao falada/escrita -> nome canonico, ou None se desconhecida."""
    if valor is None:
        return "nenhuma"
    if not isinstance(valor, str):
        return None
    return _ALIASES_REPETICAO.get(_sem_acento(" ".join(valor.split())).lower())


def _iso(momento: datetime) -> str:
    return momento.replace(microsecond=0).isoformat(timespec="seconds")


def _de_iso(texto: object) -> datetime | None:
    analisada = _analisar_data(texto) if isinstance(texto, str) else None
    return analisada[0] if analisada else None


# ------------------------------------------------------------- montar / validar


def _montar_evento(dados: dict[str, Any], base: dict[str, Any] | None = None) -> dict[str, Any]:
    """Evento normalizado a partir de ``dados`` (sobre ``base``, ao editar).

    Levanta ``ValueError`` com frase simples se algo estiver invalido.
    """
    junto: dict[str, Any] = {**(base or {}), **dados}

    titulo = _limpar_texto(junto.get("titulo"), TITULO_MAX)
    if not titulo:
        raise ValueError("O compromisso precisa de um título.")

    inicio_info = _analisar_data(junto.get("inicio"))
    if inicio_info is None:
        raise ValueError("Não entendi a data de início. Use algo como 20/12/2026 15:00.")
    inicio, inicio_so_data = inicio_info

    dia_inteiro_bruto = junto.get("dia_inteiro", False)
    if isinstance(dia_inteiro_bruto, str):
        dia_inteiro = _sem_acento(dia_inteiro_bruto.strip().lower()) in {
            "sim",
            "true",
            "1",
            "dia inteiro",
            "o dia todo",
        }
    else:
        dia_inteiro = bool(dia_inteiro_bruto)

    fim_bruto = junto.get("fim")
    fim_info = _analisar_data(fim_bruto) if fim_bruto not in (None, "") else None
    if fim_bruto not in (None, "") and fim_info is None:
        raise ValueError("Não entendi a data de fim. Use algo como 20/12/2026 16:00.")

    if dia_inteiro:
        inicio = datetime.combine(inicio.date(), datetime.min.time())
        if fim_info is None or fim_info[0].date() <= inicio.date():
            fim = inicio + timedelta(days=1)
        else:
            fim = datetime.combine(fim_info[0].date(), datetime.min.time())
    else:
        fim = fim_info[0] if fim_info else inicio + timedelta(hours=1)
        if fim <= inicio:
            raise ValueError("O fim precisa ser depois do início.")
    if fim - inicio > DURACAO_MAX:
        raise ValueError("O compromisso é longo demais (mais de um ano).")

    lembrete_bruto = junto.get("lembrete_minutos_antes")
    if lembrete_bruto in (None, ""):
        lembrete: int | None = None
    elif isinstance(lembrete_bruto, bool):
        raise ValueError("O lembrete precisa ser um número de minutos.")
    else:
        try:
            numero = float(lembrete_bruto)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            raise ValueError("O lembrete precisa ser um número de minutos.") from None
        if numero != int(numero) or not 0 <= numero <= LEMBRETE_MAX_MINUTOS:
            raise ValueError("O lembrete precisa ficar entre 0 e 43200 minutos (30 dias).")
        lembrete = int(numero)

    repeticao = normalizar_repeticao(junto.get("repeticao", "nenhuma"))
    if repeticao is None:
        raise ValueError("A repetição precisa ser nenhuma, diária, semanal, mensal ou anual.")
    try:
        intervalo = int(junto.get("repeticao_intervalo") or 1)
    except (TypeError, ValueError):
        raise ValueError("O intervalo da repetição precisa ser um número inteiro.") from None
    if not 1 <= intervalo <= 365:
        raise ValueError("O intervalo da repetição precisa ficar entre 1 e 365.")
    if repeticao == "nenhuma":
        intervalo = 1

    repetir_ate: str | None = None
    ate_bruto = junto.get("repetir_ate")
    if repeticao != "nenhuma" and ate_bruto not in (None, ""):
        ate_info = _analisar_data(ate_bruto)
        if ate_info is None:
            raise ValueError("Não entendi até quando repetir. Use algo como 31/12/2026.")
        ate_momento, ate_so_data = ate_info
        if ate_momento.date() < inicio.date():
            raise ValueError("A repetição termina antes de o compromisso começar.")
        repetir_ate = ate_momento.date().isoformat() if ate_so_data else _iso(ate_momento)

    cor = _limpar_texto(junto.get("cor"), COR_MAX)
    if cor and not _COR_VALIDA.match(cor):
        raise ValueError("A cor precisa ser um nome simples ou um código como #2e7d32.")

    evento_id = junto.get("id")
    if not (isinstance(evento_id, str) and _ID_VALIDO.match(evento_id)):
        evento_id = uuid.uuid4().hex[:8]

    agora_iso = _iso(datetime.now())
    criado = junto.get("criado_em")
    evento: dict[str, Any] = {
        "id": evento_id,
        "titulo": titulo,
        "inicio": _iso(inicio),
        "fim": _iso(fim),
        "dia_inteiro": dia_inteiro,
        "local": _limpar_texto(junto.get("local"), LOCAL_MAX),
        "descricao": _limpar_descricao(junto.get("descricao")),
        "categoria": _limpar_texto(junto.get("categoria"), CATEGORIA_MAX),
        "cor": cor,
        "lembrete_minutos_antes": lembrete,
        "repeticao": repeticao,
        "repeticao_intervalo": intervalo,
        "repetir_ate": repetir_ate,
        "criado_em": criado if isinstance(criado, str) and _de_iso(criado) else agora_iso,
        "atualizado_em": agora_iso,
    }
    uid_externo = _limpar_texto(junto.get("uid_externo"), 200)
    if uid_externo:
        evento["uid_externo"] = uid_externo
    return evento


# ----------------------------------------------------------------- repeticoes


def _somar_repeticao(inicio: datetime, repeticao: str, intervalo: int, n: int) -> datetime:
    """Inicio da ocorrencia ``n`` (0 = a primeira), sempre a partir da original."""
    if repeticao == "diaria":
        return inicio + timedelta(days=intervalo * n)
    if repeticao == "semanal":
        return inicio + timedelta(weeks=intervalo * n)
    if repeticao == "mensal":
        total = (inicio.year * 12 + inicio.month - 1) + intervalo * n
        ano, mes = divmod(total, 12)
        mes += 1
        dia = min(inicio.day, _calendar.monthrange(ano, mes)[1])
        return inicio.replace(year=ano, month=mes, day=dia)
    if repeticao == "anual":
        ano = inicio.year + intervalo * n
        dia = min(inicio.day, _calendar.monthrange(ano, inicio.month)[1])
        return inicio.replace(year=ano, day=dia)
    return inicio


def _indice_inicial(evento: dict[str, Any], janela_inicio: datetime) -> int:
    """Primeiro indice a testar para a janela (pula o passado distante)."""
    inicio = _de_iso(evento["inicio"])
    assert inicio is not None  # evento ja normalizado
    if inicio >= janela_inicio or evento["repeticao"] == "nenhuma":
        return 0
    intervalo = int(evento.get("repeticao_intervalo") or 1)
    repeticao = evento["repeticao"]
    if repeticao == "diaria":
        estimado = (janela_inicio - inicio).days // intervalo
    elif repeticao == "semanal":
        estimado = (janela_inicio - inicio).days // (7 * intervalo)
    elif repeticao == "mensal":
        meses = (janela_inicio.year - inicio.year) * 12 + janela_inicio.month - inicio.month
        estimado = meses // intervalo
    else:  # anual
        estimado = (janela_inicio.year - inicio.year) // intervalo
    return max(0, estimado - 2)


def _ocorrencias(
    evento: dict[str, Any],
    janela_inicio: datetime,
    janela_fim: datetime,
    limite: int,
) -> list[dict[str, Any]]:
    """Ocorrencias da serie que cruzam [janela_inicio, janela_fim), em ordem."""
    inicio = _de_iso(evento["inicio"])
    fim = _de_iso(evento["fim"])
    if inicio is None or fim is None or limite <= 0:
        return []
    duracao = fim - inicio
    repeticao = evento["repeticao"]
    intervalo = int(evento.get("repeticao_intervalo") or 1)
    ate = evento.get("repetir_ate")
    ate_data = date.fromisoformat(ate) if isinstance(ate, str) and len(ate) == 10 else None
    ate_momento = _de_iso(ate) if isinstance(ate, str) and len(ate) > 10 else None

    achadas: list[dict[str, Any]] = []
    n = _indice_inicial(evento, janela_inicio - duracao)
    for _ in range(OCORRENCIAS_MAX):
        if repeticao == "nenhuma" and n > 0:
            break
        ocorrencia_inicio = _somar_repeticao(inicio, repeticao, intervalo, n)
        n += 1
        if ate_data is not None and ocorrencia_inicio.date() > ate_data:
            break
        if ate_momento is not None and ocorrencia_inicio > ate_momento:
            break
        if ocorrencia_inicio >= janela_fim:
            break
        ocorrencia_fim = ocorrencia_inicio + duracao
        if ocorrencia_fim <= janela_inicio:
            continue
        copia = dict(evento)
        copia["inicio"] = _iso(ocorrencia_inicio)
        copia["fim"] = _iso(ocorrencia_fim)
        copia["serie_id"] = evento["id"]
        copia["ocorrencia_inicio"] = copia["inicio"]
        achadas.append(copia)
        if len(achadas) >= limite:
            break
    return achadas


# ---------------------------------------------------------------------- classe


class Calendario:
    """Calendario local guardado em um JSON (padrao: pasta do usuario)."""

    def __init__(self, caminho: Path | str | None = None, pasta: Path | None = None) -> None:
        """Cria o calendario.

        Args:
            caminho: arquivo JSON; uma pasta aqui dentro vira ``calendario.json``
                nela. None usa ``pasta_usuario()/calendario.json``.
            pasta: pasta de dados (alternativa a ``caminho``; testes usam
                temporaria).
        """
        if caminho is not None:
            arquivo = Path(caminho)
            self._arquivo = arquivo / ARQUIVO if arquivo.suffix != ".json" else arquivo
        else:
            self._arquivo = caminho_calendario(pasta)
        self._trava = threading.RLock()

    @property
    def caminho(self) -> Path:
        """Arquivo JSON deste calendario."""
        return self._arquivo

    # -- arquivo ---------------------------------------------------------
    def _carregar(self) -> list[dict[str, Any]]:
        """Series guardadas; ausente/corrompido/invalido = lista (quase) vazia."""
        try:
            if not self._arquivo.exists():
                return []
            with self._arquivo.open("rb") as entrada:
                bruto = entrada.read(ARQUIVO_MAX_BYTES + 1)
            if len(bruto) > ARQUIVO_MAX_BYTES:
                logger.warning("calendario grande demais; usando calendario vazio")
                return []
            dados = json.loads(bruto.decode("utf-8-sig"))
        except (OSError, ValueError, RuntimeError):
            logger.warning("nao consegui ler o calendario; usando vazio", exc_info=True)
            return []
        itens = dados.get("eventos") if isinstance(dados, dict) else dados
        if not isinstance(itens, list):
            return []
        eventos: list[dict[str, Any]] = []
        vistos: set[str] = set()
        for item in itens[:MAX_EVENTOS]:
            if not isinstance(item, dict):
                continue
            try:
                evento = _montar_evento(item)
            except ValueError:
                continue
            if evento["id"] in vistos:
                continue
            vistos.add(evento["id"])
            eventos.append(evento)
        return eventos

    def _gravar(self, eventos: list[dict[str, Any]]) -> None:
        """Grava tudo de forma atomica; levanta OSError se o disco falhar."""
        temporario: str | None = None
        try:
            self._arquivo.parent.mkdir(parents=True, exist_ok=True)
            descritor, temporario = tempfile.mkstemp(
                prefix=".calendario-", suffix=".tmp", dir=self._arquivo.parent
            )
            with os.fdopen(descritor, "w", encoding="utf-8") as saida:
                json.dump(
                    {"versao": VERSAO, "eventos": eventos}, saida, ensure_ascii=False, indent=2
                )
                saida.flush()
                os.fsync(saida.fileno())
            os.replace(temporario, self._arquivo)
            temporario = None
        except (OSError, ValueError, TypeError, RuntimeError) as erro:
            logger.warning("nao consegui gravar o calendario", exc_info=True)
            raise OSError("Não consegui salvar o calendário. Tente de novo.") from erro
        finally:
            if temporario is not None:
                try:
                    os.unlink(temporario)
                except OSError:
                    pass

    # -- CRUD ------------------------------------------------------------
    def criar(
        self, titulo: str | dict[str, Any], inicio: Any = None, **campos: Any
    ) -> dict[str, Any]:
        """Cria um compromisso e devolve o evento guardado (com ``id``).

        Aceita ``criar("Dentista", "20/12/2026 15:00", local="Centro",
        lembrete_minutos_antes=30, repeticao="semanal")`` ou um dicionario com
        os campos. Sem ``fim``, dura 1 hora (dia inteiro dura o dia). Levanta
        ``ValueError`` (frase simples) se algo estiver invalido.
        """
        dados = dict(titulo) if isinstance(titulo, dict) else {"titulo": titulo, "inicio": inicio}
        dados.update(campos)
        with self._trava:
            eventos = self._carregar()
            if len(eventos) >= MAX_EVENTOS:
                raise ValueError("O calendário está cheio. Apague compromissos antigos.")
            evento = _montar_evento(dados)
            ids = {item["id"] for item in eventos}
            if "id" in dados and evento["id"] in ids:
                raise ValueError("Já existe um compromisso com esse código.")
            while evento["id"] in ids:  # colisao do codigo curto gerado
                evento["id"] = uuid.uuid4().hex[:8]
            eventos.append(evento)
            self._gravar(eventos)
        logger.info("compromisso criado no calendario: %s", evento["id"])
        return dict(evento)

    def obter(self, evento_id: str) -> dict[str, Any] | None:
        """Serie pelo ``id`` exato, ou None."""
        for evento in self._carregar():
            if evento["id"] == evento_id:
                return dict(evento)
        return None

    def editar(
        self, evento_id: str, alteracoes: dict[str, Any] | None = None, **campos: Any
    ) -> dict[str, Any] | None:
        """Altera campos de uma serie; devolve o evento novo, ou None sem o id.

        So campos de ``_CAMPOS_EDITAVEIS``; valor None/"" limpa os opcionais
        (local, descricao, categoria, cor, lembrete, repetir_ate). Editar uma
        serie repetida muda a serie inteira (nao ha excecao de uma ocorrencia).
        """
        junto = {**(alteracoes or {}), **campos}
        desconhecidos = set(junto) - _CAMPOS_EDITAVEIS
        if desconhecidos:
            raise ValueError(f"Campo desconhecido: {', '.join(sorted(desconhecidos))}.")
        if not junto:
            return self.obter(evento_id)
        with self._trava:
            eventos = self._carregar()
            for indice, evento in enumerate(eventos):
                if evento["id"] == evento_id:
                    if "inicio" in junto and "fim" not in junto:
                        # Mudar so o comeco arrasta o fim junto (mesma duracao),
                        # senao remarcar para depois do fim antigo daria erro.
                        antigo_inicio, antigo_fim = (
                            _de_iso(evento["inicio"]),
                            _de_iso(evento["fim"]),
                        )
                        novo_inicio = _analisar_data(junto["inicio"])
                        if antigo_inicio and antigo_fim and novo_inicio:
                            junto["fim"] = novo_inicio[0] + (antigo_fim - antigo_inicio)
                    novo = _montar_evento(junto, base=evento)
                    novo["id"] = evento["id"]
                    eventos[indice] = novo
                    self._gravar(eventos)
                    return dict(novo)
        return None

    def apagar(self, evento_id: str) -> bool:
        """Apaga a serie pelo ``id``. True se apagou (repetida apaga a serie)."""
        with self._trava:
            eventos = self._carregar()
            restantes = [evento for evento in eventos if evento["id"] != evento_id]
            if len(restantes) == len(eventos):
                return False
            self._gravar(restantes)
        logger.info("compromisso apagado do calendario: %s", evento_id)
        return True

    # -- consultas -------------------------------------------------------
    def listar_todos(self) -> list[dict[str, Any]]:
        """Todas as series (sem expandir repeticoes), por data de inicio."""
        return sorted(self._carregar(), key=lambda e: (e["inicio"], e["titulo"].casefold()))

    def listar_periodo(self, inicio: Any, fim: Any, limite: int = 1000) -> list[dict[str, Any]]:
        """Ocorrencias que cruzam [inicio, fim), expandindo as repeticoes.

        Cada ocorrencia e copia do evento com ``inicio``/``fim`` daquela vez,
        mais ``serie_id`` e ``ocorrencia_inicio``. Ordenado por inicio.
        """
        inicio_info, fim_info = _analisar_data(inicio), _analisar_data(fim)
        if inicio_info is None or fim_info is None:
            raise ValueError("Não entendi o período. Use datas como 20/12/2026.")
        janela_inicio, janela_fim = inicio_info[0], fim_info[0]
        if janela_fim <= janela_inicio:
            raise ValueError("O fim do período precisa ser depois do início.")
        teto = max(1, int(limite))
        achadas: list[dict[str, Any]] = []
        for evento in self._carregar():
            achadas.extend(_ocorrencias(evento, janela_inicio, janela_fim, teto))
        achadas.sort(key=lambda e: (e["inicio"], e["titulo"].casefold()))
        return achadas[:teto]

    def buscar(self, termo: str, limite: int = 50) -> list[dict[str, Any]]:
        """Series cujo titulo/local/descricao/categoria contem o termo.

        Ignora maiusculas e acentos. Nao expande repeticoes (devolve a serie).
        """
        alvo = _sem_acento(" ".join(str(termo or "").split())).lower()
        if not alvo:
            return []
        achados = []
        for evento in self.listar_todos():
            texto = " ".join(
                str(evento.get(campo) or "")
                for campo in ("titulo", "local", "descricao", "categoria")
            )
            if alvo in _sem_acento(texto).lower():
                achados.append(evento)
        return achados[: max(1, int(limite))]

    def proximos(self, quantidade: int = 5, agora: datetime | None = None) -> list[dict[str, Any]]:
        """Proximas ocorrencias (inclui a que esta acontecendo agora), em ordem."""
        referencia = agora or datetime.now()
        total = max(1, int(quantidade))
        achadas: list[dict[str, Any]] = []
        for evento in self._carregar():
            inicio, fim = _de_iso(evento["inicio"]), _de_iso(evento["fim"])
            if inicio is None or fim is None:
                continue
            janela_inicio = referencia - (fim - inicio)
            janela_fim = referencia + timedelta(days=3653)  # ~10 anos
            for ocorrencia in _ocorrencias(evento, janela_inicio, janela_fim, total + 2):
                fim_ocorrencia = _de_iso(ocorrencia["fim"])
                if fim_ocorrencia is not None and fim_ocorrencia > referencia:
                    achadas.append(ocorrencia)
        achadas.sort(key=lambda e: (e["inicio"], e["titulo"].casefold()))
        return achadas[:total]

    def lembretes_vencendo(
        self, agora: datetime | None = None, dentro_de_minutos: int = 0
    ) -> list[dict[str, Any]]:
        """Ocorrencias cujo lembrete ja venceu (e o compromisso nao acabou).

        Com ``dentro_de_minutos`` > 0, inclui tambem lembretes que vencem
        dentro dessa janela. Cada item ganha ``lembrete_em`` (ISO). Quem chama
        em repeticao (ex.: a cada minuto) deve lembrar o que ja avisou, usando
        ``serie_id`` + ``ocorrencia_inicio`` como chave: aqui nada e marcado.
        """
        referencia = agora or datetime.now()
        folga = timedelta(minutes=max(0, int(dentro_de_minutos)))
        achadas: list[dict[str, Any]] = []
        for evento in self._carregar():
            lembrete = evento.get("lembrete_minutos_antes")
            inicio, fim = _de_iso(evento["inicio"]), _de_iso(evento["fim"])
            if lembrete is None or inicio is None or fim is None:
                continue
            janela_inicio = referencia - (fim - inicio)
            janela_fim = referencia + folga + timedelta(minutes=int(lembrete) + 1)
            for ocorrencia in _ocorrencias(evento, janela_inicio, janela_fim, 10):
                inicio_ocorrencia = _de_iso(ocorrencia["inicio"])
                fim_ocorrencia = _de_iso(ocorrencia["fim"])
                if inicio_ocorrencia is None or fim_ocorrencia is None:
                    continue
                lembrete_em = inicio_ocorrencia - timedelta(minutes=int(lembrete))
                if lembrete_em <= referencia + folga and fim_ocorrencia > referencia:
                    ocorrencia["lembrete_em"] = _iso(lembrete_em)
                    achadas.append(ocorrencia)
        achadas.sort(key=lambda e: (e["lembrete_em"], e["titulo"].casefold()))
        return achadas

    # -- ICS -------------------------------------------------------------
    def exportar_ics(self, inicio: Any = None, fim: Any = None) -> str:
        """Calendario inteiro (ou so series com ocorrencia no periodo) em ICS.

        Serie repetida sai uma vez so, com RRULE. Texto com CRLF, pronto para
        salvar como ``.ics`` e abrir no Google Calendar/Outlook/Apple.
        """
        eventos = self.listar_todos()
        if inicio is not None and fim is not None:
            ids = {item["serie_id"] for item in self.listar_periodo(inicio, fim, limite=5000)}
            eventos = [evento for evento in eventos if evento["id"] in ids]
        return _exportar_ics(eventos)

    def importar_ics(self, texto: str) -> dict[str, Any]:
        """Importa eventos de um texto ICS; devolve contadores e os criados.

        ``{"importados", "ignorados", "duplicados", "avisos", "eventos"}``.
        Duplicado = mesmo UID (ou mesmo titulo+inicio) ja no calendario, entao
        importar o mesmo arquivo duas vezes nao duplica. RRULE diaria/semanal/
        mensal/anual com INTERVAL/UNTIL/COUNT vira repeticao daqui; BYDAY com
        varios dias e EXDATE nao sao reproduzidos (contam como ``avisos`` e a
        serie entra pelo dia do DTSTART).
        """
        if not isinstance(texto, str) or not texto.strip():
            raise ValueError("Não recebi o conteúdo do arquivo ICS.")
        if len(texto) > ICS_MAX_CHARS:
            raise ValueError("O arquivo ICS é grande demais.")
        candidatos, ignorados, avisos = _analisar_ics(texto)
        with self._trava:
            eventos = self._carregar()
            uids = {str(e.get("uid_externo")) for e in eventos if e.get("uid_externo")}
            ids = {e["id"] for e in eventos}
            chaves = {(e["titulo"].casefold(), e["inicio"]) for e in eventos}
            criados: list[dict[str, Any]] = []
            duplicados = 0
            for candidato in candidatos:
                uid = str(candidato.get("uid_externo") or "")
                chave = (str(candidato["titulo"]).casefold(), str(candidato["inicio"]))
                if (uid and uid in uids) or candidato["id"] in ids or chave in chaves:
                    duplicados += 1
                    continue
                if len(eventos) >= MAX_EVENTOS:
                    ignorados += 1
                    continue
                eventos.append(candidato)
                criados.append(dict(candidato))
                ids.add(candidato["id"])
                chaves.add(chave)
                if uid:
                    uids.add(uid)
            if criados:
                self._gravar(eventos)
        logger.info("ICS importado: %d novos, %d duplicados", len(criados), duplicados)
        return {
            "importados": len(criados),
            "ignorados": ignorados,
            "duplicados": duplicados,
            "avisos": avisos,
            "eventos": criados,
        }


# ------------------------------------------------------------------------- ICS


def _escapar_ics(texto: str) -> str:
    return (
        texto.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def _desescapar_ics(texto: str) -> str:
    texto = texto.replace("\\n", "\n").replace("\\N", "\n")
    return texto.replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")


def _dobrar_linha(linha: str) -> list[str]:
    """Dobra em ate 75 octetos por linha (continuacao comeca com espaco)."""
    partes: list[str] = []
    atual, tamanho = "", 0
    for caractere in linha:
        peso = len(caractere.encode("utf-8"))
        if tamanho + peso > 73 and atual:
            partes.append(atual)
            atual, tamanho = " " + caractere, 1 + peso
        else:
            atual, tamanho = atual + caractere, tamanho + peso
    partes.append(atual)
    return partes


def _data_ics(momento: datetime, dia_inteiro: bool) -> str:
    return momento.strftime("%Y%m%d") if dia_inteiro else momento.strftime("%Y%m%dT%H%M%S")


def _exportar_ics(eventos: list[dict[str, Any]]) -> str:
    linhas = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Vertice//Calendario//PT-BR",
        "CALSCALE:GREGORIAN",
    ]
    carimbo = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    for evento in eventos:
        inicio, fim = _de_iso(evento["inicio"]), _de_iso(evento["fim"])
        if inicio is None or fim is None:
            continue
        dia_inteiro = bool(evento["dia_inteiro"])
        linhas.append("BEGIN:VEVENT")
        linhas.append(f"UID:{evento.get('uid_externo') or evento['id'] + '@jarvis.local'}")
        linhas.append(f"DTSTAMP:{carimbo}")
        if dia_inteiro:
            linhas.append(f"DTSTART;VALUE=DATE:{_data_ics(inicio, True)}")
            linhas.append(f"DTEND;VALUE=DATE:{_data_ics(fim, True)}")
        else:
            linhas.append(f"DTSTART:{_data_ics(inicio, False)}")
            linhas.append(f"DTEND:{_data_ics(fim, False)}")
        linhas.append(f"SUMMARY:{_escapar_ics(evento['titulo'])}")
        if evento.get("descricao"):
            linhas.append(f"DESCRIPTION:{_escapar_ics(evento['descricao'])}")
        if evento.get("local"):
            linhas.append(f"LOCATION:{_escapar_ics(evento['local'])}")
        if evento.get("categoria"):
            linhas.append(f"CATEGORIES:{_escapar_ics(evento['categoria'])}")
        if evento.get("cor"):
            if str(evento["cor"]).startswith("#"):
                linhas.append(f"COLOR:{evento['cor']}")
            linhas.append(f"X-JARVIS-COR:{_escapar_ics(evento['cor'])}")
        if evento["repeticao"] != "nenhuma":
            regra = f"RRULE:FREQ={_FREQ_ICS_INVERSO[evento['repeticao']]}"
            intervalo = int(evento.get("repeticao_intervalo") or 1)
            if intervalo > 1:
                regra += f";INTERVAL={intervalo}"
            ate = evento.get("repetir_ate")
            if isinstance(ate, str) and len(ate) == 10:
                regra += f";UNTIL={ate.replace('-', '')}"
            elif isinstance(ate, str) and _de_iso(ate) is not None:
                regra += f";UNTIL={_data_ics(_de_iso(ate), False)}"  # type: ignore[arg-type]
            linhas.append(regra)
        lembrete = evento.get("lembrete_minutos_antes")
        if lembrete is not None:
            linhas.extend(
                [
                    "BEGIN:VALARM",
                    "ACTION:DISPLAY",
                    f"DESCRIPTION:{_escapar_ics(evento['titulo'])}",
                    f"TRIGGER:-PT{int(lembrete)}M",
                    "END:VALARM",
                ]
            )
        linhas.append("END:VEVENT")
    linhas.append("END:VCALENDAR")
    dobradas: list[str] = []
    for linha in linhas:
        dobradas.extend(_dobrar_linha(linha))
    return "\r\n".join(dobradas) + "\r\n"


def _desdobrar_ics(texto: str) -> list[str]:
    """Junta linhas continuadas do ICS (comecam com espaco ou tabulacao)."""
    linhas: list[str] = []
    for linha in texto.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if linha[:1] in (" ", "\t") and linhas:
            linhas[-1] += linha[1:]
        elif linha.strip():
            linhas.append(linha.strip())
    return linhas


def _propriedade_ics(linha: str) -> tuple[str, dict[str, str], str]:
    cabeca, _, valor = linha.partition(":")
    partes = cabeca.split(";")
    parametros = {}
    for parte in partes[1:]:
        chave, _, dado = parte.partition("=")
        parametros[chave.upper()] = dado.strip('"')
    return partes[0].upper(), parametros, valor.strip()


def _momento_ics(valor: str, parametros: dict[str, str]) -> tuple[datetime, bool] | None:
    """DTSTART/DTEND do ICS: (momento local, dia_inteiro). Ideia de agenda_tools."""
    valor = valor.strip()
    try:
        if re.fullmatch(r"\d{8}", valor):
            return datetime.strptime(valor, "%Y%m%d"), True
        if re.fullmatch(r"\d{8}T\d{6}Z", valor):
            utc = datetime.strptime(valor, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
            return utc.astimezone().replace(tzinfo=None), False
        momento = datetime.strptime(valor, "%Y%m%dT%H%M%S")
    except ValueError:
        return None
    tzid = parametros.get("TZID")
    if tzid:
        try:
            from zoneinfo import ZoneInfo

            return momento.replace(tzinfo=ZoneInfo(tzid)).astimezone().replace(tzinfo=None), False
        except Exception:  # noqa: BLE001 - fuso desconhecido: trata como hora local
            return momento, False
    return momento, False


def _duracao_ics(valor: str) -> timedelta | None:
    achado = re.fullmatch(
        r"([+-])?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?",
        valor.strip().upper(),
    )
    if not achado or not any(achado.groups()[1:]):
        return None
    semanas, dias, horas, minutos, segundos = (int(g or 0) for g in achado.groups()[1:])
    duracao = timedelta(weeks=semanas, days=dias, hours=horas, minutes=minutos, seconds=segundos)
    return -duracao if achado.group(1) == "-" else duracao


def _lembrete_ics(valor: str) -> int | None:
    """TRIGGER do VALARM (ex.: -PT15M, -PT1H30M, -P1D) -> minutos antes."""
    duracao = _duracao_ics(valor)
    if duracao is None:
        return None
    minutos = int(-duracao.total_seconds() // 60)
    return minutos if 0 <= minutos <= LEMBRETE_MAX_MINUTOS else None


def _analisar_ics(texto: str) -> tuple[list[dict[str, Any]], int, int]:
    """Eventos candidatos do ICS: (eventos, ignorados, avisos)."""
    eventos: list[dict[str, Any]] = []
    ignorados = avisos = 0
    atual: dict[str, Any] | None = None
    dentro_alarme = False
    for linha in _desdobrar_ics(texto):
        nome, parametros, valor = _propriedade_ics(linha)
        if nome == "BEGIN" and valor.upper() == "VEVENT":
            atual = {}
            dentro_alarme = False
        elif nome == "BEGIN" and valor.upper() == "VALARM":
            dentro_alarme = True
        elif nome == "END" and valor.upper() == "VALARM":
            dentro_alarme = False
        elif nome == "END" and valor.upper() == "VEVENT" and atual is not None:
            evento, aviso = _evento_do_ics(atual)
            avisos += aviso
            if evento is None:
                ignorados += 1
            else:
                eventos.append(evento)
            atual = None
        elif atual is not None:
            if dentro_alarme:
                if nome == "TRIGGER" and "lembrete_minutos_antes" not in atual:
                    minutos = _lembrete_ics(valor)
                    if minutos is not None:
                        atual["lembrete_minutos_antes"] = minutos
                continue
            if nome == "UID":
                atual["uid_externo"] = valor[:200]
            elif nome == "SUMMARY":
                atual["titulo"] = _desescapar_ics(valor)
            elif nome == "DESCRIPTION":
                atual["descricao"] = _desescapar_ics(valor)
            elif nome == "LOCATION":
                atual["local"] = _desescapar_ics(valor)
            elif nome == "CATEGORIES":
                atual["categoria"] = _desescapar_ics(valor.split(",")[0])
            elif nome in ("COLOR", "X-JARVIS-COR"):
                atual.setdefault("cor", _desescapar_ics(valor))
                if nome == "X-JARVIS-COR":
                    atual["cor"] = _desescapar_ics(valor)
            elif nome == "DTSTART":
                momento = _momento_ics(valor, parametros)
                if momento:
                    atual["inicio"], atual["dia_inteiro"] = momento
            elif nome == "DTEND":
                momento = _momento_ics(valor, parametros)
                if momento:
                    atual["fim"] = momento[0]
            elif nome == "DURATION":
                duracao = _duracao_ics(valor)
                if duracao is not None:
                    atual["duracao"] = duracao
            elif nome == "RRULE":
                atual["rrule"] = valor
            elif nome == "EXDATE":
                atual["exdate"] = True
    return eventos, ignorados, avisos


def _evento_do_ics(bruto: dict[str, Any]) -> tuple[dict[str, Any] | None, int]:
    """Um VEVENT cru -> evento normalizado (ou None) e quantos avisos deu."""
    avisos = 1 if bruto.pop("exdate", None) else 0
    inicio = bruto.get("inicio")
    if not isinstance(inicio, datetime) or not str(bruto.get("titulo") or "").strip():
        return None, avisos
    if "fim" not in bruto:
        duracao = bruto.get("duracao")
        if isinstance(duracao, timedelta) and duracao > timedelta(0):
            bruto["fim"] = inicio + duracao
        elif bruto.get("dia_inteiro"):
            bruto["fim"] = inicio + timedelta(days=1)
    bruto.pop("duracao", None)

    regra_bruta = str(bruto.pop("rrule", "") or "")
    if regra_bruta:
        regra: dict[str, str] = {}
        for parte in regra_bruta.split(";"):
            chave, _, dado = parte.partition("=")
            if chave.strip():
                regra[chave.strip().upper()] = dado.strip().upper()
        repeticao = _FREQ_ICS.get(regra.get("FREQ", ""))
        if repeticao is None:
            avisos += 1  # FREQ fora do suporte: entra como evento unico
        else:
            bruto["repeticao"] = repeticao
            try:
                bruto["repeticao_intervalo"] = max(1, int(regra.get("INTERVAL", "1")))
            except ValueError:
                bruto["repeticao_intervalo"] = 1
            dias = {d[-2:] for d in regra.get("BYDAY", "").split(",") if d[-2:] in _DIA_ICS}
            if repeticao == "semanal" and dias and dias != {list(_DIA_ICS)[inicio.weekday()]}:
                avisos += 1  # varios dias na semana: fica so o dia do DTSTART
            if regra.get("UNTIL"):
                ate = _momento_ics(regra["UNTIL"], {})
                if ate is not None:
                    bruto["repetir_ate"] = ate[0].date() if ate[1] else ate[0]
            elif regra.get("COUNT", "").isdigit():
                total = int(regra["COUNT"])
                if total >= 1:
                    ultimo = _somar_repeticao(
                        inicio, repeticao, bruto["repeticao_intervalo"], total - 1
                    )
                    bruto["repetir_ate"] = ultimo.date() if bruto.get("dia_inteiro") else ultimo

    uid = str(bruto.get("uid_externo") or "")
    if uid.endswith("@jarvis.local") and _ID_VALIDO.match(uid[: -len("@jarvis.local")]):
        bruto["id"] = uid[: -len("@jarvis.local")]
    try:
        return _montar_evento(bruto), avisos
    except ValueError:
        return None, avisos


# ------------------------------------------------------- funcoes de modulo
# Atalhos para quem nao quer guardar a instancia (caminho=None = pasta do usuario).


def criar(
    titulo: str | dict[str, Any], inicio: Any = None, caminho: Path | None = None, **campos: Any
) -> dict[str, Any]:
    """Cria um compromisso no calendario padrao (ver ``Calendario.criar``)."""
    return Calendario(caminho).criar(titulo, inicio, **campos)


def editar(evento_id: str, caminho: Path | None = None, **campos: Any) -> dict[str, Any] | None:
    """Edita uma serie do calendario padrao (ver ``Calendario.editar``)."""
    return Calendario(caminho).editar(evento_id, **campos)


def apagar(evento_id: str, caminho: Path | None = None) -> bool:
    """Apaga uma serie do calendario padrao (ver ``Calendario.apagar``)."""
    return Calendario(caminho).apagar(evento_id)


def listar_periodo(
    inicio: Any, fim: Any, caminho: Path | None = None, limite: int = 1000
) -> list[dict[str, Any]]:
    """Ocorrencias no periodo, expandindo repeticoes (ver ``Calendario``)."""
    return Calendario(caminho).listar_periodo(inicio, fim, limite=limite)


def buscar(termo: str, caminho: Path | None = None, limite: int = 50) -> list[dict[str, Any]]:
    """Series que contem o termo (ver ``Calendario.buscar``)."""
    return Calendario(caminho).buscar(termo, limite=limite)


def proximos(
    quantidade: int = 5, caminho: Path | None = None, agora: datetime | None = None
) -> list[dict[str, Any]]:
    """Proximas ocorrencias (ver ``Calendario.proximos``)."""
    return Calendario(caminho).proximos(quantidade, agora=agora)


def lembretes_vencendo(
    caminho: Path | None = None, agora: datetime | None = None, dentro_de_minutos: int = 0
) -> list[dict[str, Any]]:
    """Lembretes vencidos/vencendo (ver ``Calendario.lembretes_vencendo``)."""
    return Calendario(caminho).lembretes_vencendo(agora=agora, dentro_de_minutos=dentro_de_minutos)


def exportar_ics(caminho: Path | None = None) -> str:
    """Calendario padrao inteiro em texto ICS."""
    return Calendario(caminho).exportar_ics()


def importar_ics(texto: str, caminho: Path | None = None) -> dict[str, Any]:
    """Importa texto ICS para o calendario padrao (ver ``Calendario``)."""
    return Calendario(caminho).importar_ics(texto)
