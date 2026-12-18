"""Janela NATIVA do Vértice (tkinter) — sem WebView2, sem navegador embutido.

1.0.2: visual bonitão escuro verde, orbe/pessoinha em canvas nativo leve.
1.0.1: no PC do Theo o WebView2 não pintava conteúdo nenhum (barrinha branca,
maximizar branco total, voz funcionando). A interface agora é desenhada pelo
próprio Windows (tkinter/ttk, que já vem no Python oficial): não depende de
placa de vídeo, GPU, cache de navegador nem WebKit. Backend, voz e as ~250
funções são os mesmos — esta janela só fala com a mesma ``ApiJs`` e recebe os
mesmos avisos ``on_*`` que a janela web recebia.

Todas as chamadas de outras threads (voz, bandeja, controlador) só enfileiram;
quem mexe nos widgets é a thread principal, no ``after`` de 50 ms.
"""

from __future__ import annotations

import logging
import queue
import threading
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from jarvis import __version__, atualizacao
from jarvis.ui import preferencias
from jarvis.ui.api_config import ApiJs

if TYPE_CHECKING:
    from jarvis.assistants.observer import Speaker, State
    from jarvis.config import Settings

logger = logging.getLogger(__name__)

MINI_SIZE = (480, 76)
PAINEL_SIZE = (460, 560)
WINDOW_SIZE = (980, 680)
FUNDO = "#06120B"
CARTAO = "#0C2115"
CARTAO2 = "#102C1B"
TINTA = "#EDF8F0"
VERDE = "#22C55E"
VERDE_ESCURO = "#15803D"
VERDE_CLARO = "#123B24"
LARANJA = "#FF8A3D"
CINZA = "#A7C4B0"
BORDA = "#1F5C36"

ESTADOS = {
    "idle": "Em espera",
    "listening": "Ouvindo você",
    "thinking": "Pensando",
    "speaking": "Falando",
    "offline": "Sem conexão",
    "error": "Algo deu errado",
}


class NativeWindow:
    """Janela nativa (barrinha/painel/grande). Implementa o ``AssistantObserver``."""

    def __init__(
        self,
        settings: Settings | None = None,
        title: str = "Vértice",
        api: ApiJs | None = None,
        escondida: bool = False,
    ) -> None:
        import tkinter as tk
        from tkinter import ttk

        self._tk = tk
        self._settings = settings
        self._api = api if api is not None else ApiJs()
        self._api._ligar(janela=self)
        self._fila: queue.Queue[tuple[str, tuple[Any, ...]]] = queue.Queue(maxsize=2000)
        self._oculta = escondida
        self._fechando = False
        self._ao_fechar: Callable[[], bool] | None = None
        self._estado: State = "idle"
        self._mutado = False
        self._camera_ligada = False
        nasce_mini = bool(
            not escondida
            and settings is not None
            and settings.has_api_key
            and preferencias.barrinha_ligada()
        )
        self._modo = "mini" if nasce_mini else "normal"

        root = tk.Tk()
        self._root = root
        root.title(title)
        root.configure(bg=FUNDO)
        try:
            from jarvis.ui.orb_window import ICON_FILE

            if ICON_FILE.exists():
                root.iconbitmap(str(ICON_FILE))
        except Exception:  # noqa: BLE001 - ícone é capricho, nunca impede abrir
            logger.debug("sem ícone na janela nativa", exc_info=True)
        estilo = ttk.Style(root)
        try:
            estilo.theme_use("clam")
        except Exception:  # noqa: BLE001
            pass
        estilo.configure("TButton", font=("Segoe UI", 10, "bold"), padding=(12, 7),
                         background=CARTAO2, foreground=TINTA, bordercolor=BORDA, focusthickness=0)
        estilo.map("TButton", background=[("active", VERDE_CLARO)], foreground=[("active", "#FFFFFF")])
        estilo.configure("Verde.TButton", background=VERDE_ESCURO, foreground="#FFFFFF", bordercolor=VERDE)
        estilo.map("Verde.TButton", background=[("active", VERDE)])
        estilo.configure("TLabel", background=FUNDO, foreground=TINTA, font=("Segoe UI", 10))
        estilo.configure("Cartao.TLabel", background=CARTAO)
        estilo.configure("TCheckbutton", background=CARTAO, foreground=TINTA, indicatorbackground=CARTAO2, indicatorforeground=VERDE)
        estilo.map("TCheckbutton", background=[("active", CARTAO)])
        estilo.configure("TRadiobutton", background=CARTAO, foreground=TINTA, indicatorbackground=CARTAO2, indicatorforeground=VERDE)
        estilo.map("TRadiobutton", background=[("active", CARTAO)])
        estilo.configure("TEntry", fieldbackground="#081A10", foreground=TINTA, insertcolor=VERDE, bordercolor=BORDA, padding=7)
        estilo.configure("TNotebook", background=FUNDO, bordercolor=BORDA, tabmargins=(2, 6, 2, 0))
        estilo.configure("TNotebook.Tab", background="#0A1F13", foreground=CINZA, font=("Segoe UI", 10, "bold"), padding=(14, 8), bordercolor=BORDA)
        estilo.map("TNotebook.Tab", background=[("selected", VERDE_ESCURO)], foreground=[("selected", "#FFFFFF")])
        estilo.configure("Horizontal.TProgressbar", background=VERDE, troughcolor="#0A1F13", bordercolor=BORDA, thickness=8)
        self._fase = 0

        self._montar_barrinha()
        self._montar_app()
        self._aplicar_modo(inicial=True)
        if escondida:
            root.withdraw()
        root.protocol("WM_DELETE_WINDOW", self._ao_clicar_x)
        root.bind("<Control-b>", lambda _e: self._alternar_barrinha())
        root.bind("<Control-m>", lambda _e: self._alternar_mudo())
        root.after(50, self._bombear)
        root.after(120, self._animar)

    # ------------------------------------------------------------------ montagem
    def _montar_barrinha(self) -> None:
        tk, ttk = self._tk, self._tk.ttk
        barra = tk.Frame(self._root, bg="#081A10", highlightbackground=VERDE, highlightthickness=2)
        self._barra = barra
        self._orbe_barra = tk.Canvas(barra, width=62, height=62, bg="#081A10", highlightthickness=0)
        self._orbe_barra.pack(side="left", padx=(8, 2), pady=4)
        meio = tk.Frame(barra, bg="#081A10")
        meio.pack(side="left", fill="both", expand=True, padx=8, pady=8)
        self._barra_estado = tk.Label(meio, text="VÉRTICE — Em espera", bg="#081A10", fg="#FFFFFF",
                                      font=("Segoe UI", 12, "bold"), anchor="w")
        self._barra_estado.pack(fill="x")
        self._barra_fala = tk.Label(meio, text="Passe o mouse ou clique para abrir", bg="#081A10",
                                    fg=CINZA, font=("Segoe UI", 9), anchor="w")
        self._barra_fala.pack(fill="x")
        ttk.Button(barra, text="Abrir", style="Verde.TButton",
                   command=lambda: self._aplicar_modo("painel")).pack(side="right", padx=10)
        for widget in (barra, meio, self._barra_estado, self._barra_fala, self._orbe_barra):
            widget.bind("<Enter>", lambda _e: self._hover_abrir())
            widget.bind("<Button-1>", lambda _e: self._aplicar_modo("painel"))

    def _montar_app(self) -> None:
        tk, ttk = self._tk, self._tk.ttk
        app = tk.Frame(self._root, bg=FUNDO)
        self._app = app
        topo = tk.Frame(app, bg=CARTAO, highlightbackground=BORDA, highlightthickness=1)
        topo.pack(fill="x", padx=14, pady=(12, 6))
        self._orbe = tk.Canvas(topo, width=88, height=88, bg=CARTAO, highlightthickness=0)
        self._orbe.pack(side="left", padx=6, pady=4)
        titulos = tk.Frame(topo, bg=CARTAO)
        titulos.pack(side="left", fill="both", expand=True, pady=14)
        tk.Label(titulos, text="VÉRTICE", bg=CARTAO, fg="#FFFFFF",
                 font=("Segoe UI", 24, "bold")).pack(anchor="w")
        tk.Label(titulos, text=f"versão {__version__}  ·  249 funções  ·  leve e grátis", bg=CARTAO,
                 fg=VERDE, font=("Segoe UI", 10, "bold")).pack(anchor="w")
        tk.Label(titulos, text="Seu assistente de IA no computador", bg=CARTAO,
                 fg=CINZA, font=("Segoe UI", 10)).pack(anchor="w", pady=(2, 0))
        ttk.Button(topo, text="Barrinha", command=lambda: self._aplicar_modo("mini")).pack(side="right", padx=12)
        self._estado_lbl = tk.Label(app, text="●  Em espera", bg=VERDE_CLARO, fg="#7CF2A3",
                                    font=("Segoe UI", 11, "bold"), anchor="w", padx=10, pady=6)
        self._estado_lbl.pack(fill="x", padx=16, pady=6)
        self._nivel = ttk.Progressbar(app, maximum=100)
        self._nivel.pack(fill="x", padx=16)
        self._vendo_lbl = tk.Label(app, text="", bg=FUNDO, fg=LARANJA, font=("Segoe UI", 9, "bold"))
        self._vendo_lbl.pack(anchor="w", padx=16)

        abas = ttk.Notebook(app)
        abas.pack(fill="both", expand=True, padx=16, pady=8)
        self._abas = abas
        conversa = tk.Frame(abas, bg=CARTAO)
        video = tk.Frame(abas, bg=CARTAO)
        config = tk.Frame(abas, bg=CARTAO)
        permissoes_aba = tk.Frame(abas, bg=CARTAO)
        atividade = tk.Frame(abas, bg=CARTAO)
        for aba, nome in ((conversa, "Conversa"), (video, "Vídeo"), (config, "Configurações"),
                          (permissoes_aba, "Permissões"), (atividade, "Atividade")):
            abas.add(aba, text=nome)

        self._conversa = tk.Text(conversa, height=10, wrap="word", bg="#081A10", fg=TINTA, insertbackground=VERDE, selectbackground=VERDE_ESCURO,
                                 font=("Segoe UI", 11), state="disabled", relief="flat", padx=8, pady=8)
        self._conversa.pack(fill="both", expand=True, padx=10, pady=10)
        self._escrever_conversa("Oi! Eu sou o Vértice. Fale comigo por voz ou escreva aqui embaixo.")
        linha = tk.Frame(conversa, bg=CARTAO)
        linha.pack(fill="x", padx=10, pady=(0, 10))
        self._chat = ttk.Entry(linha, font=("Segoe UI", 11))
        self._chat.pack(side="left", fill="x", expand=True)
        self._chat.bind("<Return>", lambda _e: self._enviar_chat())
        ttk.Button(linha, text="Enviar", style="Verde.TButton",
                   command=self._enviar_chat).pack(side="left", padx=(8, 0))
        botoes = tk.Frame(conversa, bg=CARTAO)
        botoes.pack(fill="x", padx=10, pady=(0, 10))
        ttk.Button(botoes, text="Resumo do dia", command=self._resumo).pack(side="left")
        self._btn_mudo = ttk.Button(botoes, text="Silenciar microfone", command=self._alternar_mudo)
        self._btn_mudo.pack(side="left", padx=6)
        self._btn_camera = ttk.Button(botoes, text="Ligar câmera", command=self._alternar_camera)
        self._btn_camera.pack(side="left")

        tk.Label(video, text="Criar vídeo com IA", bg=CARTAO, fg=TINTA,
                 font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=12, pady=12)
        tk.Label(video, text="Tema do vídeo:", bg=CARTAO, fg=TINTA).pack(anchor="w", padx=12)
        self._video_tema = ttk.Entry(video, font=("Segoe UI", 11))
        self._video_tema.pack(fill="x", padx=12, pady=6)
        ttk.Button(video, text="Criar o vídeo agora", style="Verde.TButton",
                   command=self._criar_video).pack(anchor="w", padx=12, pady=6)
        ttk.Button(video, text="Abrir pasta de vídeos",
                   command=lambda: self._chamar_api("abrir_pasta_videos")).pack(anchor="w", padx=12)
        self._video_msg = tk.Label(video, text="", bg=CARTAO, fg=CINZA, wraplength=640, justify="left")
        self._video_msg.pack(anchor="w", padx=12, pady=10)

        tk.Label(config, text="Chave grátis do Gemini (Google AI Studio)", bg=CARTAO, fg=TINTA,
                 font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=12, pady=12)
        self._chave = ttk.Entry(config, show="•", font=("Segoe UI", 11))
        self._chave.pack(fill="x", padx=12, pady=4)
        linha_cfg = tk.Frame(config, bg=CARTAO)
        linha_cfg.pack(anchor="w", padx=12, pady=6)
        ttk.Button(linha_cfg, text="Salvar chave e começar", style="Verde.TButton",
                   command=self._salvar_chave).pack(side="left")
        ttk.Button(linha_cfg, text="Verificar atualização",
                   command=lambda: self._chamar_api("verificar_atualizacao")).pack(side="left", padx=6)
        ttk.Button(linha_cfg, text="Atualizar agora",
                   command=lambda: self._chamar_api("atualizar_agora")).pack(side="left")
        self._config_msg = tk.Label(config, text=self._texto_chave(), bg=CARTAO, fg=CINZA,
                                    wraplength=640, justify="left")
        self._config_msg.pack(anchor="w", padx=12, pady=8)

        self._perm_frame = tk.Frame(permissoes_aba, bg=CARTAO)
        self._perm_frame.pack(fill="both", expand=True, padx=12, pady=12)
        self._montar_permissoes()

        self._atividade = tk.Text(atividade, height=10, wrap="word", bg="#081A10", fg=TINTA, insertbackground=VERDE, selectbackground=VERDE_ESCURO,
                                  font=("Segoe UI", 10), state="disabled", relief="flat", padx=8, pady=8)
        self._atividade.pack(fill="both", expand=True, padx=10, pady=10)

    def _texto_chave(self) -> str:
        if self._settings is not None and self._settings.has_api_key:
            return "Chave já salva neste computador. Cole outra só se quiser trocar."
        return "Sem chave ainda: cole a chave aqui e clique em Salvar chave e começar."

    def _montar_permissoes(self) -> None:
        tk, ttk = self._tk, self._tk.ttk
        try:
            estado = self._api.permissoes_estado()
        except Exception:  # noqa: BLE001
            estado = {}
        atuais = estado.get("permissoes") or {}
        self._perm_vars: dict[str, Any] = {}
        tk.Label(self._perm_frame, text="O que o Vértice pode fazer neste PC", bg=CARTAO, fg=TINTA,
                 font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(0, 8))
        niveis = estado.get("niveis") or []
        if niveis:
            tk.Label(self._perm_frame, text="Arquivos:", bg=CARTAO, fg=TINTA).pack(anchor="w")
            var_nivel = tk.StringVar(value=str(atuais.get("arquivos", niveis[0]["id"])))
            self._perm_vars["arquivos"] = var_nivel
            for nivel in niveis:
                ttk.Radiobutton(self._perm_frame, text=nivel.get("rotulo", nivel["id"]),
                                value=nivel["id"], variable=var_nivel).pack(anchor="w", padx=12)
        for chave in estado.get("chaves") or []:
            var = tk.BooleanVar(value=atuais.get(chave["id"]) is True)
            self._perm_vars[chave["id"]] = var
            ttk.Checkbutton(self._perm_frame, text=chave.get("rotulo", chave["id"]),
                            variable=var).pack(anchor="w", pady=2)
        ttk.Button(self._perm_frame, text="Salvar permissões", style="Verde.TButton",
                   command=self._salvar_permissoes).pack(anchor="w", pady=10)
        self._perm_msg = tk.Label(self._perm_frame, text="", bg=CARTAO, fg=CINZA, wraplength=640)
        self._perm_msg.pack(anchor="w")

    # ------------------------------------------------------------------ ações da tela
    def _chamar_api(self, nome: str, *args: Any, ao_voltar: Callable[[Any], None] | None = None) -> None:
        """Chama a ApiJs fora da thread da tela (rede/render não travam a janela)."""
        def trabalho() -> None:
            try:
                resultado = getattr(self._api, nome)(*args)
            except Exception:  # noqa: BLE001
                logger.warning("falha na ação %s", nome, exc_info=True)
                resultado = {"ok": False, "mensagem": "Não consegui fazer isso agora."}
            self._enfileirar("resultado_api", (nome, resultado, ao_voltar))

        threading.Thread(target=trabalho, name=f"vertice-{nome}", daemon=True).start()

    def _mostrar_resultado(self, nome: str, resultado: Any) -> None:
        if not isinstance(resultado, dict):
            return
        mensagem = str(resultado.get("mensagem") or "")
        if nome == "briefing_dia":
            cartoes = resultado.get("cartoes") or []
            textos = [str(c.get("titulo", "")) + ": " + str(c.get("texto", ""))
                      for c in cartoes if isinstance(c, dict)]
            self._escrever_conversa("\n".join(textos) or mensagem or "Sem resumo agora.")
            return
        if nome == "criar_video_agora":
            self._video_msg.configure(text=mensagem or "Vídeo pronto.")
            return
        if nome in ("salvar_chave", "concluir_configuracao", "verificar_atualizacao", "atualizar_agora"):
            extra = ""
            if resultado.get("disponivel"):
                extra = f" Versão nova: {resultado.get('versao_nova', '')}."
            self._config_msg.configure(text=(mensagem or "Pronto.") + extra)
            return
        if nome == "salvar_permissoes":
            self._perm_msg.configure(text=mensagem or "Permissões salvas.")
            return
        if mensagem:
            self._escrever_conversa(mensagem)

    def _enviar_chat(self) -> None:
        texto = self._chat.get().strip()
        if not texto:
            return
        self._chat.delete(0, "end")
        self._escrever_conversa(f"Você: {texto}")
        self._chamar_api("enviar_texto", texto)

    def _resumo(self) -> None:
        self._escrever_conversa("Preparando o resumo do dia…")
        self._chamar_api("briefing_dia")

    def _alternar_mudo(self) -> None:
        self._mutado = not self._mutado
        self._btn_mudo.configure(text="Ativar microfone" if self._mutado else "Silenciar microfone")
        self._chamar_api("microfone_mutar", self._mutado)

    def _alternar_camera(self) -> None:
        self._camera_ligada = not self._camera_ligada
        self._btn_camera.configure(text="Desligar câmera" if self._camera_ligada else "Ligar câmera")
        self._chamar_api("camera_alternar", self._camera_ligada)

    def _criar_video(self) -> None:
        tema = self._video_tema.get().strip()
        self._video_msg.configure(text="Criando o vídeo… pode demorar um pouco.")
        self._chamar_api("criar_video_agora", tema, "", "")

    def _salvar_chave(self) -> None:
        chave = self._chave.get().strip()
        if not chave:
            self._config_msg.configure(text="Cole a chave primeiro.")
            return
        self._chave.delete(0, "end")

        def depois(resultado: Any) -> None:
            if isinstance(resultado, dict) and resultado.get("ok"):
                self._chamar_api("concluir_configuracao")

        self._chamar_api("salvar_chave", chave, ao_voltar=depois)

    def _salvar_permissoes(self) -> None:
        dados = {chave: var.get() for chave, var in self._perm_vars.items()}
        self._chamar_api("salvar_permissoes", dados)

    # ------------------------------------------------------------------ orbe/pessoinha
    def _desenhar_orbe(self, cv, tam: int) -> None:
        import math
        cv.delete("all")
        c = tam / 2
        pulso = 3 * math.sin(self._fase / 3)
        ativo = self._estado in ("listening", "speaking", "thinking")
        for r, cor, larg in ((c-4, BORDA, 2), (c-12, VERDE_ESCURO, 2), (c-20+pulso, VERDE, 3)):
            cv.create_oval(c-r, c-r, c+r, c+r, outline=cor, width=larg)
        ini = (self._fase * 24) % 360
        cv.create_arc(c-(c-8), c-(c-8), c+(c-8), c+(c-8), start=ini, extent=110,
                      outline="#7CF2A3", width=4, style="arc")
        cv.create_arc(c-(c-16), c-(c-16), c+(c-16), c+(c-16), start=ini+180, extent=70,
                      outline=LARANJA, width=3, style="arc")
        # pessoinha
        r = tam * 0.16
        cv.create_oval(c-r, c-r-6, c+r, c+r-6, fill="#FFE0BD", outline="")
        cv.create_arc(c-r, c-r-8, c+r, c+r-4, start=0, extent=180, fill="#173B24", outline="")
        pisca = (self._fase % 28) in (0, 1)
        for dx in (-r*0.38, r*0.38):
            if pisca:
                cv.create_line(c+dx-3, c-4, c+dx+3, c-4, fill="#102016", width=2)
            else:
                cv.create_oval(c+dx-3, c-7, c+dx+3, c-1, fill="#102016", outline="")
        if self._estado == "speaking":
            cv.create_oval(c-5, c+4, c+5, c+12, fill="#7A3B2E", outline="")
        else:
            cv.create_arc(c-7, c, c+7, c+12, start=200, extent=140, outline="#7A3B2E", width=2, style="arc")
        corpo = tam * 0.20
        cv.create_oval(c-corpo, c+r-8, c+corpo, c+corpo+r+16, fill=VERDE_ESCURO, outline="")
        cv.create_text(c, c+r+12, text="V", fill="#FFFFFF", font=("Segoe UI", max(9, tam//9), "bold"))
        onda = 6 if ativo else 0
        cv.create_line(c-corpo, c+r+8, c-corpo-10, c+r-2-onda, fill="#FFE0BD", width=5, capstyle="round")
        cv.create_line(c+corpo, c+r+8, c+corpo+10, c+r-2-(onda if self._fase % 2 else 0),
                       fill="#FFE0BD", width=5, capstyle="round")

    def _animar(self) -> None:
        if self._fechando:
            return
        self._fase += 1
        try:
            if self._modo == "mini":
                self._desenhar_orbe(self._orbe_barra, 62)
            else:
                self._desenhar_orbe(self._orbe, 88)
        except Exception:  # noqa: BLE001
            pass
        espera = 130 if self._estado in ("listening", "speaking", "thinking") else 420
        try:
            self._root.after(espera, self._animar)
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------------ modos
    def _hover_abrir(self) -> None:
        if self._modo == "mini":
            self._root.after(250, lambda: self._modo == "mini" and self._aplicar_modo("painel"))

    def _alternar_barrinha(self) -> None:
        self._aplicar_modo("normal" if self._modo == "mini" else "mini")

    def _aplicar_modo(self, modo: str | None = None, *, inicial: bool = False) -> bool:
        if modo is not None:
            self._modo = modo
        root = self._root
        largura_tela = root.winfo_screenwidth()
        if self._modo == "mini":
            self._app.pack_forget()
            self._barra.pack(fill="both", expand=True)
            x = max(0, (largura_tela - MINI_SIZE[0]) // 2)
            root.geometry(f"{MINI_SIZE[0]}x{MINI_SIZE[1]}+{x}+16")
            root.minsize(*MINI_SIZE)
            root.attributes("-topmost", True)
        else:
            self._barra.pack_forget()
            self._app.pack(fill="both", expand=True)
            tamanho = PAINEL_SIZE if self._modo == "painel" else WINDOW_SIZE
            x = max(0, (largura_tela - tamanho[0]) // 2)
            root.geometry(f"{tamanho[0]}x{tamanho[1]}+{x}+40")
            root.minsize(420, 480)
            root.attributes("-topmost", self._modo == "painel")
        if not inicial:
            root.deiconify()
            root.lift()
        return True

    # ------------------------------------------------------------------ ciclo de vida
    def start(self, worker: Callable[[], None]) -> None:
        threading.Thread(target=worker, name="vertice-assistente", daemon=True).start()
        threading.Thread(target=atualizacao.limpar_downloads_antigos,
                         name="vertice-limpeza", daemon=True).start()
        try:
            self._root.mainloop()
        finally:
            self._api._encerrar()

    @property
    def oculta(self) -> bool:
        return self._oculta

    @property
    def modo(self) -> str:
        return self._modo

    @property
    def mini(self) -> bool:
        return self._modo == "mini"

    @property
    def painel(self) -> bool:
        return self._modo == "painel"

    def definir_ao_fechar(self, ao_fechar: Callable[[], bool]) -> None:
        self._ao_fechar = ao_fechar

    def _ao_clicar_x(self) -> None:
        if self._fechando or self._ao_fechar is None:
            self._destruir()
            return
        try:
            if self._ao_fechar():
                self._destruir()
        except Exception:  # noqa: BLE001
            logger.warning("falha ao decidir o fechamento", exc_info=True)
            self._destruir()

    def _destruir(self) -> None:
        self._fechando = True
        try:
            self._root.destroy()
        except Exception:  # noqa: BLE001
            pass

    # Chamadas de outras threads: só enfileiram.
    def _enfileirar(self, nome: str, args: tuple[Any, ...] = ()) -> None:
        try:
            self._fila.put_nowait((nome, args))
        except queue.Full:
            pass

    def fechar(self) -> None:
        self._fechando = True
        self._enfileirar("destruir")

    def esconder(self) -> None:
        self._oculta = True
        self._enfileirar("esconder")

    def mostrar(self) -> None:
        self._oculta = False
        self._enfileirar("mostrar")

    def abrir_painel(self) -> bool:
        self._enfileirar("modo", ("painel",))
        return True

    def minimizar_canto(self) -> bool:
        self._enfileirar("modo", ("mini",))
        return True

    def expandir(self) -> bool:
        self._enfileirar("modo", ("normal",))
        return True

    def abrir_configuracao(self, aba: str | None = None) -> None:
        self._enfileirar("configuracao", (aba,))

    # ------------------------------------------------------------ AssistantObserver
    def on_state(self, state: State) -> None:
        self._estado = state
        self._enfileirar("estado", (state,))

    def on_level(self, level: float) -> None:
        self._enfileirar("nivel", (max(0.0, min(1.0, float(level))),))

    def on_transcript(self, speaker: Speaker, text: str) -> None:
        self._enfileirar("fala", (str(speaker), str(text)))

    def on_tool_inicio(self, name: str) -> None:
        self._enfileirar("ferramenta_inicio", (str(name),))

    def on_tool(self, name: str, ok: bool) -> None:
        self._enfileirar("ferramenta", (str(name), bool(ok)))

    def on_latency(self, seconds: float) -> None:
        pass  # latência era do HUD web; a tela nativa não mostra

    def on_mic_teste(self, level: float) -> None:
        self._enfileirar("nivel", (max(0.0, min(1.0, float(level))),))

    def on_camera_previa(self, data_uri: str) -> None:
        pass  # prévia era imagem na página; câmera segue funcionando por voz

    def on_camera_estado(self, ativa: bool, mensagem: str = "") -> None:
        self._camera_ligada = bool(ativa)
        self._enfileirar("camera_estado", (bool(ativa), str(mensagem)))

    def on_vendo_tela(self, vendo: bool) -> None:
        self._enfileirar("vendo_tela", (bool(vendo),))

    def on_aviso_chave(self, message: str) -> None:
        self._enfileirar("aviso_chave", (str(message),))

    # ------------------------------------------------------------------ bomba da fila
    def _escrever_conversa(self, texto: str) -> None:
        self._conversa.configure(state="normal")
        self._conversa.insert("end", texto + "\n\n")
        self._conversa.see("end")
        self._conversa.configure(state="disabled")
        self._barra_fala.configure(text=texto.replace("\n", " ")[:90])

    def _escrever_atividade(self, texto: str) -> None:
        self._atividade.configure(state="normal")
        self._atividade.insert("end", texto + "\n")
        self._atividade.see("end")
        self._atividade.configure(state="disabled")

    def _bombear(self) -> None:
        try:
            while True:
                nome, args = self._fila.get_nowait()
                try:
                    self._executar(nome, args)
                except Exception:  # noqa: BLE001 - um aviso ruim não mata a janela
                    logger.debug("falha ao aplicar %s na janela nativa", nome, exc_info=True)
        except queue.Empty:
            pass
        if not self._fechando:
            try:
                self._root.after(50, self._bombear)
            except Exception:  # noqa: BLE001 - janela destruída
                pass

    def _executar(self, nome: str, args: tuple[Any, ...]) -> None:
        if nome == "destruir":
            self._destruir()
        elif nome == "esconder":
            self._root.withdraw()
        elif nome == "mostrar":
            self._aplicar_modo("normal")
        elif nome == "modo":
            self._aplicar_modo(str(args[0]))
        elif nome == "configuracao":
            self._aplicar_modo("normal")
            self._abas.select(3 if args and args[0] == "permissoes" else 2)
        elif nome == "estado":
            texto = ESTADOS.get(str(args[0]), str(args[0]))
            self._estado_lbl.configure(text="●  " + texto)
            self._barra_estado.configure(text=f"VÉRTICE — {texto}")
        elif nome == "nivel":
            self._nivel.configure(value=float(args[0]) * 100)
        elif nome == "fala":
            quem = "Você" if args[0] in ("voce", "user", "usuario") else "Vértice"
            self._escrever_conversa(f"{quem}: {args[1]}")
        elif nome == "ferramenta_inicio":
            self._barra_fala.configure(text=f"Executando: {args[0]}…")
        elif nome == "ferramenta":
            self._escrever_atividade(f"{'✓' if args[1] else '✗'} {args[0]}")
        elif nome == "camera_estado":
            self._btn_camera.configure(text="Desligar câmera" if args[0] else "Ligar câmera")
            if args[1]:
                self._escrever_conversa(str(args[1]))
        elif nome == "vendo_tela":
            self._vendo_lbl.configure(text="● Vendo sua tela agora" if args[0] else "")
        elif nome == "aviso_chave":
            self._aplicar_modo("normal")
            self._abas.select(2)
            self._config_msg.configure(text=str(args[0]))
        elif nome == "resultado_api":
            api_nome, resultado, ao_voltar = args
            self._mostrar_resultado(str(api_nome), resultado)
            if ao_voltar is not None:
                ao_voltar(resultado)
