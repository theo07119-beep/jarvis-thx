"""Janela do orb: mostra o Jarvis com um dos visuais animados, reagindo ao estado e a voz.

Usa o ``pywebview`` (no Windows, o WebView2 do Edge, que ja vem no Windows 10/11).
O ``pywebview`` so e importado quando a janela e criada, para que testes e o modo
terminal funcionem sem ele.

O pywebview recebe o HTML como texto (sem arquivos relativos), entao ``montar_html()``
injeta no ``orb.html`` a configuracao inicial (``window.JARVIS_CONFIG``) e o codigo de cada
visual de ``ui/visuais/*.js``.
"""

from __future__ import annotations

import html
import json
import logging
import math
import queue
import re
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from jarvis import atualizacao
from jarvis.assistants.observer import Speaker, State
from jarvis.config import pasta_pacote
from jarvis.errors import ConfigError
from jarvis.ui import preferencias
from jarvis.ui.api_config import ApiJs, estado_config, ponte_js

if TYPE_CHECKING:
    from jarvis.config import Settings

logger = logging.getLogger(__name__)

UI_DIR = pasta_pacote() / "ui"  # congelado: sys._MEIPASS/jarvis/ui
ORB_HTML = UI_DIR / "orb.html"
VISUAIS_DIR = UI_DIR / "visuais"
ICON_FILE = UI_DIR / "jarvis.ico"

WINDOW_SIZE = (1280, 760)
MIN_SIZE = (900, 600)  # tamanho minimo do modo normal (restaurado ao expandir)
# Modo mini: pilula flutuante no canto superior direito, sempre por cima.
# A janela nasce com min_size=MINI_SIZE porque o minimo nativo (WinForms/GTK)
# travaria o resize para a pilula se fosse 900x600; o tamanho normal volta
# ao expandir (minimizar_canto/expandir tambem alternam o atributo min_size,
# que alguns backends leem na hora).
MINI_SIZE = (440, 58)
MINI_MARGEM = 16  # respiro ate a borda da tela, em pixels logicos
BACKGROUND = "#030605"
LEVEL_INTERVAL_S = 1 / 30  # no maximo 30 atualizacoes de volume por segundo
LEVEL_MIN_CHANGE = 0.02
ABAS_CONFIG: tuple[str, ...] = (
    "geral",
    "permissoes",
    "chave",
    "elevenlabs",
    "calendario",
    "sobre",
)

MARCADOR_CONFIG = "/*JARVIS_CONFIG*/"
MARCADOR_VISUAIS = "<!--JARVIS_VISUAIS-->"
_FIM_DE_SCRIPT = re.compile(r"</(script)", re.IGNORECASE)


def montar_config(settings: Settings | None = None) -> dict[str, Any]:
    """Monta o ``window.JARVIS_CONFIG`` que o orb.html le ao abrir.

    Args:
        settings: configuracoes do Jarvis; None usa so a preferencia salva e ``info`` vazio.

    Returns:
        ``{"visual": id, "primeiraVez": bool, "info": {...}, "config": {...},
        "precisaConfigurar": bool}``. Sem nada escolhido (nem no .env nem salvo), ``visual``
        e ``preferencias.VISUAL_PADRAO`` (a Galaxia Neural) e ``primeiraVez`` e True; a janela
        abre direto no visual e a pessoa troca pelo botao. ``config`` e o mesmo objeto de
        ``estado_config()`` (sem chaves); ``precisaConfigurar`` e True quando nao ha chave do
        Google em nenhuma fonte (a janela mostra o assistente de configuracao).
    """
    forcado = settings.visual if settings is not None else ""
    escolhido = preferencias.visual_inicial(forcado)
    visual = escolhido or preferencias.VISUAL_PADRAO
    info: dict[str, Any] = {}
    if settings is not None:
        info = {
            "voz": "ElevenLabs" if settings.uses_elevenlabs else settings.voice,
            "modelo": settings.live_model,
            "fone": settings.headphones,
            "nome": settings.user_name,
        }
    config: dict[str, Any] = {}
    if settings is not None:
        try:
            config = estado_config(settings)
        except Exception:  # noqa: BLE001 - a janela abre mesmo sem o resumo
            logger.warning("nao consegui montar o estado da configuracao", exc_info=True)
    return {
        "visual": visual,
        "tema_cor": preferencias.tema_cor_inicial(),
        "primeiraVez": escolhido is None,
        "info": info,
        "config": config,
        "precisaConfigurar": settings is None or not settings.has_api_key,
        "modo_barrinha": preferencias.barrinha_ligada(),
        "pessoinha": preferencias.pessoinha_inicial(),
    }


def _json_para_script(valor: Any) -> str:
    """Serializa em JSON seguro para ficar dentro de um ``<script>`` (sem ``</`` nem ``<!--``)."""
    texto = json.dumps(valor, ensure_ascii=False)
    return texto.replace("</", "<\\/").replace("<!--", "<\\u0021--")


def _scripts_dos_visuais(pasta: Path) -> str:
    """Um ``<script>`` por ``visuais/*.js``, em ordem alfabetica do nome do arquivo."""
    try:
        arquivos = sorted(pasta.glob("*.js"), key=lambda caminho: caminho.name)
    except OSError:
        logger.warning("nao consegui listar a pasta de visuais %s", pasta, exc_info=True)
        return ""
    blocos: list[str] = []
    for arquivo in arquivos:
        try:
            codigo = arquivo.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            logger.warning("nao consegui ler o visual %s", arquivo.name, exc_info=True)
            continue
        # Um "</script" dentro do codigo fecharia a tag antes da hora.
        codigo = _FIM_DE_SCRIPT.sub(r"<\\/\1", codigo)
        nome = html.escape(arquivo.stem, quote=True)
        blocos.append(f'<script data-visual="{nome}">\n{codigo}\n</script>')
    return "\n".join(blocos)


def montar_html(
    config: dict[str, Any],
    *,
    html_path: Path | None = None,
    visuais_dir: Path | None = None,
) -> str:
    """Le o orb.html e injeta a configuracao e os visuais nos marcadores.

    Substitui ``/*JARVIS_CONFIG*/`` por ``window.JARVIS_CONFIG = {...};`` e
    ``<!--JARVIS_VISUAIS-->`` por um ``<script>`` para cada visual. Se um marcador nao existir,
    o HTML segue sem aquela parte (e fica um aviso no log).

    Args:
        config: o objeto ``JARVIS_CONFIG`` (veja ``montar_config``).
        html_path: arquivo HTML; None usa ``ORB_HTML``.
        visuais_dir: pasta dos .js; None usa ``VISUAIS_DIR``.

    Returns:
        O HTML pronto para o ``webview.create_window(html=...)``.
    """
    pagina = (html_path or ORB_HTML).read_text(encoding="utf-8")
    if MARCADOR_CONFIG in pagina:
        injecao = f"window.JARVIS_CONFIG = {_json_para_script(config)};"
        pagina = pagina.replace(MARCADOR_CONFIG, injecao, 1)
    else:
        logger.warning("orb.html sem o marcador %s: configuracao nao injetada", MARCADOR_CONFIG)
    if MARCADOR_VISUAIS in pagina:
        scripts = _scripts_dos_visuais(visuais_dir or VISUAIS_DIR)
        pagina = pagina.replace(MARCADOR_VISUAIS, scripts, 1)
    else:
        logger.warning("orb.html sem o marcador %s: visuais nao injetados", MARCADOR_VISUAIS)
    return pagina


class OrbWindow:
    """Janela do orb (1280x760, minimo 900x600). Implementa o ``AssistantObserver``.

    Todos os metodos ``on_*`` podem ser chamados de qualquer thread, nunca levantam e
    nunca bloqueiam: eles so enfileiram o comando. Uma thread propria envia o JavaScript
    para a janela. Assim a animacao nunca atrasa o audio (o ``evaluate_js`` espera a
    janela responder, e isso nao pode acontecer no loop de voz).
    Se a janela ainda nao carregou, o ultimo estado fica guardado e e aplicado depois.
    """

    def __init__(
        self,
        settings: Settings | None = None,
        title: str = "Jarvis",
        api: ApiJs | None = None,
        escondida: bool = False,
    ) -> None:
        try:
            import webview
        except ImportError as error:  # pragma: no cover - depende do ambiente
            raise ConfigError(
                "O modo orb precisa do pywebview. Instale com: python -m pip install pywebview "
                "(ou use jarvis --modo voz)."
            ) from error
        self._webview = webview
        self._ready = threading.Event()
        self._lock = threading.Lock()
        self._state: State = "idle"
        self._last_level = 0.0
        self._last_level_at = 0.0
        self._commands: queue.Queue[str] = queue.Queue()  # estado, legendas e acoes, em ordem
        self._pending_level: str | None = None  # volume: so o mais recente importa
        self._pending_mic: str | None = None  # teste do microfone: so o mais recente importa
        self._pending_previa: str | None = None  # previa da camera: so a mais recente importa
        self._api = api if api is not None else ApiJs()
        self._api._ligar(janela=self)
        # Estilo Kobi: por padrao JA nasce barrinha no topo (hover expande).
        # So nasce grande na primeira configuracao ou se a pessoa desligou o modo.
        self._mini = bool(
            not escondida
            and settings is not None
            and settings.has_api_key
            and preferencias.barrinha_ligada()
        )
        self._tamanho_normal: tuple[int, int] = WINDOW_SIZE
        self._pos_normal: tuple[int, int] | None = None
        self._oculta = escondida
        self._fechando = False  # fechar de verdade (sair/atualizar): o X nao esconde
        self._ao_fechar: Callable[[], bool] | None = None  # prontidao decide o X
        self._wake = threading.Event()
        threading.Thread(target=self._dispatch_loop, name="orb-js", daemon=True).start()
        self._window: Any = webview.create_window(
            title,
            html=montar_html(montar_config(settings)),
            js_api=ponte_js(self._api),
            width=MINI_SIZE[0] if self._mini else WINDOW_SIZE[0],
            height=MINI_SIZE[1] if self._mini else WINDOW_SIZE[1],
            on_top=self._mini,
            min_size=MINI_SIZE,  # senao o SO nao deixa encolher para a pilula
            background_color=BACKGROUND,
            hidden=escondida,
        )
        self._window.events.loaded += self._on_loaded
        self._window.events.closing += self._ao_clicar_x

    # ------------------------------------------------------------------ ciclo de vida
    def start(self, worker: Callable[[], None]) -> None:
        """Abre a janela (bloqueia ate ela ser fechada) e roda ``worker`` numa thread.

        Args:
            worker: funcao que roda o assistente (ex.: o loop do LiveAssistant).
        """
        thread = threading.Thread(target=worker, name="jarvis-assistente", daemon=True)
        # Instaladores de atualizacoes anteriores ja rodaram: limpa a pasta temporaria.
        threading.Thread(
            target=atualizacao.limpar_downloads_antigos, name="jarvis-limpeza", daemon=True
        ).start()
        icon = str(ICON_FILE) if ICON_FILE.exists() else None
        try:
            self._webview.start(thread.start, icon=icon)
        finally:
            self._api._encerrar()  # janela fechada: solta o microfone do teste

    def fechar(self) -> None:
        """Fecha a janela de verdade (sair da bandeja, atualizacao automatica)."""
        self._fechando = True
        try:
            self._window.destroy()
        except Exception:  # noqa: BLE001 - janela ja fechando nao e erro
            logger.debug("falha ao fechar a janela do orb", exc_info=True)

    @property
    def oculta(self) -> bool:
        """True enquanto a janela esta escondida na bandeja."""
        return self._oculta

    def definir_ao_fechar(self, ao_fechar: Callable[[], bool]) -> None:
        """Quem decide o clique no X: devolver False esconde na bandeja em vez de fechar."""
        self._ao_fechar = ao_fechar

    def _ao_clicar_x(self) -> bool:
        """Evento closing do pywebview: False cancela o fechamento (esconde na bandeja)."""
        if self._fechando or self._ao_fechar is None:
            return True
        try:
            return bool(self._ao_fechar())
        except Exception:  # noqa: BLE001 - na duvida, fecha como sempre fechou
            logger.warning("falha ao decidir o fechamento da janela", exc_info=True)
            return True

    def esconder(self) -> None:
        """Esconde a janela (fica na bandeja, de prontidao para as palmas)."""
        self._oculta = True
        try:
            self._window.hide()
        except Exception:  # noqa: BLE001
            logger.debug("falha ao esconder a janela do orb", exc_info=True)

    def mostrar(self) -> None:
        """Mostra a janela de novo, restaurada e na frente (palmas/bandeja).

        Se estava na pilula mini, expande antes: acordar o Jarvis mostra a
        janela inteira, nao o cantinho.
        """
        if self._mini:
            self.expandir()
        self._oculta = False
        try:
            self._window.show()
            self._window.restore()
        except Exception:  # noqa: BLE001
            logger.debug("falha ao mostrar a janela do orb", exc_info=True)

    # ------------------------------------------------------- modo mini (pilula)
    @property
    def mini(self) -> bool:
        """True enquanto a janela esta na pilula flutuante do canto."""
        return self._mini

    def _geometria_atual(self) -> tuple[int, int, int, int] | None:
        """(x, y, largura, altura) atuais, ou None se o backend nao souber."""
        try:
            x, y = int(self._window.x), int(self._window.y)
            largura, altura = int(self._window.width), int(self._window.height)
        except Exception:  # noqa: BLE001 - geometria e so um capricho
            logger.debug("sem geometria da janela do orb", exc_info=True)
            return None
        if largura <= 0 or altura <= 0:
            return None
        return x, y, largura, altura

    def _tela_da_janela(
        self, geometria: tuple[int, int, int, int] | None
    ) -> tuple[int, int, int, int] | None:
        """(x, y, largura, altura) da tela da janela (``webview.screens``).

        Escolhe a tela que contem o centro da janela; sem geometria ou sem
        acerto, a primeira tela valida. None se o backend nao listar telas.
        """
        try:
            telas = list(getattr(self._webview, "screens", None) or [])
        except Exception:  # noqa: BLE001
            logger.debug("sem lista de telas do pywebview", exc_info=True)
            return None
        validas: list[tuple[int, int, int, int]] = []
        for tela in telas:
            try:
                # Screen do pywebview tem x/y/width/height; tupla tambem serve.
                valores = [
                    getattr(tela, nome, None) for nome in ("x", "y", "width", "height")
                ]
                if any(valor is None for valor in valores):
                    valores = [tela[0], tela[1], tela[2], tela[3]]
                caixa = (
                    int(valores[0]),
                    int(valores[1]),
                    int(valores[2]),
                    int(valores[3]),
                )
            except Exception:  # noqa: BLE001 - tela estranha e ignorada
                continue
            if caixa[2] > 0 and caixa[3] > 0:
                validas.append(caixa)
        if not validas:
            return None
        if geometria is not None:
            centro_x = geometria[0] + geometria[2] // 2
            centro_y = geometria[1] + geometria[3] // 2
            for caixa in validas:
                if caixa[0] <= centro_x < caixa[0] + caixa[2] and (
                    caixa[1] <= centro_y < caixa[1] + caixa[3]
                ):
                    return caixa
        return validas[0]

    def _tentar(self, descricao: str, acao: Callable[[], Any]) -> bool:
        """Roda um passo do modo mini sem levantar (o SO pode recusar)."""
        try:
            acao()
        except Exception:  # noqa: BLE001 - on_top/move/resize variam por SO
            logger.debug("modo mini: nao consegui %s", descricao, exc_info=True)
            return False
        return True

    def minimizar_canto(self) -> bool:
        """Vira a barrinha flutuante (440x58) no topo da tela, centralizada.

        Sempre por cima (``on_top``), mostrando estado e nivel da voz na
        pagina (``body.mini``). Guarda tamanho/posicao para o ``expandir``
        restaurar. Devolve False so se o resize for recusado pelo backend
        (nesse caso a janela continua normal e a pagina desfaz o visual).
        """
        if self._mini:
            return True
        geometria = self._geometria_atual()
        if geometria is not None:
            x, y, largura, altura = geometria
            self._tamanho_normal = (max(largura, MIN_SIZE[0]), max(altura, MIN_SIZE[1]))
            self._pos_normal = (x, y)
        tela = self._tela_da_janela(geometria)
        if tela is not None:
            destino = (tela[0] + (tela[2] - MINI_SIZE[0]) // 2, tela[1] + MINI_MARGEM)
        elif geometria is not None:
            # Sem lista de telas: encosta na borda direita onde a janela ja esta.
            destino = (geometria[0] + geometria[2] - MINI_SIZE[0], geometria[1])
        else:
            destino = (MINI_MARGEM, MINI_MARGEM)
        janela = self._window
        self._tentar("ligar o sempre-por-cima", lambda: setattr(janela, "on_top", True))
        self._tentar("baixar o tamanho minimo", lambda: setattr(janela, "min_size", MINI_SIZE))
        encolheu = self._tentar(
            "encolher para a pilula", lambda: janela.resize(MINI_SIZE[0], MINI_SIZE[1])
        )
        if not encolheu:
            self._tentar("desligar o sempre-por-cima", lambda: setattr(janela, "on_top", False))
            return False
        self._tentar("mover para o canto", lambda: janela.move(destino[0], destino[1]))
        self._mini = True
        self._enqueue("window.jarvis.setMini(true)")
        return True

    def expandir(self) -> bool:
        """Volta da pilula para o tamanho/posicao de antes, sem ficar por cima."""
        if not self._mini:
            return True
        janela = self._window
        largura, altura = self._tamanho_normal
        self._tentar("restaurar o tamanho minimo", lambda: setattr(janela, "min_size", MIN_SIZE))
        cresceu = self._tentar("expandir a janela", lambda: janela.resize(largura, altura))
        if self._pos_normal is not None:
            pos = self._pos_normal
            self._tentar("voltar para a posicao", lambda: janela.move(pos[0], pos[1]))
        self._tentar("desligar o sempre-por-cima", lambda: setattr(janela, "on_top", False))
        if not cresceu:
            return False
        self._mini = False
        self._enqueue("window.jarvis.setMini(false)")
        return True

    def _on_loaded(self) -> None:
        self._ready.set()
        if self._mini:
            # Nasceu barrinha: encosta no topo, centralizada, e avisa a pagina.
            tela = self._tela_da_janela(None)
            if tela is not None:
                destino = (tela[0] + (tela[2] - MINI_SIZE[0]) // 2, tela[1] + MINI_MARGEM)
                janela = self._window
                self._tentar("mover barrinha pro topo", lambda: janela.move(destino[0], destino[1]))
            self._enqueue("window.jarvis.setMini(true)")
        self._enqueue(f"window.jarvis.setState({json.dumps(self._state)})")

    # ------------------------------------------------------------ AssistantObserver
    def on_state(self, state: State) -> None:
        """Muda a animacao do orb (em espera, ouvindo, pensando, falando, sem conexao)."""
        with self._lock:
            if state == self._state:
                return
            self._state = state
        self._enqueue(f"window.jarvis.setState({json.dumps(state)})")

    def on_level(self, level: float) -> None:
        """Atualiza o volume (0 a 1), com limite de frequencia para nao pesar."""
        now = time.monotonic()
        with self._lock:
            changed = abs(level - self._last_level) >= LEVEL_MIN_CHANGE or level == 0.0
            if not changed or (now - self._last_level_at < LEVEL_INTERVAL_S and level != 0.0):
                return
            self._last_level, self._last_level_at = level, now
            self._pending_level = f"window.jarvis.setLevel({level:.3f})"
        self._wake.set()

    def on_transcript(self, speaker: Speaker, text: str) -> None:
        """Mostra a ultima fala como legenda embaixo do orb."""
        self._enqueue(f"window.jarvis.addLine({json.dumps(speaker)}, {json.dumps(text)})")

    def on_tool(self, name: str, ok: bool) -> None:
        """Mostra a acao executada no log "Atividade" do HUD."""
        try:
            code = f"window.jarvis.addTool({json.dumps(str(name))}, {json.dumps(bool(ok))})"
        except Exception:  # noqa: BLE001 - nunca levanta para o assistente
            logger.debug("acao invalida para o orb: %r", name, exc_info=True)
            return
        self._enqueue(code)

    def on_latency(self, seconds: float) -> None:
        """Mostra o atraso ate a resposta (grafico e numero de latencia do HUD)."""
        try:
            value = float(seconds)
        except (TypeError, ValueError):
            return
        if not math.isfinite(value) or value < 0:
            return
        self._enqueue(f"window.jarvis.setLatency({json.dumps(round(value, 3))})")

    # ------------------------------------------------------------- configuracao
    def on_mic_teste(self, level: float) -> None:
        """Nivel do teste do microfone (0 a 1) para a barra da tela "Microfone"."""
        try:
            value = float(level)
        except (TypeError, ValueError):
            return
        if not math.isfinite(value):
            return
        value = max(0.0, min(1.0, value))
        with self._lock:
            self._pending_mic = f"window.jarvis.setMicTeste({value:.3f})"
        self._wake.set()

    def on_camera_previa(self, data_uri: str) -> None:
        """Previa da camera (data URI JPEG local) ou "" para esconder a previa."""
        uri = data_uri if isinstance(data_uri, str) else ""
        if uri and not uri.startswith("data:image/jpeg;base64,"):
            return  # so imagem local gerada no Python entra na pagina
        with self._lock:
            self._pending_previa = f"window.jarvis.setCameraPreview({json.dumps(uri)})"
        self._wake.set()

    def on_camera_estado(self, ativa: bool, mensagem: str = "") -> None:
        """Camera ligou/desligou/parou: atualiza o botao e avisa se houver mensagem."""
        codigo = (
            f"window.jarvis.setCameraState({json.dumps(bool(ativa))}, {json.dumps(str(mensagem))})"
        )
        self._enqueue(codigo)

    def on_vendo_tela(self, vendo: bool) -> None:
        """Visao de tela leve: selo "vendo sua tela" enquanto captura/entrega.

        Mesmo contrato do ``AssistantObserver``: o nucleo (``jarvis.tela`` via
        ``LiveAssistant``) chama ``on_vendo_tela(True)`` no instante da captura
        e ``on_vendo_tela(False)`` ao entregar/expirar o quadro. O selo aparece
        na janela normal e por cima da pilula do modo mini. O teto de 30s na
        pagina e so a rede de seguranca (validade do quadro): se o False nao
        chegar, o selo apaga sozinho em vez de ficar esquecido na tela.
        """
        segundos = 30.0 if vendo is True else 0.0
        self._enqueue(f"window.jarvis.mostrarVendoTela({json.dumps(segundos)})")

    def on_aviso_chave(self, message: str) -> None:
        """A chave do Google parou de funcionar: a janela mostra o aviso "Atualizar chave"."""
        self._enqueue(f"window.jarvis.avisoChave({json.dumps(str(message))})")

    def abrir_configuracao(self, aba: str | None = None) -> None:
        """Abre o painel da engrenagem (``aba`` em ``ABAS_CONFIG``; None = a primeira)."""
        if self._mini:
            self.expandir()  # a engrenagem nao cabe na pilula do canto
        if aba is not None and aba not in ABAS_CONFIG:
            aba = None
        argumento = json.dumps(aba) if aba is not None else ""
        self._enqueue(f"window.jarvis.abrirConfiguracao({argumento})")

    # ------------------------------------------------------------------ utilitario
    def _enqueue(self, code: str) -> None:
        """Agenda um comando para a janela (nao bloqueia quem chamou)."""
        self._commands.put(code)
        self._wake.set()

    def _dispatch_loop(self) -> None:
        """Thread que envia os comandos a janela: estados/legendas em ordem, volume mais recente."""
        # Ate a pagina carregar, os comandos ficam na fila (nao sao descartados): o aviso de
        # chave recusada pode chegar antes de o WebView2 terminar de carregar a pagina.
        self._ready.wait()
        while True:
            self._wake.wait()
            self._wake.clear()
            while not self._commands.empty():
                self._run_js(self._commands.get_nowait())
            with self._lock:
                level, self._pending_level = self._pending_level, None
                mic, self._pending_mic = self._pending_mic, None
                previa, self._pending_previa = self._pending_previa, None
            if level is not None:
                self._run_js(level)
            if mic is not None:
                self._run_js(mic)
            if previa is not None:
                self._run_js(previa)

    def _run_js(self, code: str) -> None:
        """Executa JavaScript na janela; ignora erros (janela fechando, ainda carregando)."""
        if not self._ready.is_set():
            return
        try:
            self._window.evaluate_js(code)
        except Exception:  # noqa: BLE001 - a interface nunca pode derrubar o assistente
            logger.debug("falha ao atualizar o orb", exc_info=True)
