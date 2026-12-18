"""Ferramentas de tempo do Vértice: timer, cronometro, lembretes e pomodoro.

Timer, cronometro e pomodoro vivem na memoria desta instancia (fechou o Vértice,
eles somem). Lembretes ficam no ``lembretes.json`` da pasta de dados e sobrevivem
a fechar e abrir, mas o apito so toca com o Vértice aberto: um verificador em
thread (daemon, iniciado sob demanda) confere os vencimentos de tempos em tempos.
Nada aqui bloqueia: os avisos usam ``threading.Timer``.
"""

from __future__ import annotations

import inspect
import logging
import threading
import time
import unicodedata
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from jarvis import dados

logger = logging.getLogger(__name__)

ARQUIVO_LEMBRETES = "lembretes.json"
TIMER_MAX_MINUTOS = 24 * 60
LEMBRETE_MAX_MINUTOS = 30 * 24 * 60
VERIFICACAO_S = 0.5


def _duracao_falada(segundos: float) -> str:
    """Segundos viram frase: '1 hora e 5 minutos', '25 minutos', '30 segundos'."""
    total = max(int(round(segundos)), 0)
    horas, resto = divmod(total, 3600)
    minutos, segs = divmod(resto, 60)
    partes: list[str] = []
    if horas:
        partes.append(f"{horas} hora" if horas == 1 else f"{horas} horas")
    if minutos:
        partes.append(f"{minutos} minuto" if minutos == 1 else f"{minutos} minutos")
    if segs and not horas:
        partes.append(f"{segs} segundo" if segs == 1 else f"{segs} segundos")
    return " e ".join(partes) if partes else "0 segundos"


def _sem_acento(texto: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)
    ).lower()


def _apitar_padrao() -> None:
    """Apito: winsound no Windows; som do sistema (paplay/canberra) no Linux."""
    try:
        import sys

        if sys.platform.startswith("linux"):
            import shutil
            import subprocess
            from pathlib import Path

            som = Path("/usr/share/sounds/freedesktop/stereo/complete.oga")
            for comando in (
                ["paplay", str(som)] if som.exists() else None,
                ["canberra-gtk-play", "-i", "complete"],
                ["notify-send", "Vértice", "O tempo acabou, senhor!"],
            ):
                if comando and shutil.which(comando[0]):
                    for _ in range(3):
                        subprocess.run(  # noqa: S603 - comando fixo, sem entrada do usuario
                            comando, capture_output=True, timeout=10, check=False
                        )
                    return
            return
        import winsound

        for _ in range(3):
            winsound.Beep(880, 350)
    except Exception:  # noqa: BLE001 - apito e acessorio, nunca quebra a ferramenta
        logger.debug("apito indisponível nesta plataforma", exc_info=True)


class TempoTools:
    """Timer, cronômetro, lembretes e pomodoro (foco e pausa)."""

    TOOL_NAMES: tuple[str, ...] = (
        "criar_timer",
        "listar_timers",
        "cancelar_timer",
        "iniciar_cronometro",
        "parar_cronometro",
        "ver_cronometro",
        "criar_lembrete",
        "listar_lembretes",
        "apagar_lembrete",
        "iniciar_pomodoro",
        "parar_pomodoro",
        "status_pomodoro",
    )

    def __init__(
        self,
        pasta: Path | None = None,
        agora: Callable[[], Any] | None = None,
        tocar: Callable[..., None] | None = None,
        foco_s: float = 1500,
        pausa_s: float = 300,
    ) -> None:
        """Cria as ferramentas de tempo.

        Args:
            pasta: pasta de dados dos lembretes; None usa a pasta do usuario.
            agora: relogio injetavel em testes (datetime ou segundos); None usa o real.
            tocar: funcao do apito (injetavel em testes); None apita no Windows.
            foco_s: duracao do foco do pomodoro em segundos (padrao 25 minutos).
            pausa_s: duracao da pausa do pomodoro em segundos (padrao 5 minutos).
        """
        self._pasta = pasta
        self._agora = agora
        self._tocar = tocar
        self._foco_s = float(foco_s)
        self._pausa_s = float(pausa_s)
        self._trava = threading.RLock()
        self._timers: dict[str, dict[str, Any]] = {}
        self._contador_timers = 0
        self._cronometro_inicio: float | None = None
        self._pomodoro: dict[str, Any] | None = None
        self._verificador: threading.Thread | None = None

    # -- relogio e apito -------------------------------------------------
    def _agora_dt(self) -> datetime:
        if self._agora is None:
            return datetime.now()
        valor = self._agora()
        if isinstance(valor, datetime):
            return valor
        return datetime.fromtimestamp(float(valor))

    def _agora_s(self) -> float:
        if self._agora is None:
            return time.monotonic()
        valor = self._agora()
        if isinstance(valor, datetime):
            return valor.timestamp()
        return float(valor)

    def _apitar(self, mensagem: str = "") -> None:
        # Modo foco (nao perturbe): lembrete/compromisso ficam em silencio;
        # timer e pomodoro, que o senhor pediu na hora, continuam apitando.
        if mensagem.startswith(("Lembrete:", "Compromisso")):
            try:
                from jarvis import foco

                if foco.ativo(pasta=self._pasta):
                    logger.info("apito silenciado pelo modo foco: %s", mensagem[:60])
                    return
            except Exception:  # noqa: BLE001 - foco nunca quebra o apito
                logger.debug("modo foco indisponivel no apito", exc_info=True)
        if self._tocar is None:
            _apitar_padrao()
            return
        try:
            parametros = inspect.signature(self._tocar).parameters
            aceita_arg = any(
                p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD, p.VAR_POSITIONAL)
                for p in parametros.values()
            )
        except (TypeError, ValueError):
            aceita_arg = False
        try:
            if aceita_arg:
                self._tocar(mensagem)
            else:
                self._tocar()
        except Exception:  # noqa: BLE001 - apito nunca quebra a ferramenta
            logger.warning("falha ao tocar o aviso", exc_info=True)

    # -- timer -----------------------------------------------------------
    def criar_timer(self, minutos: float, nome: str = "") -> str:
        """Cria um timer que apita quando o tempo acaba.

        Args:
            minutos: daqui a quantos minutos apitar, ex.: 10 ou 0.5 (30 segundos).
            nome: nome do timer, ex.: "forno" ou "estudo". Vazio ganha um nome automático.
        """
        try:
            numero = float(minutos)
        except (TypeError, ValueError):
            numero = 0.0
        if not (0 < numero <= TIMER_MAX_MINUTOS):
            return "Senhor, o timer precisa ser de mais de zero até 24 horas."
        with self._trava:
            rotulo = " ".join(str(nome or "").split())
            if not rotulo:
                self._contador_timers += 1
                rotulo = f"timer {self._contador_timers}"
            antigo = self._timers.pop(rotulo.lower(), None)
            if antigo and antigo.get("agendador") is not None:
                antigo["agendador"].cancel()
            registro: dict[str, Any] = {
                "nome": rotulo,
                "fim": self._agora_s() + numero * 60,
                "vencido": False,
                "agendador": None,
            }
            agendador = threading.Timer(numero * 60, self._timer_venceu, args=(rotulo.lower(),))
            agendador.daemon = True
            registro["agendador"] = agendador
            self._timers[rotulo.lower()] = registro
            agendador.start()
        return f"Timer {rotulo} criado, senhor: apito em {_duracao_falada(numero * 60)}."

    def _timer_venceu(self, chave: str) -> None:
        with self._trava:
            registro = self._timers.get(chave)
            if registro is None or registro["vencido"]:
                return
            registro["vencido"] = True
            nome = registro["nome"]
        logger.info("timer venceu: %s", nome)
        self._apitar(f"Timer {nome} acabou!")

    def listar_timers(self) -> str:
        """Lista os timers ativos e quanto falta para cada um apitar."""
        with self._trava:
            registros = list(self._timers.values())
        if not registros:
            return "Nenhum timer ativo, senhor."
        agora = self._agora_s()
        partes = []
        for registro in registros:
            if registro["vencido"]:
                partes.append(f"{registro['nome']} (já acabou)")
            else:
                falta = max(registro["fim"] - agora, 0)
                partes.append(f"{registro['nome']} (faltam {_duracao_falada(falta)})")
        return "Timers, senhor: " + "; ".join(partes) + "."

    def cancelar_timer(self, nome: str) -> str:
        """Cancela um timer pelo nome.

        Args:
            nome: o nome do timer a cancelar, ex.: "forno".
        """
        alvo = _sem_acento(" ".join(str(nome or "").split()))
        if not alvo:
            return "Qual timer eu cancelo, senhor?"
        with self._trava:
            chave = next(
                (k for k in self._timers if _sem_acento(k) == alvo),
                None,
            ) or next((k for k in self._timers if alvo in _sem_acento(k)), None)
            if chave is None:
                return f"Não achei um timer chamado {nome}, senhor."
            registro = self._timers.pop(chave)
            if registro.get("agendador") is not None:
                registro["agendador"].cancel()
        return f"Timer {registro['nome']} cancelado, senhor."

    # -- cronometro ------------------------------------------------------
    def iniciar_cronometro(self) -> str:
        """Inicia (ou reinicia) o cronômetro do zero."""
        with self._trava:
            self._cronometro_inicio = self._agora_s()
        return "Cronômetro iniciado, senhor. É só pedir para parar ou ver o tempo."

    def parar_cronometro(self) -> str:
        """Para o cronômetro e fala quanto tempo passou."""
        with self._trava:
            inicio = self._cronometro_inicio
            self._cronometro_inicio = None
        if inicio is None:
            return "O cronômetro não estava rodando, senhor."
        decorrido = max(self._agora_s() - inicio, 0)
        return f"Cronômetro parado, senhor: {_duracao_falada(decorrido)}."

    def ver_cronometro(self) -> str:
        """Fala quanto tempo o cronômetro já marcou, sem parar."""
        with self._trava:
            inicio = self._cronometro_inicio
        if inicio is None:
            return "O cronômetro não está rodando, senhor."
        decorrido = max(self._agora_s() - inicio, 0)
        return f"Cronômetro em {_duracao_falada(decorrido)}, senhor."

    # -- lembretes -------------------------------------------------------
    def _carregar_lembretes(self) -> list[dict[str, Any]]:
        bruto = dados.ler(ARQUIVO_LEMBRETES, {"lembretes": []}, pasta=self._pasta)
        if isinstance(bruto, dict) and isinstance(bruto.get("lembretes"), list):
            return [i for i in bruto["lembretes"] if isinstance(i, dict)]
        return []

    def _salvar_lembretes(self, lembretes: list[dict[str, Any]]) -> bool:
        return dados.gravar(ARQUIVO_LEMBRETES, {"lembretes": lembretes}, pasta=self._pasta)

    def criar_lembrete(self, texto: str, minutos: float) -> str:
        """Cria um lembrete que apita daqui a alguns minutos.

        O lembrete fica salvo mesmo fechando o Vértice, mas o apito só toca
        com o Vértice aberto.

        Args:
            texto: o que lembrar, ex.: "tomar água" ou "fazer a lição".
            minutos: daqui a quantos minutos lembrar, ex.: 30.
        """
        limpo = " ".join(str(texto or "").split())
        if not limpo:
            return "Lembrar do quê, senhor?"
        try:
            numero = float(minutos)
        except (TypeError, ValueError):
            numero = 0.0
        if not (0 < numero <= LEMBRETE_MAX_MINUTOS):
            return "Senhor, o lembrete precisa ser de mais de zero até 30 dias."
        agora = self._agora_dt()
        vencimento = agora + timedelta(minutes=numero)
        lembretes = self._carregar_lembretes()
        lembretes.append(
            {
                "texto": limpo,
                "vencimento": vencimento.isoformat(timespec="seconds"),
                "criado": agora.isoformat(timespec="seconds"),
                "avisado": False,
            }
        )
        if not self._salvar_lembretes(lembretes):
            return "Senhor, não consegui salvar o lembrete. Tente de novo."
        self._iniciar_verificador()
        return (
            f"Lembrete criado, senhor: {limpo}, em {_duracao_falada(numero * 60)} "
            f"(às {vencimento.strftime('%H:%M')}). Ele fica salvo mesmo fechando o "
            "Vértice, mas o apito só toca com o Vértice aberto."
        )

    def listar_lembretes(self) -> str:
        """Lista os lembretes pendentes e quando cada um vence."""
        lembretes = self._carregar_lembretes()
        pendentes = [i for i in lembretes if not i.get("avisado")]
        if not pendentes:
            return "Nenhum lembrete pendente, senhor."
        self._iniciar_verificador()
        agora = self._agora_dt()
        partes = []
        for item in pendentes:
            try:
                vencimento = datetime.fromisoformat(str(item.get("vencimento", "")))
            except ValueError:
                continue
            falta = (vencimento - agora).total_seconds()
            quando = (
                f"em {_duracao_falada(falta)}"
                if falta > 0
                else "vencido, aguardando o Vértice avisar"
            )
            partes.append(f"{item.get('texto', 'lembrete')} ({quando})")
        if not partes:
            return "Nenhum lembrete pendente, senhor."
        return "Lembretes, senhor: " + "; ".join(partes) + "."

    def apagar_lembrete(self, texto: str) -> str:
        """Apaga um lembrete pelo texto (ou parte dele).

        Args:
            texto: o lembrete a apagar, ex.: "tomar água".
        """
        alvo = _sem_acento(" ".join(str(texto or "").split()))
        if not alvo:
            return "Qual lembrete eu apago, senhor?"
        lembretes = self._carregar_lembretes()
        restantes = [i for i in lembretes if alvo not in _sem_acento(str(i.get("texto", "")))]
        if len(restantes) == len(lembretes):
            return f"Não achei um lembrete com {texto}, senhor."
        if not self._salvar_lembretes(restantes):
            return "Senhor, não consegui apagar o lembrete. Tente de novo."
        return f"Lembrete apagado, senhor: {texto}."

    def iniciar_verificador(self) -> None:
        """Liga o verificador de lembretes e do calendario (chamado ao abrir)."""
        self._iniciar_verificador()

    def _iniciar_verificador(self) -> None:
        with self._trava:
            if self._verificador is not None and self._verificador.is_alive():
                return
            fio = threading.Thread(
                target=self._verificar_lembretes, name="jarvis-lembretes", daemon=True
            )
            self._verificador = fio
            fio.start()

    def _verificar_lembretes(self) -> None:
        ciclos = 0
        while True:
            time.sleep(VERIFICACAO_S)
            ciclos += 1
            try:
                lembretes = self._carregar_lembretes()
                agora = self._agora_dt()
                vencidos = []
                for item in lembretes:
                    if item.get("avisado"):
                        continue
                    try:
                        vencimento = datetime.fromisoformat(str(item.get("vencimento", "")))
                    except ValueError:
                        continue
                    if vencimento <= agora:
                        item["avisado"] = True
                        vencidos.append(str(item.get("texto", "lembrete")))
                if vencidos:
                    self._salvar_lembretes(lembretes)
                    for texto in vencidos:
                        logger.info("lembrete venceu: %s", texto)
                        self._apitar(f"Lembrete: {texto}")
                if ciclos % 60 == 1:  # calendario: conferir ~1x por 30s, nao a cada ciclo
                    self._verificar_calendario(agora)
            except Exception:  # noqa: BLE001 - verificador nunca pode morrer
                logger.warning("falha ao verificar lembretes", exc_info=True)

    def _verificar_calendario(self, agora: datetime) -> None:
        """Apita lembretes do calendario embutido (0.26.0), sem repetir aviso."""
        try:
            from jarvis import calendario

            vencendo = calendario.Calendario(pasta=self._pasta).lembretes_vencendo(agora)
        except Exception:  # noqa: BLE001 - calendario nunca derruba o verificador
            logger.debug("calendario indisponivel no verificador", exc_info=True)
            return
        if not vencendo:
            return
        bruto = dados.ler("calendario_avisados.json", {"avisados": []}, pasta=self._pasta)
        avisados = bruto.get("avisados") if isinstance(bruto, dict) else []
        avisados = [str(item) for item in avisados] if isinstance(avisados, list) else []
        novos = []
        for evento in vencendo:
            chave = f"{evento.get('serie_id') or evento.get('id')}|{evento.get('ocorrencia_inicio') or evento.get('inicio')}"
            if chave not in avisados:
                avisados.append(chave)
                novos.append(str(evento.get("titulo") or "compromisso"))
        if novos:
            dados.gravar(
                "calendario_avisados.json", {"avisados": avisados[-500:]}, pasta=self._pasta
            )
            for titulo in novos:
                logger.info("lembrete do calendario venceu: %s", titulo)
                self._apitar(f"Compromisso chegando: {titulo}")

    # -- pomodoro --------------------------------------------------------
    def iniciar_pomodoro(self, ciclos: int = 4) -> str:
        """Inicia o pomodoro: foco de 25 minutos e pausa de 5, com apito entre as fases.

        Args:
            ciclos: quantos ciclos de foco fazer (padrão 4).
        """
        try:
            total = int(ciclos)
        except (TypeError, ValueError):
            total = 0
        if not (1 <= total <= 12):
            return "Senhor, o pomodoro vai de 1 até 12 ciclos."
        with self._trava:
            self._cancelar_pomodoro()
            self._pomodoro = {"ciclo": 1, "total": total, "fase": "foco", "agendador": None}
            self._agendar_fase()
        return (
            f"Pomodoro iniciado, senhor: ciclo 1 de {total}, "
            f"foco de {_duracao_falada(self._foco_s)}. Eu apito na pausa."
        )

    def _agendar_fase(self) -> None:
        """Agenda o fim da fase atual (chamar com a trava segurada)."""
        estado = self._pomodoro
        if estado is None:
            return
        duracao = self._foco_s if estado["fase"] == "foco" else self._pausa_s
        estado["fim"] = self._agora_s() + duracao
        agendador = threading.Timer(duracao, self._pomodoro_venceu)
        agendador.daemon = True
        estado["agendador"] = agendador
        agendador.start()

    def _pomodoro_venceu(self) -> None:
        with self._trava:
            estado = self._pomodoro
            if estado is None:
                return
            if estado["fase"] == "foco" and estado["ciclo"] >= estado["total"]:
                self._pomodoro = None
                mensagem = "Pomodoro terminado! Bom trabalho, senhor."
            elif estado["fase"] == "foco":
                estado["fase"] = "pausa"
                self._agendar_fase()
                mensagem = "Foco terminado! Pausa agora, senhor."
            else:
                estado["ciclo"] += 1
                estado["fase"] = "foco"
                self._agendar_fase()
                mensagem = f"Pausa terminada! Foco de novo, ciclo {estado['ciclo']}."
        logger.info("pomodoro: %s", mensagem)
        self._apitar(mensagem)

    def _cancelar_pomodoro(self) -> None:
        if self._pomodoro and self._pomodoro.get("agendador") is not None:
            self._pomodoro["agendador"].cancel()
        self._pomodoro = None

    def parar_pomodoro(self) -> str:
        """Para o pomodoro na hora."""
        with self._trava:
            rodando = self._pomodoro is not None
            self._cancelar_pomodoro()
        if not rodando:
            return "O pomodoro não estava rodando, senhor."
        return "Pomodoro parado, senhor."

    def status_pomodoro(self) -> str:
        """Fala em que ciclo e fase o pomodoro está e quanto falta."""
        with self._trava:
            estado = dict(self._pomodoro) if self._pomodoro else None
        if estado is None:
            return "Nenhum pomodoro rodando, senhor."
        falta = max(estado.get("fim", 0) - self._agora_s(), 0)
        fase = "foco" if estado["fase"] == "foco" else "pausa"
        return (
            f"Pomodoro no ciclo {estado['ciclo']} de {estado['total']}, "
            f"fase de {fase}, faltam {_duracao_falada(falta)}, senhor."
        )
