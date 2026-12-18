"""Janela do orb: mostra o Vértice com um dos visuais animados, reagindo ao estado e a voz.

Usa o ``pywebview`` (no Windows, o WebView2 do Edge, que ja vem no Windows 10/11).
O ``pywebview`` so e importado quando a janela e criada, para que testes e o modo
terminal funcionem sem ele.

O pywebview recebe o HTML como texto (sem arquivos relativos), entao ``montar_html()``
injeta no ``orb.html`` a configuracao inicial (``window.JARVIS_CONFIG``) e o codigo de cada
visual de ``ui/visuais/*.js``.
"""

from __future__ import annotations

import html
import os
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
from jarvis.config import pasta_pacote, pasta_usuario
from jarvis.errors import ConfigError
from jarvis.ui import preferencias
from jarvis.ui.api_config import ApiJs, estado_config, ponte_js

if TYPE_CHECKING:
    from jarvis.config import Settings

logger = logging.getLogger(__name__)

UI_DIR = pasta_pacote() / "ui"  # congelado: sys._MEIPASS/jarvis/ui
ORB_HTML = UI_DIR / "orb.html"
VISUAIS_DIR = UI_DIR / "visuais"
ICON_FILE = UI_DIR / "vertice.ico"

WINDOW_SIZE = (1280, 760)
MIN_SIZE = (900, 600)  # tamanho minimo do modo normal (restaurado ao expandir)
# Tres modos de janela (estilo Kobi):
# - "mini": a pilula flutuante (480x76, ilha no topo), sempre por cima, onde deixar;
# - "painel": o hover/clicar na barrinha abre SO este painelzinho ancorado nela
#   (460x540, quase a largura da pilula, rolagem interna), na MESMA tela dela;
# - "normal": a janela grande, so quando a pessoa pede de verdade (desmarcar a
#   barrinha nas configuracoes, Ctrl+B, palmas/bandeja, engrenagem).
# A janela nasce com min_size=MINI_SIZE porque o minimo nativo (WinForms/GTK)
# travaria o resize para a pilula se fosse 900x600; o tamanho normal volta
# ao expandir (as transicoes tambem alternam o atributo min_size, que alguns
# backends leem na hora).
MINI_SIZE = (480, 76)  # pilula grande o bastante p/ estado + transcricao
PAINEL_SIZE = (460, 540)  # painel do hover: contido, nunca a tela gigante
MINI_MARGEM = 16  # respiro ate a borda da tela, em pixels logicos
MODOS_JANELA: tuple[str, ...] = ("mini", "painel", "normal")

# Caixa (x, y, largura, altura) em pixels LOGICOS do pywebview: e o mesmo
# espaco de webview.screens, window.x/y e move/resize. Monitor a esquerda ou
# acima do principal tem x/y negativos, e o zoom (DPI) ja esta embutido nesse
# espaco logico -- por isso nada aqui multiplica por fator de escala: fazer
# isso deslocaria a janela justamente nas telas com zoom de 125%/150%.
Caixa = tuple[int, int, int, int]


def _prender_na_tela(
    tela: Caixa, posicao: tuple[int, int], tamanho: tuple[int, int], margem: int = 0
) -> tuple[int, int]:
    """Prende ``posicao`` para a janela caber inteira dentro de ``tela``."""
    x = min(max(posicao[0], tela[0] + margem), tela[0] + tela[2] - tamanho[0] - margem)
    y = min(max(posicao[1], tela[1] + margem), tela[1] + tela[3] - tamanho[1] - margem)
    # Tela menor que a janela+margens: encosta no canto da tela (o SO decide o resto).
    return max(x, tela[0]), max(y, tela[1])


def tela_principal(telas: list[Caixa]) -> Caixa | None:
    """A tela principal: a que contem a origem (0, 0), nao a primeira da lista.

    A ordem de ``webview.screens`` nao e garantida (no Windows ela segue a
    enumeracao dos monitores, e o secundario pode vir primeiro -- era assim
    que a barrinha nascia no monitor errado). O monitor principal e, por
    definicao do sistema de coordenadas virtual, o que contem o (0, 0).
    Sem nenhuma contendo a origem, cai para a primeira valida.
    """
    for tela in telas:
        if tela[0] <= 0 < tela[0] + tela[2] and tela[1] <= 0 < tela[1] + tela[3]:
            return tela
    return telas[0] if telas else None


def tela_da_caixa(telas: list[Caixa], caixa: Caixa) -> Caixa | None:
    """A tela com a maior area de sobreposicao com ``caixa`` (None se nenhuma).

    Maior sobreposicao (e nao o centro) porque a barrinha arrastada pode
    ficar atravessada entre dois monitores: vale a tela onde ela mais esta.
    """
    melhor: Caixa | None = None
    maior_area = 0
    for tela in telas:
        largura = min(caixa[0] + caixa[2], tela[0] + tela[2]) - max(caixa[0], tela[0])
        altura = min(caixa[1] + caixa[3], tela[1] + tela[3]) - max(caixa[1], tela[1])
        if largura > 0 and altura > 0 and largura * altura > maior_area:
            melhor, maior_area = tela, largura * altura
    return melhor


def _topo_centralizado(tela: Caixa, tamanho: tuple[int, int]) -> tuple[int, int]:
    """Posicao padrao da barrinha: topo da tela, centralizada, com respiro."""
    return _prender_na_tela(
        tela, (tela[0] + (tela[2] - tamanho[0]) // 2, tela[1] + MINI_MARGEM), tamanho
    )


def ancorar_painel(
    tela: Caixa,
    ancora: Caixa,
    tamanho: tuple[int, int] = PAINEL_SIZE,
    margem: int = MINI_MARGEM,
) -> tuple[tuple[int, int], bool]:
    """Onde o painel do hover abre a partir da barrinha, na tela dela.

    Centralizado na barrinha na horizontal (preso dentro da tela) e crescendo
    para baixo a partir do topo dela; se ela estiver perto da borda de baixo
    e nao couber, cresce para cima, com a base alinhada na base da barrinha.
    Devolve ``(posicao, cresceu_para_cima)``.
    """
    centro_x = ancora[0] + ancora[2] // 2
    x = centro_x - tamanho[0] // 2
    if ancora[1] + tamanho[1] <= tela[1] + tela[3] - margem:
        posicao, para_cima = (x, ancora[1]), False
    elif ancora[1] + ancora[3] - tamanho[1] >= tela[1] + margem:
        posicao, para_cima = (x, ancora[1] + ancora[3] - tamanho[1]), True
    else:  # tela baixa demais para os dois jeitos: prende dentro dela
        posicao, para_cima = (x, ancora[1]), False
    return _prender_na_tela(tela, posicao, tamanho, margem), para_cima


def posicao_barrinha_restaurada(
    salva: dict[str, Any] | None,
    telas: list[Caixa],
    tamanho: tuple[int, int] = MINI_SIZE,
) -> tuple[int, int] | None:
    """Onde a barrinha nasce: onde foi deixada, ou no topo da tela principal.

    Com posicao salva: se o monitor salvo ainda existe (mesma caixa), volta
    para o ponto salvo preso dentro dele; se o ponto ainda cai numa tela que
    existe (ex.: resolucao mudou), fica nela; se o monitor sumiu, nasce no
    topo centralizado da tela PRINCIPAL (nunca num lugar que nao existe).
    Sem posicao salva: topo centralizado da principal. Sem lista de telas,
    devolve o ponto salvo (ou None: o sistema posiciona).
    """
    if not telas:
        return (salva["x"], salva["y"]) if salva else None
    principal = tela_principal(telas)
    assert principal is not None  # telas nao vazia
    if salva:
        ponto = (salva["x"], salva["y"])
        tela_salva = salva.get("tela")
        if tela_salva:
            caixa_salva = (
                tela_salva["x"],
                tela_salva["y"],
                tela_salva["largura"],
                tela_salva["altura"],
            )
            if caixa_salva in telas:
                return _prender_na_tela(caixa_salva, ponto, tamanho)
        tela_do_ponto = tela_da_caixa(telas, (ponto[0], ponto[1], tamanho[0], tamanho[1]))
        if tela_do_ponto is not None:
            return _prender_na_tela(tela_do_ponto, ponto, tamanho)
    return _topo_centralizado(principal, tamanho)
BACKGROUND = "#F4F1EA"
LEVEL_INTERVAL_S = 1 / 15  # volume no maximo 15x/s (PC fraco: evaluate_js e caro)
COMANDOS_FILA_MAX = 1000  # teto da fila de JS: janela travada nao enche a RAM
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
        settings: configuracoes do Vértice; None usa so a preferencia salva e ``info`` vazio.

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
        "barrinha_tempos": preferencias.tempos_barrinha(),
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
    # 1.0.0: interface simples, sem visuais animados (eram a tela preta/branca
    # em PC com/sem placa de video). O marcador some sem injetar script algum.
    pagina = pagina.replace(MARCADOR_VISUAIS, "", 1)
    return pagina


class OrbWindow:
    """Janela do orb (barrinha/painel/janela grande). Implementa o ``AssistantObserver``.

    Todos os metodos ``on_*`` podem ser chamados de qualquer thread, nunca levantam e
    nunca bloqueiam: eles so enfileiram o comando. Uma thread propria envia o JavaScript
    para a janela. Assim a animacao nunca atrasa o audio (o ``evaluate_js`` espera a
    janela responder, e isso nao pode acontecer no loop de voz).
    Se a janela ainda nao carregou, o ultimo estado fica guardado e e aplicado depois.
    """

    def __init__(
        self,
        settings: Settings | None = None,
        title: str = "Vértice",
        api: ApiJs | None = None,
        escondida: bool = False,
    ) -> None:
        # WebView2 em modo software: com/sem placa de video, pouca ou muita
        # RAM, a janela pinta igual (GPU era a tela preta). Nao sobrescreve
        # uma escolha explicita da pessoa no ambiente.
        os.environ.setdefault(
            "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS",
            "--disable-gpu --disable-gpu-compositing",
        )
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
        self._commands: queue.Queue[str] = queue.Queue(maxsize=COMANDOS_FILA_MAX)
        self._pending_level: str | None = None  # volume: so o mais recente importa
        self._pending_mic: str | None = None  # teste do microfone: so o mais recente importa
        self._pending_previa: str | None = None  # previa da camera: so a mais recente importa
        self._api = api if api is not None else ApiJs()
        self._api._ligar(janela=self)
        # Estilo Kobi: por padrao JA nasce barrinha (hover abre o painelzinho).
        # So nasce grande na primeira configuracao ou se a pessoa desligou o modo.
        nasce_mini = bool(
            not escondida
            and settings is not None
            and settings.has_api_key
            and preferencias.barrinha_ligada()
        )
        self._modo = "mini" if nasce_mini else "normal"
        self._tamanho_normal: tuple[int, int] = WINDOW_SIZE
        self._pos_normal: tuple[int, int] | None = None
        self._pos_barrinha: tuple[int, int] | None = None  # ancora: onde a barrinha mora
        self._pos_painel: tuple[int, int] | None = None  # onde o painel abriu (detecta arrasto)
        self._painel_para_cima = False
        self._suprimir_moved_ate = 0.0  # ignora o "moved" dos nossos proprios move/resize
        self._timer_persistir: threading.Timer | None = None
        self._oculta = escondida
        self._fechando = False  # fechar de verdade (sair/atualizar): o X nao esconde
        self._ao_fechar: Callable[[], bool] | None = None  # prontidao decide o X
        self._wake = threading.Event()
        # Nasce ja na tela certa: onde a barrinha foi deixada (se aquele monitor
        # ainda existe) ou na tela principal -- nunca na primeira da lista de
        # telas, que pode ser o monitor secundario. Sem lista de telas ainda,
        # o _on_loaded corrige assim que a janela carregar.
        salva = preferencias.posicao_barrinha_inicial()
        telas = self._telas()
        if nasce_mini:
            destino = posicao_barrinha_restaurada(salva, telas)
            self._pos_barrinha = destino
        else:
            if salva:
                self._pos_barrinha = (salva["x"], salva["y"])
            tela = None
            if salva and telas:
                tela = tela_da_caixa(
                    telas, (salva["x"], salva["y"], MINI_SIZE[0], MINI_SIZE[1])
                )
            tela = tela or tela_principal(telas)
            destino = (
                _prender_na_tela(
                    tela,
                    (
                        tela[0] + (tela[2] - WINDOW_SIZE[0]) // 2,
                        tela[1] + (tela[3] - WINDOW_SIZE[1]) // 2,
                    ),
                    WINDOW_SIZE,
                )
                if tela is not None
                else None
            )
            self._pos_normal = destino
        self._posicionado = destino is not None
        threading.Thread(target=self._dispatch_loop, name="orb-js", daemon=True).start()
        posicao: dict[str, int] = {"x": destino[0], "y": destino[1]} if destino else {}
        self._window: Any = webview.create_window(
            title,
            html=montar_html(montar_config(settings)),
            js_api=ponte_js(self._api),
            width=MINI_SIZE[0] if nasce_mini else WINDOW_SIZE[0],
            height=MINI_SIZE[1] if nasce_mini else WINDOW_SIZE[1],
            on_top=nasce_mini,
            min_size=MINI_SIZE,  # senao o SO nao deixa encolher para a pilula
            background_color=BACKGROUND,
            hidden=escondida,
            **posicao,
        )
        self._window.events.loaded += self._on_loaded
        self._window.events.closing += self._ao_clicar_x
        # Arrastar a barrinha (ou a janela grande) atualiza a ancora guardada.
        # Nem todo backend tem o evento: sem ele, a posicao ao vivo e lida na
        # hora do hover/minimizar, entao nada quebra.
        try:
            self._window.events.moved += self._ao_mover_janela
        except Exception:  # noqa: BLE001 - evento opcional do backend
            logger.debug("backend sem evento moved; ancora lida ao vivo", exc_info=True)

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
            # Pasta nova do WebView2 na 1.0.0: cache/perfil antigo corrompido
            # nao pode trazer a tela vazia de volta.
            try:
                pasta_web = pasta_usuario() / "webview-1.0.0"
                pasta_web.mkdir(parents=True, exist_ok=True)
                self._webview.start(
                    thread.start, icon=icon, storage_path=str(pasta_web)
                )
            except TypeError:
                self._webview.start(thread.start, icon=icon)
        finally:
            self._api._encerrar()  # janela fechada: solta o microfone do teste

    def fechar(self) -> None:
        """Fecha a janela de verdade (sair da bandeja, atualizacao automatica)."""
        self._guardar_posicao_barrinha_ao_vivo()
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
        self._guardar_posicao_barrinha_ao_vivo()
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

        Acordar o Vértice e pedido explicito: mostra a janela inteira (na tela
        da barrinha), nao o cantinho nem o painelzinho.
        """
        if self._modo != "normal":
            self.expandir()
        self._oculta = False
        try:
            self._window.show()
            self._window.restore()
        except Exception:  # noqa: BLE001
            logger.debug("falha ao mostrar a janela do orb", exc_info=True)

    # ------------------------------------------- modos: barrinha/painel/grande
    @property
    def modo(self) -> str:
        """Modo atual da janela: "mini" (barrinha), "painel" (hover) ou "normal"."""
        return self._modo

    @property
    def mini(self) -> bool:
        """True enquanto a janela esta na barrinha flutuante."""
        return self._modo == "mini"

    @property
    def painel(self) -> bool:
        """True enquanto o painelzinho do hover esta aberto."""
        return self._modo == "painel"

    def _geometria_atual(self) -> Caixa | None:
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

    def _telas(self) -> list[Caixa]:
        """Caixas dos monitores (``webview.screens``), so as validas."""
        try:
            telas = list(getattr(self._webview, "screens", None) or [])
        except Exception:  # noqa: BLE001
            logger.debug("sem lista de telas do pywebview", exc_info=True)
            return []
        validas: list[Caixa] = []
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
            if caixa[2] > 0 and caixa[3] > 0 and caixa not in validas:
                validas.append(caixa)
        return validas

    def _tela_da_janela(self, geometria: Caixa | None) -> Caixa | None:
        """A tela da janela; sem geometria/acerto, a PRINCIPAL (nunca a 1a da lista)."""
        telas = self._telas()
        if geometria is not None:
            tela = tela_da_caixa(telas, geometria)
            if tela is not None:
                return tela
        return tela_principal(telas)

    def _tentar(self, descricao: str, acao: Callable[[], Any]) -> bool:
        """Roda um passo de transicao sem levantar (o SO pode recusar)."""
        try:
            acao()
        except Exception:  # noqa: BLE001 - on_top/move/resize variam por SO
            logger.debug("janela: nao consegui %s", descricao, exc_info=True)
            return False
        return True

    def _mexer_janela(self) -> None:
        """Marca que os proximos eventos "moved" sao nossos, nao arrasto da pessoa."""
        self._suprimir_moved_ate = time.monotonic() + 0.4

    def _avisar_modo(self) -> None:
        self._enqueue(f"window.jarvis.setModoJanela({json.dumps(self._modo)})")
        # Compatibilidade: a pagina antiga (e testes) ouvem setMini.
        self._enqueue(f"window.jarvis.setMini({json.dumps(self._modo == 'mini')})")

    def _persistir_posicao_barrinha(self) -> None:
        """Grava ancora + monitor nas preferencias (para a proxima abertura)."""
        if self._pos_barrinha is None:
            return
        x, y = self._pos_barrinha
        tela = tela_da_caixa(self._telas(), (x, y, MINI_SIZE[0], MINI_SIZE[1]))
        preferencias.salvar_posicao_barrinha(x, y, tela)

    def _guardar_posicao_barrinha_ao_vivo(self) -> None:
        """Se esta na barrinha, guarda onde ela esta AGORA (fechar/esconder)."""
        if self._modo != "mini":
            return
        geometria = self._geometria_atual()
        if geometria is not None:
            self._pos_barrinha = (geometria[0], geometria[1])
        self._persistir_posicao_barrinha()

    def _ao_mover_janela(self, *args: Any) -> None:
        """Evento moved: arrastou a barrinha/janela grande, lembra onde ficou.

        Na barrinha, atualiza a ancora e grava nas preferencias com um pequeno
        atraso (arrastar gera dezenas de eventos; grava so quando parar).
        Na janela grande, lembra a posicao para o proximo expandir/minimizar.
        Os movimentos que nos mesmos fazemos sao ignorados (janela de 0,4 s).
        """
        if time.monotonic() < self._suprimir_moved_ate:
            return
        posicao: tuple[int, int] | None = None
        if len(args) >= 2:
            try:
                posicao = (int(args[0]), int(args[1]))
            except (TypeError, ValueError):
                posicao = None
        if posicao is None:
            geometria = self._geometria_atual()
            posicao = (geometria[0], geometria[1]) if geometria is not None else None
        if posicao is None:
            return
        if self._modo == "mini":
            self._pos_barrinha = posicao
            if self._timer_persistir is not None:
                self._timer_persistir.cancel()
            timer = threading.Timer(0.6, self._persistir_posicao_barrinha)
            timer.daemon = True
            self._timer_persistir = timer
            timer.start()
        elif self._modo == "normal":
            self._pos_normal = posicao

    def abrir_painel(self) -> bool:
        """Hover/clique na barrinha: abre o painelzinho ancorado nela, mesma tela.

        NUNCA a janela gigante: 460x540 crescendo a partir da barrinha (para
        baixo, ou para cima se ela estiver perto da borda de baixo), preso
        dentro do monitor onde a barrinha esta agora -- mesmo que ela tenha
        acabado de ser arrastada para outro monitor. A ancora e lida ao vivo
        da geometria, entao funciona mesmo se o evento de arrasto nao vier.
        """
        if self._modo != "mini":
            return True  # painel ja aberto, ou janela grande pedida: nao encolhe
        geometria = self._geometria_atual()
        ancora = (geometria[0], geometria[1]) if geometria is not None else self._pos_barrinha
        telas = self._telas()
        tela = None
        if ancora is not None:
            tela = tela_da_caixa(telas, (ancora[0], ancora[1], MINI_SIZE[0], MINI_SIZE[1]))
        tela = tela or tela_principal(telas)
        if ancora is None:
            ancora = _topo_centralizado(tela, MINI_SIZE) if tela else (MINI_MARGEM, MINI_MARGEM)
        if tela is not None:
            destino, para_cima = ancorar_painel(
                tela, (ancora[0], ancora[1], MINI_SIZE[0], MINI_SIZE[1])
            )
        else:
            destino, para_cima = ancora, False
        janela = self._window
        self._mexer_janela()
        self._tentar("ligar o sempre-por-cima", lambda: setattr(janela, "on_top", True))
        self._tentar("baixar o tamanho minimo", lambda: setattr(janela, "min_size", MINI_SIZE))
        # Move antes de crescer: o painel nunca vaza para o monitor vizinho.
        self._tentar("ancorar o painel na barrinha", lambda: janela.move(destino[0], destino[1]))
        cresceu = self._tentar(
            "abrir o painelzinho", lambda: janela.resize(PAINEL_SIZE[0], PAINEL_SIZE[1])
        )
        if not cresceu:
            self._tentar("voltar para a barrinha", lambda: janela.move(ancora[0], ancora[1]))
            return False
        self._modo = "painel"
        self._pos_barrinha = ancora
        self._pos_painel = destino
        self._painel_para_cima = para_cima
        self._persistir_posicao_barrinha()
        self._avisar_modo()
        return True

    def minimizar_canto(self) -> bool:
        """Volta para a pilula (480x76), sempre por cima, onde ela mora.

        Do painel (tirar o mouse): recolhe para a ancora exata de onde o
        hover abriu -- ou, se a pessoa arrastou o painel, para onde o painel
        foi deixado. Da janela grande: volta para a ancora lembrada (se o
        monitor dela ainda existe) ou para o topo centralizado da tela atual.
        Devolve False so se o resize for recusado pelo backend.
        """
        if self._modo == "mini":
            return True
        geometria = self._geometria_atual()
        telas = self._telas()
        if self._modo == "normal" and geometria is not None:
            x, y, largura, altura = geometria
            self._tamanho_normal = (max(largura, MIN_SIZE[0]), max(altura, MIN_SIZE[1]))
            self._pos_normal = (x, y)
        ancora: tuple[int, int] | None = None
        if (
            self._modo == "painel"
            and geometria is not None
            and self._pos_painel is not None
            and (geometria[0], geometria[1]) != self._pos_painel
        ):
            # Arrastou o painel: a barrinha recolhe onde o painel ficou.
            tela = tela_da_caixa(telas, geometria) or tela_principal(telas)
            ancora = (
                geometria[0] + geometria[2] // 2 - MINI_SIZE[0] // 2,
                geometria[1] + geometria[3] - MINI_SIZE[1]
                if self._painel_para_cima
                else geometria[1],
            )
            if tela is not None:
                ancora = _prender_na_tela(tela, ancora, MINI_SIZE)
        elif self._pos_barrinha is not None:
            tela = tela_da_caixa(
                telas,
                (self._pos_barrinha[0], self._pos_barrinha[1], MINI_SIZE[0], MINI_SIZE[1]),
            )
            if tela is not None or not telas:
                ancora = (
                    _prender_na_tela(tela, self._pos_barrinha, MINI_SIZE)
                    if tela is not None
                    else self._pos_barrinha
                )
        if ancora is None:
            tela = self._tela_da_janela(geometria)
            if tela is not None:
                ancora = _topo_centralizado(tela, MINI_SIZE)
            elif geometria is not None:
                # Sem lista de telas: encosta na borda direita onde a janela ja esta.
                ancora = (geometria[0] + geometria[2] - MINI_SIZE[0], geometria[1])
            else:
                ancora = (MINI_MARGEM, MINI_MARGEM)
        janela = self._window
        self._mexer_janela()
        self._tentar("ligar o sempre-por-cima", lambda: setattr(janela, "on_top", True))
        self._tentar("baixar o tamanho minimo", lambda: setattr(janela, "min_size", MINI_SIZE))
        encolheu = self._tentar(
            "encolher para a barrinha", lambda: janela.resize(MINI_SIZE[0], MINI_SIZE[1])
        )
        if not encolheu:
            if self._modo == "normal":
                self._tentar(
                    "desligar o sempre-por-cima", lambda: setattr(janela, "on_top", False)
                )
            return False
        self._tentar("mover para a ancora", lambda: janela.move(ancora[0], ancora[1]))
        self._modo = "mini"
        self._pos_barrinha = ancora
        self._pos_painel = None
        self._persistir_posicao_barrinha()
        self._avisar_modo()
        return True

    def expandir(self) -> bool:
        """Janela grande, so a pedido explicito, na tela da barrinha/painel.

        Restaura tamanho/posicao da janela grande apenas se ela morava na
        MESMA tela onde a barrinha esta agora; se a barrinha foi arrastada
        para outro monitor, a janela grande abre centralizada nesse monitor
        (nunca volta sozinha para o monitor antigo).
        """
        if self._modo == "normal":
            return True
        geometria = self._geometria_atual()
        if self._modo == "mini" and geometria is not None:
            self._pos_barrinha = (geometria[0], geometria[1])
        telas = self._telas()
        tela = tela_da_caixa(telas, geometria) if geometria is not None else None
        if tela is None and self._pos_barrinha is not None:
            tela = tela_da_caixa(
                telas,
                (self._pos_barrinha[0], self._pos_barrinha[1], MINI_SIZE[0], MINI_SIZE[1]),
            )
        tela = tela or tela_principal(telas)
        largura, altura = self._tamanho_normal
        if tela is not None:
            largura = min(largura, max(MIN_SIZE[0], tela[2] - 2 * MINI_MARGEM))
            altura = min(altura, max(MIN_SIZE[1], tela[3] - 2 * MINI_MARGEM))
        tamanho = (largura, altura)
        destino: tuple[int, int] | None = None
        if tela is not None and self._pos_normal is not None:
            caixa_normal = (self._pos_normal[0], self._pos_normal[1], largura, altura)
            if tela_da_caixa(telas, caixa_normal) == tela:
                destino = _prender_na_tela(tela, self._pos_normal, tamanho)
        if destino is None and tela is not None:
            destino = _prender_na_tela(
                tela,
                (tela[0] + (tela[2] - largura) // 2, tela[1] + (tela[3] - altura) // 2),
                tamanho,
            )
        if destino is None:
            destino = self._pos_normal or (
                (geometria[0], geometria[1])
                if geometria is not None
                else (MINI_MARGEM, MINI_MARGEM)
            )
        janela = self._window
        self._mexer_janela()
        self._tentar("restaurar o tamanho minimo", lambda: setattr(janela, "min_size", MIN_SIZE))
        self._tentar("mover para a tela da barrinha", lambda: janela.move(destino[0], destino[1]))
        cresceu = self._tentar("expandir a janela", lambda: janela.resize(largura, altura))
        if not cresceu:
            self._tentar("baixar o tamanho minimo", lambda: setattr(janela, "min_size", MINI_SIZE))
            return False
        self._tentar("desligar o sempre-por-cima", lambda: setattr(janela, "on_top", False))
        self._modo = "normal"
        self._pos_normal = destino
        self._pos_painel = None
        self._persistir_posicao_barrinha()
        self._avisar_modo()
        return True

    def _on_loaded(self) -> None:
        self._ready.set()
        if self._modo == "mini":
            # Confirma a ancora: onde foi deixada (monitor ainda existe) ou
            # topo da tela principal. So move se ainda nao estiver la.
            destino = posicao_barrinha_restaurada(
                preferencias.posicao_barrinha_inicial(), self._telas()
            )
            geometria = self._geometria_atual()
            if destino is not None and (
                geometria is None or (geometria[0], geometria[1]) != destino
            ):
                janela = self._window
                self._mexer_janela()
                self._tentar(
                    "mover barrinha para a ancora", lambda: janela.move(destino[0], destino[1])
                )
                self._pos_barrinha = destino
        elif not self._posicionado:
            # A lista de telas so apareceu agora: centraliza na principal
            # (ou na tela onde a barrinha mora), nao no monitor que o SO quis.
            tela = None
            if self._pos_barrinha is not None:
                tela = tela_da_caixa(
                    self._telas(),
                    (self._pos_barrinha[0], self._pos_barrinha[1], MINI_SIZE[0], MINI_SIZE[1]),
                )
            tela = tela or tela_principal(self._telas())
            if tela is not None:
                destino = _prender_na_tela(
                    tela,
                    (
                        tela[0] + (tela[2] - WINDOW_SIZE[0]) // 2,
                        tela[1] + (tela[3] - WINDOW_SIZE[1]) // 2,
                    ),
                    WINDOW_SIZE,
                )
                janela = self._window
                self._mexer_janela()
                self._tentar(
                    "centralizar na tela principal",
                    lambda: janela.move(destino[0], destino[1]),
                )
                self._pos_normal = destino
                self._posicionado = True
        self._avisar_modo()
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

    def on_tool_inicio(self, name: str) -> None:
        """Pilula mostra "executando" enquanto a acao roda (sem polling)."""
        self._enqueue(f"window.jarvis.toolInicio({json.dumps(str(name))})")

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
        if self._modo != "normal":
            self.expandir()  # engrenagem e pedido explicito: janela grande, mesma tela
        if aba is not None and aba not in ABAS_CONFIG:
            aba = None
        argumento = json.dumps(aba) if aba is not None else ""
        self._enqueue(f"window.jarvis.abrirConfiguracao({argumento})")

    # ------------------------------------------------------------------ utilitario
    def _enqueue(self, code: str) -> None:
        """Agenda um comando para a janela (nao bloqueia quem chamou).

        Fila com teto: se a janela travar e os comandos acumularem, o mais
        velho cai fora em vez de a memoria crescer sem parar.
        """
        try:
            self._commands.put_nowait(code)
        except queue.Full:
            try:
                self._commands.get_nowait()
            except queue.Empty:
                pass
            try:
                self._commands.put_nowait(code)
            except queue.Full:
                pass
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
