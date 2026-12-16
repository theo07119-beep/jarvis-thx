"""Controlador do assistente de voz: inicia, para e reinicia sem travar a janela.

O assistente (``LiveAssistant``) roda numa thread com o PROPRIO loop asyncio. A janela (ou a
API do JavaScript) chama ``iniciar``/``parar``/``reiniciar`` de qualquer thread; parar cancela
a tarefa do assistente dentro do loop dele, o que fecha microfone, alto-falante e a conexao
com o Google do jeito normal (os blocos ``finally`` do assistente).

Se o Google recusar a chave ao conectar (``ChaveInvalidaError``), o controlador nao tenta de
novo: avisa o observador com ``on_aviso_chave(mensagem)`` (a janela mostra o botao
"Atualizar chave").
"""

from __future__ import annotations

import asyncio
import logging
import sys
import threading
import time
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Protocol

from jarvis.errors import ChaveInvalidaError, ConfigError

if TYPE_CHECKING:
    from jarvis.config import Settings

logger = logging.getLogger(__name__)

MSG_CHAVE_PAROU = (
    'A chave do Google parou de funcionar. Clique em "Atualizar chave" e cole uma chave nova.'
)
MSG_FALHA = "Senhor, algo deu errado e precisei parar. Os detalhes ficaram no log."
ESPERA_PARAR_S = 5.0
ESPERA_PRONTO_S = 5.0  # tempo maximo esperando o assistente existir (chat por texto)
ESPERA_EXECUTOR_S = 3.0  # tempo maximo esperando as threads do to_thread ao fechar o loop


class Assistente(Protocol):
    """O que o controlador precisa do assistente: um ``run()`` assincrono."""

    def run(self) -> Coroutine[Any, Any, None]: ...


FabricaAssistente = Callable[["Settings", Any], Assistente]


def _fabrica_padrao(settings: Settings, observer: Any) -> Assistente:
    from jarvis.assistants.live_assistant import LiveAssistant
    from jarvis.tools import ToolRegistry

    return LiveAssistant(settings, ToolRegistry(settings), observer=observer)


@dataclass
class _Execucao:
    """Uma rodada do assistente (cada reinicio cria outra)."""

    thread: threading.Thread | None = None
    loop: asyncio.AbstractEventLoop | None = None
    tarefa: asyncio.Task[None] | None = None
    assistente: Assistente | None = None  # para o chat por texto enfileirar
    parar_pedido: bool = False
    pronto: threading.Event = field(default_factory=threading.Event)


class Controlador:
    """Liga e desliga o assistente de voz em segundo plano."""

    def __init__(
        self,
        observer: Any,
        carregar_settings: Callable[[], Settings],
        fabrica: FabricaAssistente | None = None,
        camera: Any = None,
        mute: Any = None,
    ) -> None:
        """Cria o controlador.

        Args:
            observer: quem mostra o estado (a ``OrbWindow``); recebe ``on_state``,
                ``on_transcript`` e, se tiver, ``on_aviso_chave``.
            carregar_settings: le as configuracoes atuais (chamado a cada inicio, para pegar
                a chave/voz que acabaram de ser salvas).
            fabrica: cria o assistente a partir das configuracoes (testes passam um falso).
            camera: gerenciador da camera (webcam), entregue ao assistente para ele
                enviar os quadros na sessao; None = so voz.
            mute: estado do mute do microfone, entregue ao assistente para ele
                parar de enviar audio enquanto estiver mutado; None = sempre aberto.
        """
        self._camera = camera
        self._mute = mute
        self._observer = observer
        self._carregar = carregar_settings
        self._fabrica = fabrica or _fabrica_padrao
        # _comando: um comando por vez (iniciar/parar/reiniciar). _estado: trava curta, usada
        # tambem pela thread do assistente (nunca fica presa esperando outra thread).
        self._comando = threading.Lock()
        self._estado = threading.Lock()
        self._atual: _Execucao | None = None
        # Thread de uma rodada que nao parou a tempo: enquanto viver, nao comeca outra (seriam
        # dois assistentes com o mesmo microfone e duas conexoes com o Google).
        self._velha: threading.Thread | None = None
        # Puxar assunto: ultima atividade observada + trava do vigia proativo.
        self._ultima_atividade = time.monotonic()
        self._ultimo_puxao = 0.0
        threading.Thread(target=self._vigia_proativo, daemon=True, name="puxar-assunto").start()

    @property
    def rodando(self) -> bool:
        """True enquanto a thread do assistente estiver viva."""
        atual = self._atual
        return atual is not None and atual.thread is not None and atual.thread.is_alive()

    # ------------------------------------------------------------------ comandos
    def iniciar(self) -> bool:
        """Inicia o assistente se ainda nao estiver rodando.

        Returns:
            True se esta rodando (ja estava ou acabou de iniciar); False sem chave ou se as
            configuracoes nao puderam ser lidas.
        """
        with self._comando:
            return self._iniciar()

    def parar(self, espera_s: float = ESPERA_PARAR_S) -> bool:
        """Para o assistente (cancela a tarefa no loop dele) e espera a thread terminar.

        Returns:
            True se parou (ou nao estava rodando); False se a thread nao terminou a tempo.
        """
        with self._comando:
            return self._parar(espera_s)

    def enviar_texto(self, texto: str) -> bool:
        """Manda uma mensagem digitada na janela para a conversa (chat por texto).

        Se o assistente estiver parado e houver chave, inicia primeiro; a
        mensagem fica na fila dele e vai na sessao assim que conectar (ou na
        ativa, se ja estiver conversando). A resposta vem falada e em legenda.

        Returns:
            True se a mensagem entrou na fila; False sem chave, se o
            assistente nao iniciou a tempo ou nao aceita texto.
        """
        if not self.rodando and not self.iniciar():
            return False
        with self._estado:
            execucao = self._atual
        if execucao is None:
            return False
        # A fabrica roda na thread do assistente: espera ele existir (pouco
        # tempo; se a rodada ja morreu, "pronto" tambem e marcado no finally).
        execucao.pronto.wait(ESPERA_PRONTO_S)
        with self._estado:
            assistente = execucao.assistente
            parado = execucao.parar_pedido or self._atual is not execucao
        if assistente is None or parado:
            logger.warning("texto nao enviado: assistente nao esta pronto")
            return False
        enfileirar = getattr(assistente, "enfileirar_texto", None)
        if not callable(enfileirar):
            return False
        try:
            return bool(enfileirar(texto))
        except Exception:  # noqa: BLE001 - chat nunca derruba a janela
            logger.warning("falha ao enfileirar o texto", exc_info=True)
            return False

    def reiniciar(self) -> bool:
        """Para e inicia de novo com as configuracoes atuais (voz, chave, ElevenLabs)."""
        with self._comando:
            self._parar(ESPERA_PARAR_S)
            return self._iniciar()

    def _iniciar(self) -> bool:
        velha = self._velha
        if velha is not None:
            velha.join(ESPERA_PARAR_S)  # fora da trava: a thread velha pode precisar dela
            if velha.is_alive():
                logger.warning("nao iniciei: o assistente anterior ainda nao terminou de parar")
                return False
            self._velha = None
        with self._estado:
            if self.rodando:
                return True
            try:
                settings = self._carregar()
            except ConfigError as erro:
                logger.warning("nao iniciei o assistente: %s", erro)
                return False
            if not settings.api_key:
                logger.info("assistente nao iniciado: falta a chave do Google")
                return False
            execucao = _Execucao()
            execucao.thread = threading.Thread(
                target=self._rodar,
                args=(execucao, settings),
                name="jarvis-assistente",
                daemon=True,
            )
            self._atual = execucao
            execucao.thread.start()
            logger.info("assistente iniciado")
            return True

    def _parar(self, espera_s: float) -> bool:
        with self._estado:
            execucao, self._atual = self._atual, None
            if execucao is None:
                return True
            execucao.parar_pedido = True
            loop, tarefa = execucao.loop, execucao.tarefa
            if loop is not None and tarefa is not None:
                try:
                    loop.call_soon_threadsafe(tarefa.cancel)
                except RuntimeError:  # loop ja fechado
                    pass
        thread = execucao.thread
        if thread is None or thread is threading.current_thread():
            return True
        thread.join(espera_s)
        parou = not thread.is_alive()
        if not parou:
            self._velha = thread
            logger.warning("o assistente demorou para parar")
        else:
            logger.info("assistente parado")
        return parou

    # ------------------------------------------------------------------ thread
    def _rodar(self, execucao: _Execucao, settings: Settings) -> None:
        loop = asyncio.new_event_loop()
        try:
            asyncio.set_event_loop(loop)
            assistente = self._fabrica(settings, _ObservadorAtividade(self._observer, self.registrar_atividade))
            with self._estado:
                execucao.assistente = assistente
            definir_camera = getattr(assistente, "definir_fonte_camera", None)
            if self._camera is not None and callable(definir_camera):
                definir_camera(self._camera)
            definir_mute = getattr(assistente, "definir_fonte_mute", None)
            if self._mute is not None and callable(definir_mute):
                definir_mute(self._mute)
            tarefa = loop.create_task(assistente.run())
            with self._estado:
                execucao.loop, execucao.tarefa = loop, tarefa
                if execucao.parar_pedido:
                    tarefa.cancel()
            execucao.pronto.set()
            loop.run_until_complete(tarefa)
        except asyncio.CancelledError:
            pass  # parado de proposito (parar/reiniciar)
        except ChaveInvalidaError:
            logger.error("o Google recusou a chave: assistente parado ate trocar a chave")
            self._avisar_chave()
        except ConfigError as erro:
            logger.error("assistente parou por configuracao: %s", erro)
            self._avisar("offline", str(erro))
        except Exception:  # noqa: BLE001 - mostra na janela em vez de sumir calado
            logger.exception("o assistente parou")
            self._avisar("offline", MSG_FALHA)
        finally:
            execucao.pronto.set()
            _fechar_loop(loop)

    def _avisar(self, estado: str, mensagem: str) -> None:
        for metodo, argumentos in (
            ("on_state", (estado,)),
            ("on_transcript", ("sistema", mensagem)),
        ):
            _chamar(self._observer, metodo, *argumentos)

    def _avisar_chave(self) -> None:
        _chamar(self._observer, "on_state", "offline")
        if getattr(self._observer, "on_aviso_chave", None) is not None:
            _chamar(self._observer, "on_aviso_chave", MSG_CHAVE_PAROU)
        else:
            _chamar(self._observer, "on_transcript", "sistema", MSG_CHAVE_PAROU)

    # ------------------------------------------------------------- puxar assunto
    def registrar_atividade(self) -> None:
        """Marca que houve conversa agora (a janela/assistente avisa)."""
        self._ultima_atividade = time.monotonic()

    def _vigia_proativo(self) -> None:
        """Se ficar quieto e a preferência permitir, puxa assunto (sem encher)."""
        while True:
            time.sleep(60)  # vigia leve: acorda 1x/min, nao fica lendo arquivo
            try:
                if not self.rodando:
                    continue
                from jarvis.ui import preferencias

                if preferencias.carregar().get("puxar_assunto", True) is False:
                    continue
                from jarvis import foco

                if foco.ativo():  # modo foco: nao perturbe, nem puxando assunto
                    continue
                agora = time.monotonic()
                if agora - self._ultima_atividade < 240 or agora - self._ultimo_puxao < 900:
                    continue
                self._ultimo_puxao = agora
                self._ultima_atividade = agora
                self.enviar_texto(
                    "[instrução interna, não é o senhor falando] Ficou quieto por aqui. "
                    "Puxe um assunto curto e leve em UMA frase, como um mordomo amigo: "
                    "pergunte como está o dia, sugira uma ideia de vídeo ou conte uma "
                    "curiosidade rápida. Sem repetir o último assunto e sem usar ferramentas."
                )
            except Exception:  # noqa: BLE001 - vigia nunca derruba o app
                logger.debug("vigia proativo falhou", exc_info=True)


class _ObservadorAtividade:
    """Repasa tudo ao observador real e marca atividade quando há fala."""

    def __init__(self, real: Any, registrar: Callable[[], None]) -> None:
        self._real = real
        self._registrar = registrar

    def __getattr__(self, nome: str) -> Any:
        alvo = getattr(self._real, nome)
        if nome in ("on_transcript", "on_tool") and callable(alvo):
            def embrulho(*args: Any, **kwargs: Any) -> Any:
                self._registrar()
                return alvo(*args, **kwargs)
            return embrulho
        return alvo


def _chamar(observer: Any, metodo: str, *argumentos: Any) -> None:
    funcao = getattr(observer, metodo, None)
    if funcao is None:
        return
    try:
        funcao(*argumentos)
    except Exception:  # noqa: BLE001 - a janela nunca derruba o controlador
        logger.debug("observador falhou em %s", metodo, exc_info=True)


def _fechar_loop(loop: asyncio.AbstractEventLoop) -> None:
    """Cancela o que sobrou, espera as threads do to_thread e fecha o loop."""
    try:
        pendentes = [tarefa for tarefa in asyncio.all_tasks(loop) if not tarefa.done()]
        for tarefa in pendentes:
            tarefa.cancel()
        if pendentes:
            loop.run_until_complete(asyncio.gather(*pendentes, return_exceptions=True))
        loop.run_until_complete(loop.shutdown_asyncgens())
        _desligar_executor(loop, ESPERA_EXECUTOR_S)
    except Exception:  # noqa: BLE001
        logger.debug("falha ao fechar o loop do assistente", exc_info=True)
    finally:
        asyncio.set_event_loop(None)
        loop.close()


def _desligar_executor(loop: asyncio.AbstractEventLoop, timeout: float) -> None:
    """Espera as threads do ``to_thread`` por no maximo ``timeout`` segundos.

    ``shutdown_default_executor(timeout=...)`` so existe a partir do Python 3.12. No 3.11 a
    versao sem ``timeout`` espera para sempre (e um ``wait_for`` nao resolve: ela faz
    ``thread.join()`` no ``finally``). Por isso, no 3.11, fazemos o mesmo que o 3.12 faz por
    dentro: desligamos o executor numa thread auxiliar e esperamos no maximo ``timeout``.
    Uma thread presa (ex.: lendo o microfone) termina sozinha depois; o loop fecha mesmo assim.
    """
    if sys.version_info >= (3, 12):
        # typeshed do AbstractEventLoop ainda nao tem o parametro (o BaseEventLoop tem).
        loop.run_until_complete(
            loop.shutdown_default_executor(timeout=timeout)  # type: ignore[call-arg]
        )
        return
    executor = getattr(loop, "_default_executor", None)
    if executor is None:
        return
    ajudante = threading.Thread(
        target=executor.shutdown, kwargs={"wait": True}, name="jarvis-fecha-executor", daemon=True
    )
    ajudante.start()
    ajudante.join(timeout)
    if ajudante.is_alive():
        logger.warning("as threads do assistente demoraram mais de %.0f s para terminar", timeout)


