"""Ferramentas do calendario proprio do Vértice (local, sem login).

Tudo fica no ``calendario.json`` da pasta de dados do proprio app (nada sai do
computador, nenhuma conta e necessaria). E diferente da agenda de
``agenda_tools`` (que so LE o link secreto iCal do Google): aqui o Vértice cria,
edita e apaga os compromissos dele. As respostas sao frases curtas em pt-BR,
prontas para falar; erro vira frase simples, nunca excecao.

Datas aceitas nas ferramentas: ISO (``2026-12-20T15:00``), brasileiro
(``20/12/2026 15:00``, ``20/12 15h30``) e ``hoje``/``amanha`` com hora
(``amanha as 15h``). Data sem hora cria compromisso de dia inteiro.
"""

from __future__ import annotations

import logging
import unicodedata
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

from jarvis import calendario as calendario_mod
from jarvis.calendario import Calendario

if TYPE_CHECKING:
    from jarvis.config import Settings

logger = logging.getLogger(__name__)

LISTA_MAX = 20
MSG_NAO_ACHEI = "Não achei esse compromisso no calendário, senhor."
MSG_DATA_INVALIDA = (
    "Não entendi a data, senhor. Diga algo como 20/12/2026 às 15:00, ou amanhã às 15h."
)
_DIAS_SEMANA = (
    "segunda-feira",
    "terça-feira",
    "quarta-feira",
    "quinta-feira",
    "sexta-feira",
    "sábado",
    "domingo",
)
_MESES = (
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def _tem_hora(texto: str) -> bool:
    """A data dita traz hora? (``20/12`` nao; ``20/12 15h`` e ISO com T sim.)"""
    simples = _sem_acento(str(texto or "")).lower()
    if "t" in simples.split(" ")[0] and ":" in simples:
        return True
    partes = simples.replace(" as ", " ").split()
    return len(partes) > 1 and any(c.isdigit() for c in partes[-1])


class CalendarioTools:
    """Calendario proprio: criar, listar, editar, apagar, buscar e ICS."""

    TOOL_NAMES: tuple[str, ...] = (
        "criar_compromisso",
        "listar_compromissos_calendario",
        "editar_compromisso",
        "apagar_compromisso",
        "buscar_compromisso",
        "proximo_compromisso",
        "exportar_calendario_ics",
        "importar_calendario_ics",
    )

    def __init__(
        self,
        settings: Settings | Path | str | None = None,
        caminho: Path | None = None,
        pasta: Path | None = None,
        agora: Callable[[], datetime] | None = None,
        calendario: Calendario | None = None,
    ) -> None:
        """Cria as ferramentas do calendario.

        Args:
            settings: configuracoes do Vértice (aceitas por padrao das outras
                ferramentas; o calendario local nao precisa delas). Um caminho
                aqui tambem vale como arquivo do calendario.
            caminho: arquivo ``calendario.json``; None usa a pasta do usuario
                (os testes apontam para uma pasta temporaria).
            pasta: pasta de dados (alternativa a ``caminho``).
            agora: relogio injetavel em testes; None usa a hora real.
            calendario: instancia pronta de ``Calendario`` (injetavel).
        """
        if isinstance(settings, (Path, str)) and caminho is None:
            caminho = Path(settings)
        self._calendario = calendario or Calendario(caminho, pasta=pasta)
        self._agora = agora or datetime.now

    # -- frases ----------------------------------------------------------
    def _quando(self, evento: dict[str, Any]) -> str:
        inicio = calendario_mod.interpretar_data(evento.get("inicio"))
        if inicio is None:
            return "em data desconhecida"
        hoje = self._agora().date()
        dia = inicio.date()
        if dia == hoje:
            rotulo = "hoje"
        elif dia == hoje + timedelta(days=1):
            rotulo = "amanhã"
        elif dia == hoje - timedelta(days=1):
            rotulo = "ontem"
        else:
            rotulo = f"{_DIAS_SEMANA[dia.weekday()]}, dia {dia.day} de {_MESES[dia.month - 1]}"
            if dia.year != hoje.year:
                rotulo += f" de {dia.year}"
        if evento.get("dia_inteiro"):
            return f"{rotulo} (o dia todo)"
        return f"{rotulo} às {inicio:%H:%M}"

    def _frase_evento(self, evento: dict[str, Any], com_codigo: bool = False) -> str:
        frase = f"{self._quando(evento)}: {evento['titulo']}"
        if evento.get("local"):
            frase += f", em {evento['local']}"
        if evento.get("repeticao") not in (None, "nenhuma"):
            frase += f" (repete: {evento['repeticao']})"
        if com_codigo:
            frase += f" [código {evento['id']}]"
        return frase

    def _lista(self, eventos: list[dict[str, Any]], vazio: str, abertura: str) -> str:
        if not eventos:
            return vazio
        mostrados = eventos[:LISTA_MAX]
        linhas = "; ".join(self._frase_evento(evento, com_codigo=True) for evento in mostrados)
        resto = len(eventos) - len(mostrados)
        fim = f" E mais {resto}." if resto > 0 else "."
        return f"{abertura}: {linhas}{fim}"

    def _resolver(self, codigo_ou_titulo: str) -> tuple[dict[str, Any] | None, str]:
        """Acha a serie pelo codigo exato ou por um trecho unico do titulo."""
        alvo = " ".join(str(codigo_ou_titulo or "").split())
        if not alvo:
            return None, "Diga o código ou o nome do compromisso, senhor."
        evento = self._calendario.obter(alvo)
        if evento is not None:
            return evento, ""
        achados = self._calendario.buscar(alvo)
        if not achados:
            return None, MSG_NAO_ACHEI
        if len(achados) > 1:
            linhas = "; ".join(self._frase_evento(item, com_codigo=True) for item in achados[:5])
            return None, f"Achei mais de um, senhor: {linhas}. Diga o código do certo."
        return achados[0], ""

    def _data_para_core(self, texto: str) -> Any:
        """Data dita -> valor para o nucleo (sem hora continua so a data).

        Assim "31/12/2026" como repetir_ate inclui o dia 31 inteiro, em vez
        de virar meia-noite do dia 31 e cortar a ocorrencia da tarde.
        """
        momento = calendario_mod.interpretar_data(texto, agora=self._agora())
        if momento is None:
            return None
        return momento if _tem_hora(texto) else momento.date()

    # -- ferramentas -----------------------------------------------------
    def criar_compromisso(
        self,
        titulo: str,
        inicio: str,
        fim: str = "",
        local: str = "",
        descricao: str = "",
        categoria: str = "",
        cor: str = "",
        lembrete_minutos_antes: int = -1,
        repeticao: str = "nenhuma",
        repetir_ate: str = "",
        dia_inteiro: bool = False,
    ) -> str:
        """Cria um compromisso no calendário próprio do Vértice (fica neste computador).

        Args:
            titulo: nome do compromisso, ex.: "Dentista".
            inicio: quando começa, ex.: "20/12/2026 15:00", "2026-12-20T15:00"
                ou "amanhã às 15h". Sem hora, vira compromisso de dia inteiro.
            fim: quando termina, no mesmo formato; vazio = 1 hora depois
                (ou o dia todo, se for dia inteiro).
            local: onde é, ex.: "Centro". Vazio se não souber.
            descricao: detalhes extras. Vazio se não houver.
            categoria: grupo do compromisso, ex.: "saúde" ou "escola".
            cor: cor do compromisso, ex.: "verde" ou "#2e7d32".
            lembrete_minutos_antes: minutos antes para lembrar, ex.: 30.
                -1 = sem lembrete; 0 = na hora.
            repeticao: "nenhuma", "diária", "semanal", "mensal" ou "anual".
            repetir_ate: última data da repetição, ex.: "31/12/2026".
                Vazio = repete sem data para acabar.
            dia_inteiro: True para compromisso do dia todo, sem hora.
        """
        try:
            momento = calendario_mod.interpretar_data(inicio, agora=self._agora())
            if momento is None:
                return MSG_DATA_INVALIDA
            fim_valor = self._data_para_core(fim) if fim else None
            if fim and fim_valor is None:
                return MSG_DATA_INVALIDA
            repetir_valor = self._data_para_core(repetir_ate) if repetir_ate else None
            if repetir_ate and repetir_valor is None:
                return MSG_DATA_INVALIDA
            evento = self._calendario.criar(
                titulo,
                momento,
                fim=fim_valor,
                local=local,
                descricao=descricao,
                categoria=categoria,
                cor=cor,
                lembrete_minutos_antes=(
                    None
                    if lembrete_minutos_antes is None or lembrete_minutos_antes < 0
                    else lembrete_minutos_antes
                ),
                repeticao=repeticao or "nenhuma",
                repetir_ate=repetir_valor,
                dia_inteiro=bool(dia_inteiro) or not _tem_hora(inicio),
            )
        except ValueError as erro:
            return f"Senhor, não criei: {erro}"
        except Exception:  # noqa: BLE001 - erro vira frase simples
            logger.warning("falha ao criar compromisso", exc_info=True)
            return "Senhor, não consegui salvar o compromisso. Tente de novo."
        return f"Compromisso criado, senhor: {self._frase_evento(evento)}. Código {evento['id']}."

    def listar_compromissos_calendario(self, periodo: str = "hoje", dias: int = 0) -> str:
        """Lista os compromissos do calendário próprio em um período.

        Args:
            periodo: "hoje", "amanhã", "semana" (próximos 7 dias) ou "mês"
                (próximos 30 dias).
            dias: se maior que zero, lista os próximos tantos dias a partir
                de hoje (ignora o período), ex.: 3.
        """
        try:
            agora = self._agora()
            comeco = datetime.combine(agora.date(), datetime.min.time())
            nome = _sem_acento(str(periodo or "hoje").strip().lower())
            if dias and int(dias) > 0:
                total = min(int(dias), 366)
                rotulo = f"nos próximos {total} dias"
            elif nome in ("amanha",):
                comeco += timedelta(days=1)
                total, rotulo = 1, "amanhã"
            elif nome in ("semana", "essa semana", "esta semana"):
                total, rotulo = 7, "nos próximos 7 dias"
            elif nome in ("mes", "esse mes", "este mes"):
                total, rotulo = 30, "nos próximos 30 dias"
            else:
                total, rotulo = 1, "hoje"
            eventos = self._calendario.listar_periodo(comeco, comeco + timedelta(days=total))
        except Exception:  # noqa: BLE001 - erro vira frase simples
            logger.warning("falha ao listar compromissos", exc_info=True)
            return "Senhor, não consegui ler o calendário agora. Tente de novo."
        return self._lista(
            eventos,
            f"Nenhum compromisso {rotulo}, senhor. Agenda livre!",
            f"Compromissos {rotulo}, senhor",
        )

    def editar_compromisso(
        self,
        codigo_ou_titulo: str,
        titulo: str = "",
        inicio: str = "",
        fim: str = "",
        local: str = "",
        descricao: str = "",
        categoria: str = "",
        cor: str = "",
        lembrete_minutos_antes: int = -1,
        repeticao: str = "",
        repetir_ate: str = "",
    ) -> str:
        """Muda um compromisso do calendário próprio (só o que for informado).

        Args:
            codigo_ou_titulo: código do compromisso (ex.: "a1b2c3d4") ou um
                trecho do nome, se for único, ex.: "dentista".
            titulo: nome novo; vazio mantém o atual.
            inicio: começo novo, ex.: "21/12/2026 16:00"; vazio mantém.
            fim: término novo; vazio mantém.
            local: local novo; vazio mantém o atual.
            descricao: descrição nova; vazio mantém a atual.
            categoria: categoria nova; vazio mantém a atual.
            cor: cor nova; vazio mantém a atual.
            lembrete_minutos_antes: lembrete novo em minutos; -1 mantém o
                atual, 0 lembra na hora.
            repeticao: "nenhuma", "diária", "semanal", "mensal" ou "anual";
                vazio mantém a atual.
            repetir_ate: última data da repetição; vazio mantém a atual.
        """
        try:
            evento, problema = self._resolver(codigo_ou_titulo)
            if evento is None:
                return problema
            alteracoes: dict[str, Any] = {}
            for campo, valor in (
                ("titulo", titulo),
                ("local", local),
                ("descricao", descricao),
                ("categoria", categoria),
                ("cor", cor),
                ("repeticao", repeticao),
            ):
                if str(valor or "").strip():
                    alteracoes[campo] = valor
            for campo, valor in (("inicio", inicio), ("fim", fim), ("repetir_ate", repetir_ate)):
                if str(valor or "").strip():
                    momento = self._data_para_core(valor)
                    if momento is None:
                        return MSG_DATA_INVALIDA
                    if (
                        campo in ("inicio", "fim")
                        and isinstance(momento, date)
                        and not isinstance(momento, datetime)
                        and not evento.get("dia_inteiro")
                    ):
                        # So a data nova: mantem a hora que ja estava.
                        antigo = calendario_mod.interpretar_data(evento[campo])
                        if antigo is not None:
                            momento = datetime.combine(momento, antigo.time())
                    alteracoes[campo] = momento
            if lembrete_minutos_antes is not None and lembrete_minutos_antes >= 0:
                alteracoes["lembrete_minutos_antes"] = lembrete_minutos_antes
            if not alteracoes:
                return "O que devo mudar nesse compromisso, senhor?"
            novo = self._calendario.editar(evento["id"], alteracoes)
            if novo is None:
                return MSG_NAO_ACHEI
        except ValueError as erro:
            return f"Senhor, não mudei: {erro}"
        except Exception:  # noqa: BLE001 - erro vira frase simples
            logger.warning("falha ao editar compromisso", exc_info=True)
            return "Senhor, não consegui mudar o compromisso. Tente de novo."
        return f"Pronto, senhor: {self._frase_evento(novo, com_codigo=True)}."

    def apagar_compromisso(self, codigo_ou_titulo: str) -> str:
        """Apaga um compromisso do calendário próprio (série repetida apaga toda).

        Args:
            codigo_ou_titulo: código do compromisso (ex.: "a1b2c3d4") ou um
                trecho do nome, se for único, ex.: "dentista".
        """
        try:
            evento, problema = self._resolver(codigo_ou_titulo)
            if evento is None:
                return problema
            if not self._calendario.apagar(evento["id"]):
                return MSG_NAO_ACHEI
        except Exception:  # noqa: BLE001 - erro vira frase simples
            logger.warning("falha ao apagar compromisso", exc_info=True)
            return "Senhor, não consegui apagar o compromisso. Tente de novo."
        return f"Apagado, senhor: {evento['titulo']} ({self._quando(evento)})."

    def buscar_compromisso(self, termo: str) -> str:
        """Procura compromissos pelo nome, local, descrição ou categoria.

        Args:
            termo: o que procurar, ex.: "dentista" ou "escola".
        """
        try:
            eventos = self._calendario.buscar(termo, limite=LISTA_MAX)
        except Exception:  # noqa: BLE001 - erro vira frase simples
            logger.warning("falha ao buscar compromisso", exc_info=True)
            return "Senhor, não consegui procurar no calendário agora."
        return self._lista(
            eventos,
            f"Não achei nenhum compromisso com '{termo}', senhor.",
            "Achei, senhor",
        )

    def proximo_compromisso(self) -> str:
        """Diz qual é o próximo compromisso do calendário próprio."""
        try:
            proximos = self._calendario.proximos(1, agora=self._agora())
        except Exception:  # noqa: BLE001 - erro vira frase simples
            logger.warning("falha ao ver proximo compromisso", exc_info=True)
            return "Senhor, não consegui ler o calendário agora. Tente de novo."
        if not proximos:
            return "Nenhum compromisso à frente, senhor. Agenda livre!"
        return f"Próximo compromisso, senhor: {self._frase_evento(proximos[0], com_codigo=True)}."

    def exportar_calendario_ics(self) -> str:
        """Exporta o calendário próprio inteiro como texto ICS (.ics).

        Devolve só o texto ICS, pronto para salvar em arquivo e abrir no
        Google Calendar, Outlook ou Apple Calendar.
        """
        try:
            return self._calendario.exportar_ics()
        except Exception:  # noqa: BLE001 - erro vira frase simples
            logger.warning("falha ao exportar calendario", exc_info=True)
            return "Senhor, não consegui exportar o calendário agora. Tente de novo."

    def importar_calendario_ics(self, texto_ics: str) -> str:
        """Importa compromissos de um texto ICS para o calendário próprio.

        Args:
            texto_ics: conteúdo inteiro do arquivo .ics exportado de outro
                calendário. Importar o mesmo arquivo duas vezes não duplica.
        """
        try:
            resultado = self._calendario.importar_ics(texto_ics)
        except ValueError as erro:
            return f"Senhor, não importei: {erro}"
        except Exception:  # noqa: BLE001 - erro vira frase simples
            logger.warning("falha ao importar calendario", exc_info=True)
            return "Senhor, não consegui importar o calendário. Tente de novo."
        importados = resultado["importados"]
        if importados == 0 and resultado["duplicados"]:
            return "Esses compromissos já estavam no calendário, senhor. Nada duplicado."
        if importados == 0:
            return "Não achei compromissos válidos nesse arquivo ICS, senhor."
        frase = f"Importei {importados} compromisso(s), senhor."
        if resultado["duplicados"]:
            frase += f" {resultado['duplicados']} já existia(m) e não duplicou."
        if resultado["ignorados"]:
            frase += f" {resultado['ignorados']} não deu para ler."
        return frase
