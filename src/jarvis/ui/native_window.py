"""1.1.10 FINAL DO DIA: guardião sério de partículas, entrada com segurança dos salvos, redesign premium da tela principal — boneco grande, saudação, menu largo legível, paleta suave, sem caixas duras nem botões duplicados.
1.0.9 BONECO VÉRTICE + WHATSAPP SEGURO: mascote original central, detalhes flutuantes, página WhatsApp preparar/conferir/confirmar.
1.0.8 VISUAL PREMIUM (skills de site: hierarquia tipográfica, respiro 8pt, um acento, foco visível, bolhas de conversa, entrada bonita com placeholder).
1.0.7 ANTIGO BONITO + iOS: tela inicial estilo Jarvis antigo/Ultron (orbe HUD central, poeira neural, transcrição), PWA iOS em docs/vertice-ios.
1.0.6 PREMIUM: visual HUD premium (ideias OpenJarvis/OpenUltron/Kobi,
marca Vértice), página Funções, comandos instantâneos, mutar/câmera em
destaque e botão Atualizar agora de um clique (checa, baixa, instala na mesma pasta e reabre).

Janela NATIVA do Vértice (tkinter) — sem WebView2, sem navegador embutido.

1.0.5: principal bonito — orbe grande com brilho/gradiente simulado,
cartões de vidro, tipografia maior, marca Vértice (juntando Jarvis antigo,
Ultron e Kobi só como ideia, sem copiar identidade).
1.0.4: organizado premium, abre direto no painel (barrinha opcional).
1.0.3: lindão de volta na janela nativa — aba Aparência com 9 temas, 21
visuais do orbe, perfis de voz + 30 vozes, pessoinha editável e barrinha do
topo configurável (hover, tempos, largura, posição/arrastar).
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
PAINEL_SIZE = (920, 660)
WINDOW_SIZE = (1180, 760)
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

# Paletas dos 9 temas (mesmos ids de preferencias.TEMAS_COR). Verde = padrão Vértice.
def _pal(fundo, cartao, cartao2, tinta, acento, esc, claro, cinza, borda, campo, claro_txt):
    return {"fundo": fundo, "cartao": cartao, "cartao2": cartao2, "tinta": tinta,
            "acento": acento, "acento_esc": esc, "acento_claro": claro,
            "cinza": cinza, "borda": borda, "campo": campo, "claro_txt": claro_txt}

PALETAS = {
    "verde": _pal("#1B1D1C", "#212423", "#2E3331", "#F5F7F5", "#3ECF7A", "#1E7A46",
                  "#1C3325", "#A8B0AA", "#383E3B", "#141716", "#8FE6B2"),
    "azul": _pal("#050B18", "#0A1830", "#10264A", "#EAF2FF", "#3B82F6", "#1D4ED8",
                 "#132E57", "#A9BEDD", "#2456A6", "#071228", "#93C5FD"),
    "roxo": _pal("#0E0618", "#1B0F30", "#271647", "#F3EAFF", "#A855F7", "#7E22CE",
                 "#2E1A52", "#C4AEE0", "#5B21B6", "#150A28", "#D8B4FE"),
    "vermelho": _pal("#160607", "#2A0D10", "#3D1418", "#FFF0F0", "#EF4444", "#B91C1C",
                     "#4A171C", "#E0AAAA", "#7F1D1D", "#1E090B", "#FCA5A5"),
    "dourado": _pal("#141003", "#261C05", "#382A08", "#FFF7E0", "#F59E0B", "#B45309",
                    "#453208", "#E3CD96", "#92400E", "#1C1404", "#FCD34D"),
    "rosa": _pal("#180612", "#2C0E22", "#3F1531", "#FFF0F7", "#EC4899", "#BE185D",
                 "#4D1A3A", "#E3A9C6", "#9D174D", "#210A19", "#F9A8D4"),
    "ferro": _pal("#0B0D10", "#171B20", "#21272F", "#EDF2F7", "#94A3B8", "#64748B",
                  "#2A323C", "#A8B3C0", "#475569", "#10141A", "#CBD5E1"),
    "oceano": _pal("#02141A", "#062630", "#0A3644", "#E6FAFF", "#06B6D4", "#0E7490",
                   "#0C4254", "#9CCBD6", "#155E75", "#041C24", "#67E8F9"),
    "claro": _pal("#F4F1EA", "#FFFFFF", "#E9F5EC", "#1C2420", "#16A34A", "#15803D",
                  "#DCFCE7", "#5B6B60", "#BBD8C2", "#FFFFFF", "#15803D"),
}
TEMAS_ROTULOS = {"verde": "Verde Vértice", "azul": "Azul", "roxo": "Roxo",
                 "vermelho": "Vermelho", "dourado": "Dourado", "rosa": "Rosa",
                 "ferro": "Ferro", "oceano": "Oceano", "claro": "Claro"}
VISUAIS_ROTULOS = {
    "galaxia": "Galáxia", "globo": "Globo", "cortex": "Córtex", "reator": "Reator",
    "holograma": "Holograma", "mapa": "Mapa", "esfera": "Esfera", "aura": "Aura",
    "cerebro": "Cérebro", "onda": "Onda", "aurora": "Aurora", "codigo": "Código",
    "aneis": "Anéis", "nebula": "Nebulosa", "cristal": "Cristal", "mar": "Mar",
    "cometa": "Cometa", "prisma": "Prisma", "duplo": "Duplo", "estrelas": "Estrelas",
    "pessoinha": "Pessoinha",
}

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
        # 1.0.4: abre direto no painel bonito, como programa normal.
        # Barrinha é opcional (botão/Ctrl+B), nunca obrigatória ao nascer.
        self._modo = "normal"
        try:
            self._cfg = self._api.estado_config() or {}
        except Exception:  # noqa: BLE001 - sem config, usa os padrões
            self._cfg = {}
        self._tema = self._cfg.get("tema_cor") if self._cfg.get("tema_cor") in PALETAS else "verde"
        self._pal = dict(PALETAS[self._tema])
        self._visual = self._cfg.get("visual") or "galaxia"
        self._pessoinha = dict(self._cfg.get("pessoinha") or {})
        self._barrinha_hover = self._cfg.get("barrinha_hover", True) is not False
        self._barrinha_abrir_ms = int(self._cfg.get("barrinha_abrir_ms") or 130)
        self._barrinha_fechar_ms = int(self._cfg.get("barrinha_fechar_ms") or 650)
        self._barrinha_largura = int(self._cfg.get("barrinha_largura") or 480)
        self._barrinha_posicao = self._cfg.get("barrinha_posicao") or "centro"
        self._hover_job = None
        self._recolher_job = None
        self._arrasto = None
        self._atualizando = False

        root = tk.Tk()
        self._root = root
        root.title(title)
        root.configure(bg=self._pal["fundo"])
        try:
            from jarvis.ui.orb_window import ICON_FILE

            if ICON_FILE.exists():
                root.iconbitmap(str(ICON_FILE))
        except Exception:  # noqa: BLE001 - ícone é capricho, nunca impede abrir
            logger.debug("sem ícone na janela nativa", exc_info=True)
        self._estilo = ttk.Style(root)
        self._estilizar()
        self._fase = 0

        self._montar_barrinha()
        self._montar_app()
        self._montar_entrada()
        self._aplicar_modo(inicial=True)
        if escondida:
            root.withdraw()
        root.protocol("WM_DELETE_WINDOW", self._ao_clicar_x)
        root.bind("<Control-b>", lambda _e: self._alternar_barrinha())
        root.bind("<Control-m>", lambda _e: self._alternar_mudo())
        for _i, _pg in enumerate(("conversa", "funcoes", "video", "aparencia",
                                  "conexoes", "config", "permissoes", "atividade"), 1):
            root.bind(f"<Control-Key-{_i}>", lambda _e, pg=_pg: self._mostrar_pagina(pg))
        root.after(50, self._bombear)
        root.after(120, self._animar)

    # ------------------------------------------------------------------ montagem
    def _montar_entrada(self) -> None:
        """Entrada estilo referências: tela cheia bonita, boneco, Entrar + modo segurança."""
        tk=self._tk; pal=self._pal
        entrada=tk.Frame(self._root,bg="#050807")
        self._entrada=entrada
        entrada.place(x=0,y=0,relwidth=1,relheight=1)
        cv=tk.Canvas(entrada,bg="#050807",highlightthickness=0,height=430)
        cv.pack(fill="x",pady=(30,0)); self._entrada_cv=cv
        def desenhar():
            cv.delete("all"); w=max(cv.winfo_width(),900); cx=w//2
            for r,cor in ((190,"#0d2b1a"),(160,"#123d24"),(132,"#175c33")):
                cv.create_oval(cx-r,215-r,cx+r,215+r,outline=cor,width=2)
            import math
            for i in range(90):
                a=i*2.399; rr=40+(i*37)%150
                cv.create_oval(cx+rr*math.cos(a)-2,215+rr*math.sin(a)*.72-2,cx+rr*math.cos(a)+2,215+rr*math.sin(a)*.72+2,fill="#2ee06f",outline="")
            self._desenhar_boneco_vertice(cv,cx,215)
            cv.create_text(cx,408,text="V É R T I C E",fill="#FFFFFF",font=("Segoe UI",30,"bold"))
        cv.bind("<Configure>",lambda _e:desenhar()); entrada.after(80,desenhar)
        tk.Label(entrada,text="Seu assistente de IA no PC — fala, faz e protege.",bg="#050807",fg="#A7B8AD",font=("Segoe UI",13)).pack(pady=(4,18))
        self._modo_seguro=tk.BooleanVar(value=True)
        tk.Checkbutton(entrada,text="🛡  Modo segurança ligado  (câmera, tela e WhatsApp pedem confirmação)",variable=self._modo_seguro,bg="#050807",fg="#D7FFE3",selectcolor="#123d24",activebackground="#050807",activeforeground="#FFFFFF",font=("Segoe UI",11,"bold")).pack(pady=6)
        tk.Button(entrada,text="Entrar  ➤",relief="flat",bg="#16A34A",fg="#FFFFFF",activebackground="#15803D",font=("Segoe UI",16,"bold"),padx=70,pady=14,command=lambda:entrada.destroy()).pack(pady=18)
        tk.Label(entrada,text="🔑 chave só no seu PC   ·   ✋ ação importante pede “sim”   ·   👁 tela/câmera só com permissão",bg="#050807",fg="#8FE3AC",font=("Segoe UI",10,"bold")).pack(pady=(0,8))
        tk.Label(entrada,text="249 funções · leve e grátis · Windows e Linux · versão 1.1.10",bg="#050807",fg="#6B7D70",font=("Segoe UI",10)).pack()

    def _montar_barrinha(self) -> None:
        tk, ttk = self._tk, self._tk.ttk
        barra = tk.Frame(self._root, bg=self._pal["campo"], highlightbackground=self._pal["acento"], highlightthickness=2)
        self._barra = barra
        self._orbe_barra = tk.Canvas(barra, width=62, height=62, bg=self._pal["campo"], highlightthickness=0)
        self._orbe_barra.pack(side="left", padx=(8, 2), pady=4)
        meio = tk.Frame(barra, bg=self._pal["campo"])
        meio.pack(side="left", fill="both", expand=True, padx=8, pady=8)
        self._barra_estado = tk.Label(meio, text="VÉRTICE — Em espera", bg=self._pal["campo"], fg="#FFFFFF",
                                      font=("Segoe UI", 12, "bold"), anchor="w")
        self._barra_estado.pack(fill="x")
        self._barra_fala = tk.Label(meio, text="Passe o mouse ou clique para abrir", bg=self._pal["campo"],
                                    fg=self._pal["cinza"], font=("Segoe UI", 9), anchor="w")
        self._barra_fala.pack(fill="x")
        ttk.Button(barra, text="Abrir", style="Verde.TButton",
                   command=lambda: self._aplicar_modo("normal")).pack(side="right", padx=10)
        for widget in (barra, meio, self._barra_estado, self._barra_fala, self._orbe_barra):
            widget.bind("<Enter>", lambda _e: self._hover_abrir())
            widget.bind("<Leave>", lambda _e: self._hover_cancelar())
            widget.bind("<ButtonPress-1>", self._arrasto_inicio)
            widget.bind("<B1-Motion>", self._arrasto_mover)
            widget.bind("<ButtonRelease-1>", self._arrasto_fim)
        self._root.bind("<Leave>", lambda _e: self._agendar_recolher())
        self._root.bind("<Enter>", lambda _e: self._cancelar_recolher())

    def _montar_app(self) -> None:
        """1.0.4: layout organizado premium — menu lateral fixo + conteúdo.

        Sem abas apertadas: à esquerda identidade, orbe, estado e navegação;
        à direita só a página escolhida, com respiro. Abre direto aqui.
        """
        tk, ttk = self._tk, self._tk.ttk
        pal = self._pal
        app = tk.Frame(self._root, bg=pal["fundo"])
        self._app = app

        # ---------- menu lateral ----------
        lado = tk.Frame(app, bg=pal["campo"], width=236,
                        highlightthickness=0)
        lado.pack(side="left", fill="y")
        lado.pack_propagate(False)
        marca = tk.Frame(lado, bg=pal["campo"])
        marca.pack(fill="x", padx=20, pady=(24, 18))
        tk.Label(marca, text="V", bg=pal["acento_esc"], fg="#FFFFFF",
                 font=("Segoe UI", 20, "bold"), padx=12, pady=6).pack(side="left")
        nome = tk.Frame(marca, bg=pal["campo"])
        nome.pack(side="left", padx=(12, 0))
        tk.Label(nome, text="Vértice", bg=pal["campo"], fg="#FFFFFF",
                 font=("Segoe UI", 17, "bold"), anchor="w").pack(fill="x")
        tk.Label(nome, text=f"versão {__version__}", bg=pal["campo"], fg=pal["cinza"],
                 font=("Segoe UI", 9), anchor="w").pack(fill="x")
        self._estado_lbl = tk.Label(lado, text="●  Em espera", bg=pal["acento_claro"],
                                    fg=pal["claro_txt"], font=("Segoe UI", 10, "bold"), wraplength=140,
                                    padx=10, pady=9)
        self._estado_lbl.pack(fill="x", padx=16)
        self._nivel = ttk.Progressbar(lado, maximum=100)
        self._nivel.pack(fill="x", padx=16, pady=(8, 2))
        self._vendo_lbl = tk.Label(lado, text="", bg=pal["campo"], fg=LARANJA,
                                   font=("Segoe UI", 9, "bold"))
        self._vendo_lbl.pack(pady=(2, 10))
        toggles = tk.Frame(lado, bg=pal["campo"])
        toggles.pack(fill="x", padx=16, pady=(4, 16))
        self._btn_mudo_lado = tk.Button(toggles, text="🎙 Mudo", relief="flat", bg=pal["cartao2"],
            fg=pal["tinta"], activebackground=pal["acento_esc"], font=("Segoe UI", 10, "bold"),
            padx=4, pady=9, command=self._alternar_mudo)
        self._btn_mudo_lado.pack(side="left", expand=True, fill="x", padx=(0, 4))
        self._btn_camera_lado = tk.Button(toggles, text="📷 Câmera", relief="flat", bg=pal["cartao2"],
            fg=pal["tinta"], activebackground=pal["acento_esc"], font=("Segoe UI", 10, "bold"),
            padx=4, pady=9, command=self._alternar_camera)
        self._btn_camera_lado.pack(side="left", expand=True, fill="x", padx=(4, 0))

        self._nav_botoes: dict[str, Any] = {}
        self._paginas: dict[str, Any] = {}
        for chave, nome in (("conversa", "💬   Conversa"), ("funcoes", "✦   Funções"), ("video", "🎬   Vídeo"),
                            ("aparencia", "🎨   Visual"), ("conexoes", "🔗   Conexões"), ("config", "⚙   Ajustes"),
                            ("permissoes", "🛡   Permissões"), ("atividade", "📋   Atividade")):
            botao = tk.Button(lado, text=nome, relief="flat", justify="left", anchor="w",
                              bg=pal["campo"], fg=pal["cinza"],
                              activebackground=pal["acento_claro"], activeforeground=pal["tinta"],
                              font=("Segoe UI", 11), padx=18, pady=11,
                              command=lambda c=chave: self._mostrar_pagina(c))
            botao.pack(fill="x", padx=12, pady=2)
            self._nav_botoes[chave] = botao
        tk.Frame(lado, bg=pal["campo"]).pack(fill="both", expand=True)
        tk.Button(lado, text="Minimizar pra barrinha", relief="flat", bg=pal["campo"],
                  fg=pal["cinza"], activebackground=pal["acento_claro"],
                  font=("Segoe UI", 9), command=lambda: self._aplicar_modo("mini")).pack(
                      fill="x", padx=12, pady=(0, 14))

        # ---------- conteúdo ----------
        conteudo = tk.Frame(app, bg=pal["fundo"])
        conteudo.pack(side="left", fill="both", expand=True)
        conversa = tk.Frame(conteudo, bg=pal["cartao"], highlightthickness=0)
        video = tk.Frame(conteudo, bg=pal["cartao"], highlightthickness=0)
        aparencia = tk.Frame(conteudo, bg=pal["cartao"], highlightthickness=0)
        config = tk.Frame(conteudo, bg=pal["cartao"], highlightthickness=0)
        permissoes_aba = tk.Frame(conteudo, bg=pal["cartao"], highlightthickness=0)
        atividade = tk.Frame(conteudo, bg=pal["cartao"], highlightthickness=0)
        funcoes = tk.Frame(conteudo, bg=pal["cartao"], highlightthickness=0)
        conexoes = tk.Frame(conteudo, bg=pal["cartao"], highlightthickness=0)
        whatsapp = tk.Frame(conteudo, bg=pal["cartao"], highlightthickness=0)
        for chave, pagina in (("conversa", conversa), ("funcoes", funcoes), ("conexoes", conexoes), ("video", video),
                              ("aparencia", aparencia), ("config", config), ("whatsapp", whatsapp),
                              ("permissoes", permissoes_aba), ("atividade", atividade)):
            pagina.place(x=14, y=14, relwidth=1, relheight=1, width=-28, height=-28)
            self._paginas[chave] = pagina
        self._pagina_atual = "conversa"

        self._hero = tk.Canvas(conversa, height=286, bg=pal["fundo"], highlightthickness=0)
        self._hero.pack(fill="x", padx=0, pady=0)
        self._orbe = self._hero
        atalhos = tk.Frame(conversa, bg=pal["cartao"])
        atalhos.pack(fill="x", padx=24, pady=(14, 4))
        for rotulo, acao in (("☀  Resumo do dia", self._resumo),
                             ("👁  Ver minha tela", lambda: self._comando("Olha minha tela e me explica o que está nela")),
                             ("📅  Agenda de hoje", lambda: self._comando("O que eu tenho hoje no calendário?")),
                             ("💬  WhatsApp", lambda: self._mostrar_pagina("whatsapp")),
                             ("⬆  Atualizar", self._atualizar_agora)):
            tk.Button(atalhos, text=rotulo, relief="flat", bg=pal["cartao2"], fg=pal["tinta"],
                      activebackground=pal["acento_esc"], activeforeground="#FFFFFF",
                      font=("Segoe UI", 11), padx=18, pady=11,
                      highlightthickness=0,
                      command=acao).pack(side="left", expand=True, fill="x", padx=(0, 10))
        self._conversa = tk.Text(conversa, height=5, wrap="word", bg=pal["fundo"], fg=pal["tinta"], insertbackground=pal["acento"], selectbackground=pal["acento_esc"],
                                 font=("Segoe UI", 11), state="disabled", relief="flat", padx=18, pady=14,
                                 spacing1=4, spacing3=10)
        self._conversa.pack(fill="both", expand=True, padx=24, pady=10)
        self._conversa.tag_configure("quem", font=("Segoe UI", 9, "bold"), foreground=pal["acento"],
                                     spacing1=10, spacing3=2)
        self._conversa.tag_configure("quem_voce", font=("Segoe UI", 9, "bold"), foreground=LARANJA,
                                     spacing1=10, spacing3=2, justify="right")
        self._conversa.tag_configure("fala", font=("Segoe UI", 12), foreground=pal["tinta"],
                                     background=pal["cartao2"], lmargin1=14, lmargin2=14,
                                     rmargin=120, spacing1=8, spacing3=8)
        self._conversa.tag_configure("fala_voce", font=("Segoe UI", 12), foreground="#FFFFFF",
                                     background=pal["acento_esc"], lmargin1=120, lmargin2=120,
                                     rmargin=14, spacing1=8, spacing3=8, justify="right")
        self._escrever_conversa("Oi! Eu sou o Vértice. Fale comigo por voz ou escreva aqui embaixo.")
        linha = tk.Frame(conversa, bg=pal["cartao"])
        linha.pack(fill="x", padx=24, pady=(2, 22))
        caixa = tk.Frame(linha, bg=pal["cartao2"], highlightthickness=0)
        caixa.pack(side="left", fill="both", expand=True)
        tk.Label(caixa, text="💬", bg=pal["cartao2"], fg=pal["acento"],
                 font=("Segoe UI", 13)).pack(side="left", padx=(14, 2))
        self._chat = tk.Entry(caixa, font=("Segoe UI", 12), bg=pal["cartao2"], fg=pal["cinza"],
                              insertbackground=pal["acento"], relief="flat", bd=0)
        self._chat.pack(side="left", fill="both", expand=True, padx=(4, 14), ipady=13)
        self._chat_placeholder = "Pergunte qualquer coisa ao Vértice…"
        self._chat.insert(0, self._chat_placeholder)
        def _foco(_e=None):
            caixa.configure(highlightbackground=pal["acento"], highlightthickness=2)
            if self._chat.get() == self._chat_placeholder:
                self._chat.delete(0, "end"); self._chat.configure(fg=pal["tinta"])
        def _sair(_e=None):
            caixa.configure(highlightthickness=0)
            if not self._chat.get().strip():
                self._chat.delete(0, "end"); self._chat.insert(0, self._chat_placeholder)
                self._chat.configure(fg=pal["cinza"])
        self._chat.bind("<FocusIn>", _foco); self._chat.bind("<FocusOut>", _sair)
        self._chat.bind("<Return>", lambda _e: self._enviar_chat())
        tk.Button(linha, text="Enviar  ➤", relief="flat", bg=pal["acento_esc"], fg="#FFFFFF",
                  activebackground=pal["acento"], activeforeground="#FFFFFF",
                  font=("Segoe UI", 11, "bold"), padx=20, pady=12,
                  command=self._enviar_chat).pack(side="left", padx=(10, 0))
        self._btn_mudo = tk.Button(linha, text="🎙", relief="flat", bg=pal["cartao2"], fg=pal["tinta"],
                                   activebackground=pal["acento_esc"], font=("Segoe UI", 13),
                                   padx=14, pady=10, command=self._alternar_mudo)
        self._btn_mudo.pack(side="left", padx=(10, 0))
        self._btn_camera = tk.Button(linha, text="📷", relief="flat", bg=pal["cartao2"], fg=pal["tinta"],
                                     activebackground=pal["acento_esc"], font=("Segoe UI", 13),
                                     padx=14, pady=10, command=self._alternar_camera)
        self._btn_camera.pack(side="left", padx=(8, 0))

        tk.Label(funcoes, text="✦  Tudo que eu sei fazer", bg=pal["cartao"], fg=pal["tinta"],
                 font=("Segoe UI", 20, "bold")).pack(anchor="w", padx=18, pady=(18, 2))
        tk.Label(funcoes, text="Toque num cartão pra eu fazer agora — ou só fale comigo por voz.",
                 bg=pal["cartao"], fg=pal["cinza"], font=("Segoe UI", 10)).pack(anchor="w", padx=18, pady=(0, 10))
        grade = tk.Frame(funcoes, bg=pal["cartao"])
        grade.pack(fill="both", expand=True, padx=14, pady=4)
        cartoes = [
            ("☀  Resumo do dia", "Clima, agenda e recados", None),
            ("👁  Ver a tela", "Explico o que está nela", "Olha minha tela e me explica o que está nela"),
            ("🖥  Controlar o PC", "Abrir programas e arquivos", "Abre o navegador pra mim"),
            ("🎵  Música e volume", "Tocar, pausar, volume", "Pausa a música"),
            ("📅  Calendário", "Compromissos sem login", "O que eu tenho hoje no calendário?"),
            ("✉  E-mail", "Ler e resumir mensagens", "Resume meus e-mails novos"),
            ("💬  WhatsApp", "Preparo e você confirma", "Quero mandar um WhatsApp"),
            ("🎬  Criar vídeo", "Vídeo com IA pra baixar", None),
            ("✂  Editar vídeo", "Editor profissional", "Quero editar um vídeo"),
            ("🧠  Memória", "Lembro do que importa", "O que você lembra de mim?"),
            ("🎯  Foco e rotina", "Foco, lembretes, hábitos", "Ativa o modo foco"),
            ("⚡  PC leve", "Otimizar e saúde do PC", "Como está a saúde do meu PC?"),
        ]
        for i, (titulo, desc, cmd) in enumerate(cartoes):
            if titulo.startswith("☀"):
                acao = self._resumo
            elif titulo.startswith("🎬"):
                acao = lambda: self._mostrar_pagina("video")
            elif titulo.startswith("💬"):
                acao = lambda: self._mostrar_pagina("whatsapp")
            else:
                acao = (lambda c=cmd: self._comando(c))
            b = tk.Button(grade, text=f"{titulo}\n{desc}", relief="flat", bg=pal["cartao2"],
                          fg=pal["tinta"], activebackground=pal["acento_esc"], activeforeground="#FFFFFF",
                          font=("Segoe UI", 11, "bold"), padx=14, pady=16, anchor="w", justify="left",
                          highlightbackground=pal["borda"], highlightthickness=1, command=acao)
            b.grid(row=i // 3, column=i % 3, sticky="nsew", padx=6, pady=6)
        for c in range(3):
            grade.columnconfigure(c, weight=1)
        for r in range(4):
            grade.rowconfigure(r, weight=1)

        tk.Label(video, text="Criar vídeo com IA", bg=pal["cartao"], fg=pal["tinta"],
                 font=("Segoe UI", 16, "bold")).pack(anchor="w", padx=14, pady=(14, 6))
        tk.Label(video, text="Tema do vídeo:", bg=pal["cartao"], fg=pal["tinta"]).pack(anchor="w", padx=14)
        self._video_tema = ttk.Entry(video, font=("Segoe UI", 11))
        self._video_tema.pack(fill="x", padx=14, pady=6)
        ttk.Button(video, text="Criar o vídeo agora", style="Verde.TButton",
                   command=self._criar_video).pack(anchor="w", padx=14, pady=6)
        ttk.Button(video, text="Abrir pasta de vídeos",
                   command=lambda: self._chamar_api("abrir_pasta_videos")).pack(anchor="w", padx=14)
        self._video_msg = tk.Label(video, text="", bg=pal["cartao"], fg=pal["cinza"], wraplength=640, justify="left")
        self._video_msg.pack(anchor="w", padx=14, pady=10)

        tk.Label(config, text="Configurações", bg=pal["cartao"], fg=pal["tinta"],
                 font=("Segoe UI", 16, "bold")).pack(anchor="w", padx=14, pady=(14, 6))
        tk.Label(config, text="Chave grátis do Gemini (Google AI Studio)", bg=pal["cartao"], fg=pal["tinta"],
                 font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=14)
        self._chave = ttk.Entry(config, show="•", font=("Segoe UI", 11))
        self._chave.pack(fill="x", padx=14, pady=6)
        linha_cfg = tk.Frame(config, bg=pal["cartao"])
        linha_cfg.pack(anchor="w", padx=14, pady=6)
        ttk.Button(linha_cfg, text="Salvar chave e começar", style="Verde.TButton",
                   command=self._salvar_chave).pack(side="left")
        self._btn_verificar = ttk.Button(linha_cfg, text="Verificar atualização",
                   command=lambda: self._chamar_api("verificar_atualizacao"))
        self._btn_verificar.pack(side="left", padx=6)
        self._btn_atualizar = ttk.Button(linha_cfg, text="Atualizar agora", style="Verde.TButton",
                   command=self._atualizar_agora)
        self._btn_atualizar.pack(side="left")
        self._config_msg = tk.Label(config, text=self._texto_chave(), bg=pal["cartao"], fg=pal["cinza"],
                                    wraplength=640, justify="left")
        self._config_msg.pack(anchor="w", padx=14, pady=8)

        self._montar_aparencia(aparencia)

        tk.Label(conexoes, text="🔗  Conexões", bg=pal["cartao"], fg=pal["tinta"],
                 font=("Segoe UI", 20, "bold")).pack(anchor="w", padx=18, pady=(18, 2))
        tk.Label(conexoes, text="Tudo opcional e grátis pra começar. Suas chaves ficam só neste PC.",
                 bg=pal["cartao"], fg=pal["cinza"], font=("Segoe UI", 10)).pack(anchor="w", padx=18, pady=(0, 10))
        grade_c = tk.Frame(conexoes, bg=pal["cartao"])
        grade_c.pack(fill="both", expand=True, padx=14, pady=4)
        itens_c = [
            ("🧠  Cérebro Gemini", "Chave grátis do Google", lambda: self._mostrar_pagina("config")),
            ("🎙  Voz ElevenLabs", "Voz personalizada (opcional)", lambda: self._mostrar_pagina("aparencia")),
            ("🎨  Temas e vozes", "9 cores · 21 visuais · 30 vozes", lambda: self._mostrar_pagina("aparencia")),
            ("📅  Calendário", "Embutido, sem login", lambda: self._comando("O que eu tenho hoje no calendário?")),
            ("✉  E-mail", "Ler e resumir", lambda: self._comando("Resume meus e-mails novos")),
            ("💬  WhatsApp", "Preparo, você confirma", lambda: self._mostrar_pagina("whatsapp")),
            ("🤖  Várias IAs", "Reserva automática se uma cair", lambda: self._mostrar_pagina("config")),
            ("📱  Android / iOS", "Em breve — PC é o principal", lambda: self._comando("Quando sai o Vértice pra celular?")),
            ("⬆  Atualizar", "Dentro do app, 1 clique", self._atualizar_agora),
        ]
        for i, (titulo, desc, acao) in enumerate(itens_c):
            tk.Button(grade_c, text=f"{titulo}\n{desc}", relief="flat", bg=pal["cartao2"],
                      fg=pal["tinta"], activebackground=pal["acento_esc"], activeforeground="#FFFFFF",
                      font=("Segoe UI", 11, "bold"), padx=14, pady=16, anchor="w", justify="left",
                      highlightbackground=pal["borda"], highlightthickness=1, command=acao
                      ).grid(row=i // 3, column=i % 3, sticky="nsew", padx=6, pady=6)
        for c in range(3):
            grade_c.columnconfigure(c, weight=1)
        for r in range(3):
            grade_c.rowconfigure(r, weight=1)

        self._montar_whatsapp(whatsapp)

        tk.Label(permissoes_aba, text="Permissões", bg=pal["cartao"], fg=pal["tinta"],
                 font=("Segoe UI", 16, "bold")).pack(anchor="w", padx=14, pady=(14, 0))
        self._perm_frame = tk.Frame(permissoes_aba, bg=pal["cartao"])
        self._perm_frame.pack(fill="both", expand=True, padx=14, pady=8)
        self._montar_permissoes()

        tk.Label(atividade, text="Atividade", bg=pal["cartao"], fg=pal["tinta"],
                 font=("Segoe UI", 16, "bold")).pack(anchor="w", padx=14, pady=(14, 4))
        self._atividade = tk.Text(atividade, height=6, wrap="word", bg=pal["campo"], fg=pal["tinta"], insertbackground=pal["acento"], selectbackground=pal["acento_esc"],
                                  font=("Segoe UI", 10), state="disabled", relief="flat", padx=10, pady=10)
        self._atividade.pack(fill="both", expand=True, padx=14, pady=(4, 14))
        def _sem_borda(widget):
            try:
                if widget.winfo_class() in ("Button", "Text", "Entry"):
                    widget.configure(bd=0, highlightthickness=0)
            except Exception:
                pass
            for filho in widget.winfo_children():
                _sem_borda(filho)
        _sem_borda(app)
        self._mostrar_pagina("conversa")

    def _montar_whatsapp(self, pagina) -> None:
        """Automação segura: preparar -> conferir -> confirmar -> abrir pronto."""
        tk, ttk = self._tk, self._tk.ttk
        pal = self._pal
        tk.Label(pagina, text="💬  WhatsApp do Vértice", bg=pal["cartao"], fg=pal["tinta"],
                 font=("Segoe UI", 22, "bold")).pack(anchor="w", padx=24, pady=(22, 2))
        tk.Label(pagina, text="Eu preparo tudo, você confere número e texto, e só abre depois da sua confirmação. Nada é enviado sozinho.",
                 bg=pal["cartao"], fg=pal["cinza"], font=("Segoe UI", 11), wraplength=820, justify="left").pack(anchor="w", padx=24, pady=(0, 14))
        corpo = tk.Frame(pagina, bg=pal["cartao"]); corpo.pack(fill="both", expand=True, padx=24)
        esquerda = tk.Frame(corpo, bg=pal["cartao2"], highlightthickness=0)
        esquerda.grid(row=0, column=0, sticky="nsew", padx=(0, 12), ipadx=16, ipady=12)
        tk.Label(esquerda, text="1 · Para quem?", bg=pal["cartao2"], fg=pal["claro_txt"], font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(8, 4))
        self._whats_numero = ttk.Entry(esquerda, font=("Segoe UI", 13))
        self._whats_numero.pack(fill="x", ipady=7)
        tk.Label(esquerda, text="Número com DDD — o 55 do Brasil entra sozinho se faltar.", bg=pal["cartao2"], fg=pal["cinza"], font=("Segoe UI", 9)).pack(anchor="w", pady=(4, 12))
        tk.Label(esquerda, text="Modelos rápidos", bg=pal["cartao2"], fg=pal["claro_txt"], font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(0, 6))
        modelos = tk.Frame(esquerda, bg=pal["cartao2"]); modelos.pack(fill="x")
        for rotulo, texto in (("👋 Oi", "Oi! Tudo bem?"), ("🙏 Obrigado", "Muito obrigado pela ajuda de hoje! Qualquer coisa, é só chamar."),
                              ("⏰ Lembrete", "Passando para lembrar do que combinamos. Qualquer dúvida, me chama por aqui."),
                              ("✅ Confirmado", "Está confirmado! Te espero."), ("💬 Responder", "Recebi sua mensagem! Já te respondo direitinho.")):
            tk.Button(modelos, text=rotulo, relief="flat", bg=pal["campo"], fg=pal["tinta"],
                      activebackground=pal["acento_esc"], activeforeground="#FFFFFF", font=("Segoe UI", 10, "bold"),
                      padx=10, pady=7, highlightbackground=pal["borda"], highlightthickness=1,
                      command=lambda t=texto: self._whats_usar_modelo(t)).pack(side="left", padx=(0, 6), pady=3)
        tk.Label(esquerda, text="2 · Mensagem", bg=pal["cartao2"], fg=pal["claro_txt"], font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(14, 4))
        self._whats_msg = tk.Text(esquerda, height=7, wrap="word", bg=pal["campo"], fg=pal["tinta"],
                                  insertbackground=pal["acento"], relief="flat", font=("Segoe UI", 12), padx=12, pady=10)
        self._whats_msg.pack(fill="both", expand=True)
        direita = tk.Frame(corpo, bg=pal["campo"], highlightbackground=pal["acento"], highlightthickness=2)
        direita.grid(row=0, column=1, sticky="nsew", ipadx=16, ipady=12)
        corpo.columnconfigure(0, weight=3, uniform="whats")
        corpo.columnconfigure(1, weight=2, uniform="whats")
        corpo.rowconfigure(0, weight=1)
        tk.Label(direita, text="3 · Confira antes", bg=pal["campo"], fg=pal["claro_txt"], font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(8, 8))
        self._whats_previa = tk.Label(direita, text="Preencha ao lado e toque em “Preparar e conferir”.\n\n🔒 Rascunho só na memória por 5 minutos.\n👁 Eu não leio suas conversas.\n✋ Quem aperta enviar no WhatsApp é você.",
                                      bg=pal["cartao2"], fg=pal["tinta"], font=("Segoe UI", 11), justify="left", wraplength=320, padx=16, pady=16)
        self._whats_previa.pack(fill="both", expand=True)
        botoes = tk.Frame(pagina, bg=pal["cartao"]); botoes.pack(fill="x", padx=24, pady=16)
        tk.Button(botoes, text="Preparar e conferir", relief="flat", bg=pal["cartao2"], fg=pal["tinta"],
                  activebackground=pal["acento_esc"], activeforeground="#FFFFFF", font=("Segoe UI", 11, "bold"),
                  padx=18, pady=11, highlightbackground=pal["borda"], highlightthickness=1,
                  command=self._whats_preparar).pack(side="left")
        self._whats_confirmar_btn = tk.Button(botoes, text="Confirmar e abrir WhatsApp  ➤", relief="flat",
                  bg=pal["acento_esc"], fg="#FFFFFF", activebackground=pal["acento"], disabledforeground=pal["cinza"],
                  font=("Segoe UI", 11, "bold"), padx=18, pady=11, state="disabled", command=self._whats_confirmar)
        self._whats_confirmar_btn.pack(side="left", padx=10)
        tk.Button(botoes, text="Cancelar rascunho", relief="flat", bg=pal["cartao"], fg=pal["cinza"],
                  activebackground=pal["cartao2"], font=("Segoe UI", 10, "bold"), padx=14, pady=11,
                  command=self._whats_cancelar).pack(side="left")
        tk.Button(botoes, text="Abrir WhatsApp Web", relief="flat", bg=pal["cartao"], fg=pal["claro_txt"],
                  activebackground=pal["cartao2"], font=("Segoe UI", 10, "bold"), padx=14, pady=11,
                  command=lambda: self._comando("Abre o WhatsApp Web")).pack(side="right")

    def _whats_usar_modelo(self, texto: str) -> None:
        self._whats_msg.delete("1.0", "end"); self._whats_msg.insert("1.0", texto)
        self._whats_confirmar_btn.configure(state="disabled")

    def _whats_preparar(self) -> None:
        numero = self._whats_numero.get().strip()
        mensagem = self._whats_msg.get("1.0", "end").strip()
        def depois(resultado):
            if isinstance(resultado, dict):
                self._whats_previa.configure(text=str(resultado.get("mensagem") or "Não consegui preparar."))
                self._whats_confirmar_btn.configure(state="normal" if resultado.get("pronto") else "disabled")
        self._chamar_api("whatsapp_preparar", numero, mensagem, ao_voltar=depois)

    def _whats_confirmar(self) -> None:
        self._whats_confirmar_btn.configure(state="disabled")
        def depois(resultado):
            if isinstance(resultado, dict):
                self._whats_previa.configure(text=str(resultado.get("mensagem") or ""))
        self._chamar_api("whatsapp_confirmar", True, ao_voltar=depois)

    def _whats_cancelar(self) -> None:
        self._whats_confirmar_btn.configure(state="disabled")
        def depois(resultado):
            if isinstance(resultado, dict):
                self._whats_previa.configure(text=str(resultado.get("mensagem") or "Cancelado."))
        self._chamar_api("whatsapp_cancelar", ao_voltar=depois)

    def _mostrar_pagina(self, chave: str) -> None:
        self._pagina_atual = chave
        for nome, pagina in self._paginas.items():
            if nome == chave:
                pagina.lift()
        for nome, botao in self._nav_botoes.items():
            ativo = nome == chave
            botao.configure(bg=self._pal["cartao2"] if ativo else self._pal["campo"],
                            fg="#FFFFFF" if ativo else self._pal["cinza"])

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
        tk.Label(self._perm_frame, text="O que o Vértice pode fazer neste PC", bg=self._pal["cartao"], fg=self._pal["tinta"],
                 font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(0, 8))
        niveis = estado.get("niveis") or []
        if niveis:
            tk.Label(self._perm_frame, text="Arquivos:", bg=self._pal["cartao"], fg=self._pal["tinta"]).pack(anchor="w")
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
        self._perm_msg = tk.Label(self._perm_frame, text="", bg=self._pal["cartao"], fg=self._pal["cinza"], wraplength=640)
        self._perm_msg.pack(anchor="w")

    # ------------------------------------------------------------------ aparência
    def _estilizar(self) -> None:
        pal = self._pal
        estilo = self._estilo
        try:
            estilo.theme_use("clam")
        except Exception:  # noqa: BLE001
            pass
        estilo.configure("TButton", font=("Segoe UI", 10, "bold"), padding=(16, 9),
                         background=pal["cartao2"], foreground=pal["tinta"],
                         bordercolor=pal["borda"], focusthickness=0)
        estilo.map("TButton", background=[("active", pal["acento_claro"])],
                   foreground=[("active", pal["tinta"])])
        estilo.configure("Verde.TButton", background=pal["acento_esc"], foreground="#FFFFFF",
                         bordercolor=pal["acento"])
        estilo.map("Verde.TButton", background=[("active", pal["acento"])])
        estilo.configure("TLabel", background=pal["fundo"], foreground=pal["tinta"],
                         font=("Segoe UI", 10))
        estilo.configure("Cartao.TLabel", background=pal["cartao"])
        for nome in ("TCheckbutton", "TRadiobutton"):
            estilo.configure(nome, background=pal["cartao"], foreground=pal["tinta"],
                             indicatorbackground=pal["cartao2"], indicatorforeground=pal["acento"])
            estilo.map(nome, background=[("active", pal["cartao"])])
        estilo.configure("TEntry", fieldbackground=pal["campo"], foreground=pal["tinta"],
                         insertcolor=pal["acento"], bordercolor=pal["borda"], padding=(12, 9))
        estilo.configure("TCombobox", fieldbackground=pal["campo"], foreground=pal["tinta"],
                         background=pal["cartao2"], bordercolor=pal["borda"], padding=6)
        estilo.configure("Horizontal.TScale", background=pal["cartao"],
                         troughcolor=pal["campo"], bordercolor=pal["borda"])
        estilo.configure("TNotebook", background=pal["fundo"], bordercolor=pal["borda"],
                         tabmargins=(2, 6, 2, 0))
        estilo.configure("TNotebook.Tab", background=pal["campo"], foreground=pal["cinza"],
                         font=("Segoe UI", 10, "bold"), padding=(14, 8), bordercolor=pal["borda"])
        estilo.map("TNotebook.Tab", background=[("selected", pal["acento_esc"])],
                   foreground=[("selected", "#FFFFFF")])
        estilo.configure("Horizontal.TProgressbar", background=pal["acento"],
                         troughcolor=pal["campo"], bordercolor=pal["borda"], thickness=8)

    def _aplicar_tema(self, tema: str, salvar: bool = True) -> None:
        if tema not in PALETAS:
            return
        velha = dict(self._pal)
        self._tema = tema
        self._pal = dict(PALETAS[tema])
        mapa = {velha[k]: self._pal[k] for k in velha if velha[k] != self._pal[k]}

        def repintar(widget) -> None:
            for opcao in ("bg", "fg", "highlightbackground", "insertbackground",
                          "selectbackground", "activebackground", "activeforeground"):
                try:
                    atual = str(widget.cget(opcao))
                except Exception:  # noqa: BLE001
                    continue
                if atual in mapa:
                    try:
                        widget.configure(**{opcao: mapa[atual]})
                    except Exception:  # noqa: BLE001
                        pass
            for filho in widget.winfo_children():
                repintar(filho)

        repintar(self._root)
        self._root.configure(bg=self._pal["fundo"])
        self._estilizar()
        if salvar:
            self._chamar_api("salvar_preferencias", {"tema_cor": tema})

    def _secao(self, pai, titulo: str, dica: str = ""):
        tk = self._tk
        tk.Label(pai, text=titulo, bg=self._pal["cartao"], fg=self._pal["tinta"],
                 font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=12, pady=(14, 2))
        if dica:
            tk.Label(pai, text=dica, bg=self._pal["cartao"], fg=self._pal["cinza"],
                     font=("Segoe UI", 9), wraplength=700, justify="left").pack(anchor="w", padx=12)
        quadro = tk.Frame(pai, bg=self._pal["cartao"])
        quadro.pack(fill="x", padx=12, pady=6)
        return quadro

    def _montar_aparencia(self, aba) -> None:
        tk, ttk = self._tk, self._tk.ttk
        pal = self._pal
        rolagem = tk.Canvas(aba, bg=pal["cartao"], highlightthickness=0)
        barra_rol = ttk.Scrollbar(aba, orient="vertical", command=rolagem.yview)
        rolagem.configure(yscrollcommand=barra_rol.set)
        barra_rol.pack(side="right", fill="y")
        rolagem.pack(side="left", fill="both", expand=True)
        corpo = tk.Frame(rolagem, bg=pal["cartao"])
        janela = rolagem.create_window((0, 0), window=corpo, anchor="nw")
        corpo.bind("<Configure>", lambda _e: rolagem.configure(scrollregion=rolagem.bbox("all")))
        rolagem.bind("<Configure>", lambda e: rolagem.itemconfigure(janela, width=e.width))
        rolagem.bind_all("<MouseWheel>",
                         lambda e: rolagem.yview_scroll(int(-e.delta / 120) or (-1 if e.delta > 0 else 1), "units")
                         if getattr(self, "_pagina_atual", "") == "aparencia" else None)

        tk.Label(corpo, text="Deixe o Vértice com a sua cara", bg=pal["cartao"], fg=pal["tinta"],
                 font=("Segoe UI", 15, "bold")).pack(anchor="w", padx=12, pady=(12, 0))
        self._aparencia_msg = tk.Label(corpo, text="Tudo aqui salva sozinho e vale na hora.",
                                       bg=pal["cartao"], fg=pal["claro_txt"],
                                       font=("Segoe UI", 10, "bold"), wraplength=700, justify="left")
        self._aparencia_msg.pack(anchor="w", padx=12, pady=4)

        # Temas de cor
        quadro = self._secao(corpo, "Tema de cor", "Verde Vértice é o oficial. Toque num tema e a janela inteira muda.")
        for i, tema in enumerate(("verde",) + tuple(t for t in preferencias.TEMAS_COR if t != "verde")):
            cor = PALETAS[tema]["acento"]
            botao = tk.Button(quadro, text="●  " + TEMAS_ROTULOS.get(tema, tema),
                              bg=PALETAS[tema]["cartao2"], fg=PALETAS[tema]["tinta"],
                              activebackground=PALETAS[tema]["acento_esc"], activeforeground="#FFFFFF",
                              relief="flat", font=("Segoe UI", 10, "bold"), padx=10, pady=7,
                              command=lambda t=tema: self._aplicar_tema(t))
            botao.grid(row=i // 3, column=i % 3, sticky="ew", padx=4, pady=4)
            quadro.columnconfigure(i % 3, weight=1)

        # Visuais / perfis do orbe
        quadro = self._secao(corpo, "Visual do orbe", "São os 21 perfis bonitões de antes, desenhados leves aqui na janela.")
        self._visual_var = tk.StringVar(value=self._visual)
        for i, visual in enumerate(preferencias.VISUAIS):
            ttk.Radiobutton(quadro, text=VISUAIS_ROTULOS.get(visual, visual), value=visual,
                            variable=self._visual_var,
                            command=lambda v=visual: self._escolher_visual(v)).grid(
                                row=i // 4, column=i % 4, sticky="w", padx=6, pady=3)

        # Perfis de voz prontos
        quadro = self._secao(corpo, "Perfil de voz", "Um toque e ele já fala nesse estilo. Ouça a amostra antes, se quiser.")
        self._perfil_var = tk.StringVar(value=str(self._cfg.get("perfil_voz") or ""))
        perfis = self._cfg.get("perfis_voz") or []
        for i, perfil in enumerate(perfis):
            linha = tk.Frame(quadro, bg=pal["cartao"])
            linha.pack(fill="x", pady=2)
            ttk.Radiobutton(linha, text=f"{perfil.get('nome', perfil.get('id'))} — {perfil.get('descricao', '')}",
                            value=perfil.get("id", ""), variable=self._perfil_var,
                            command=lambda p=perfil: self._escolher_perfil(p)).pack(side="left")
            ttk.Button(linha, text="Ouvir", command=lambda v=perfil.get("voz", ""): self._ouvir_voz(v)).pack(side="right")

        # Vozes avulsas
        quadro = self._secao(corpo, "Vozes", "As 30 vozes do Gemini. Escolher uma voz avulsa limpa o perfil.")
        vozes = self._cfg.get("vozes") or []
        self._vozes_map = {f"{v.get('id')} — {v.get('descricao', '')}": v.get("id") for v in vozes}
        atual = str(self._cfg.get("voz") or "Charon")
        rotulo_atual = next((r for r, i in self._vozes_map.items() if i == atual), "")
        self._voz_var = tk.StringVar(value=rotulo_atual)
        combo = ttk.Combobox(quadro, textvariable=self._voz_var, values=list(self._vozes_map),
                             state="readonly", width=52, font=("Segoe UI", 10))
        combo.pack(side="left", fill="x", expand=True)
        ttk.Button(quadro, text="Ouvir", command=lambda: self._ouvir_voz(
            self._vozes_map.get(self._voz_var.get(), ""))).pack(side="left", padx=6)
        ttk.Button(quadro, text="Usar esta voz", style="Verde.TButton",
                   command=self._escolher_voz).pack(side="left")

        # Pessoinha editável
        quadro = self._secao(corpo, "Pessoinha", "Roupa, cabelo e gesto do boneco do orbe (visual Pessoinha).")
        tk.Label(quadro, text="Cor da roupa:", bg=pal["cartao"], fg=pal["tinta"]).pack(side="left")
        for cor in ("#15803D", "#2363EB", "#7E22CE", "#B91C1C", "#EA580C", "#BE185D"):
            tk.Button(quadro, bg=cor, activebackground=cor, relief="flat", width=3,
                      command=lambda c=cor: self._salvar_pessoinha("roupa_cor", c)).pack(side="left", padx=3)
        linha = tk.Frame(corpo, bg=pal["cartao"])
        linha.pack(fill="x", padx=12, pady=4)
        self._pessoinha_vars = {}
        for chave, rotulo in (("roupa_estilo", "Roupa"), ("cabelo", "Cabelo"), ("gesto", "Gesto")):
            tk.Label(linha, text=rotulo + ":", bg=pal["cartao"], fg=pal["tinta"]).pack(side="left", padx=(0, 4))
            var = tk.StringVar(value=str(self._pessoinha.get(chave) or preferencias.PESSOINHA_OPCOES[chave][0]))
            self._pessoinha_vars[chave] = var
            caixa = ttk.Combobox(linha, textvariable=var, values=list(preferencias.PESSOINHA_OPCOES[chave]),
                                 state="readonly", width=11)
            caixa.pack(side="left", padx=(0, 10))
            caixa.bind("<<ComboboxSelected>>",
                       lambda _e, c=chave, v=var: self._salvar_pessoinha(c, v.get()))

        # Barrinha do topo configurável
        quadro = self._secao(corpo, "Barrinha do topo",
                             "A telinha que fica no topo: passe o mouse e ela abre o painel; "
                             "tire o mouse e ela recolhe. Dá pra arrastar a barrinha pra onde quiser.")
        self._barra_ligada_var = tk.BooleanVar(value=self._cfg.get("modo_barrinha", True) is not False)
        ttk.Checkbutton(quadro, text="Nascer como barrinha no topo", variable=self._barra_ligada_var).pack(anchor="w")
        self._barra_hover_var = tk.BooleanVar(value=self._barrinha_hover)
        ttk.Checkbutton(quadro, text="Passar o mouse abre o painel (hover)",
                        variable=self._barra_hover_var).pack(anchor="w")
        self._barra_escalas = {}
        for chave, rotulo, minimo, maximo, valor in (
            ("barrinha_abrir_ms", "Tempo pra abrir no hover (ms)", 0, 1000, self._barrinha_abrir_ms),
            ("barrinha_fechar_ms", "Tempo pra recolher ao tirar o mouse (ms)", 200, 3000, self._barrinha_fechar_ms),
            ("barrinha_largura", "Largura da barrinha (px)", 360, 680, self._barrinha_largura),
        ):
            linha = tk.Frame(quadro, bg=pal["cartao"])
            linha.pack(fill="x", pady=3)
            tk.Label(linha, text=rotulo, bg=pal["cartao"], fg=pal["tinta"], width=42,
                     anchor="w").pack(side="left")
            var = tk.IntVar(value=int(valor))
            self._barra_escalas[chave] = var
            rotulo_valor = tk.Label(linha, text=str(int(valor)), bg=pal["cartao"],
                                    fg=pal["claro_txt"], font=("Segoe UI", 10, "bold"), width=6)
            ttk.Scale(linha, from_=minimo, to=maximo, variable=var,
                      command=lambda v, r=rotulo_valor: r.configure(text=str(int(float(v))))).pack(
                          side="left", fill="x", expand=True)
            rotulo_valor.pack(side="left")
        linha = tk.Frame(quadro, bg=pal["cartao"])
        linha.pack(fill="x", pady=4)
        tk.Label(linha, text="Posição:", bg=pal["cartao"], fg=pal["tinta"]).pack(side="left", padx=(0, 6))
        self._barra_pos_var = tk.StringVar(value=self._barrinha_posicao)
        for pos, rotulo in (("centro", "Centro"), ("esquerda", "Esquerda"),
                            ("direita", "Direita"), ("livre", "Onde eu arrastar")):
            ttk.Radiobutton(linha, text=rotulo, value=pos, variable=self._barra_pos_var).pack(side="left", padx=4)
        linha = tk.Frame(quadro, bg=pal["cartao"])
        linha.pack(fill="x", pady=6)
        ttk.Button(linha, text="Salvar barrinha", style="Verde.TButton",
                   command=self._salvar_barrinha).pack(side="left")
        ttk.Button(linha, text="Testar barrinha agora",
                   command=lambda: (self._salvar_barrinha(), self._aplicar_modo("mini"))).pack(side="left", padx=6)
        tk.Label(corpo, text="", bg=pal["cartao"]).pack(pady=8)

    def _escolher_visual(self, visual: str) -> None:
        self._visual = visual
        self._chamar_api("salvar_visual", visual)

    def _escolher_perfil(self, perfil: dict) -> None:
        self._chamar_api("salvar_preferencias", {"perfil_voz": perfil.get("id", "")})

    def _escolher_voz(self) -> None:
        voz = self._vozes_map.get(self._voz_var.get(), "")
        if voz:
            self._perfil_var.set("")
            self._chamar_api("salvar_preferencias", {"voz": voz, "perfil_voz": ""})

    def _ouvir_voz(self, voz: str) -> None:
        if not voz:
            return
        self._aparencia_msg.configure(text=f"Gerando a amostra da voz {voz}…")
        self._chamar_api("amostra_voz", voz)

    def _tocar_amostra(self, dados: str) -> None:
        import base64
        try:
            bruto = base64.b64decode(dados.split(",", 1)[-1])
        except Exception:  # noqa: BLE001
            return
        try:
            import winsound

            winsound.PlaySound(bruto, winsound.SND_MEMORY | winsound.SND_ASYNC)
            self._aparencia_msg.configure(text="Tocando a amostra…")
            return
        except Exception:  # noqa: BLE001 - fora do Windows, tenta tocador do sistema
            pass
        try:
            import subprocess
            import tempfile

            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as arq:
                arq.write(bruto)
                caminho = arq.name
            for tocador in ("paplay", "aplay", "ffplay"):
                try:
                    subprocess.Popen([tocador, caminho], stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
                    break
                except Exception:  # noqa: BLE001
                    continue
        except Exception:  # noqa: BLE001
            logger.debug("sem tocador para a amostra", exc_info=True)

    def _salvar_pessoinha(self, chave: str, valor: str) -> None:
        self._pessoinha[chave] = valor
        dados = dict(preferencias.PESSOINHA_PADRAO)
        dados.update({k: v for k, v in self._pessoinha.items() if v})
        self._pessoinha = dados
        self._visual = "pessoinha"
        if hasattr(self, "_visual_var"):
            self._visual_var.set("pessoinha")
        self._chamar_api("salvar_preferencias", {"pessoinha": dados})
        self._chamar_api("salvar_visual", "pessoinha")

    def _salvar_barrinha(self) -> None:
        self._barrinha_hover = bool(self._barra_hover_var.get())
        self._barrinha_abrir_ms = int(self._barra_escalas["barrinha_abrir_ms"].get())
        self._barrinha_fechar_ms = int(self._barra_escalas["barrinha_fechar_ms"].get())
        self._barrinha_largura = int(self._barra_escalas["barrinha_largura"].get())
        self._barrinha_posicao = self._barra_pos_var.get()
        self._chamar_api("salvar_preferencias", {
            "modo_barrinha": bool(self._barra_ligada_var.get()),
            "barrinha_hover": self._barrinha_hover,
            "barrinha_abrir_ms": self._barrinha_abrir_ms,
            "barrinha_fechar_ms": self._barrinha_fechar_ms,
            "barrinha_largura": self._barrinha_largura,
            "barrinha_posicao": self._barrinha_posicao,
        })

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
            if nome == "atualizar_agora" and not resultado.get("fechar"):
                self._atualizando = False
                if hasattr(self, "_btn_atualizar"):
                    self._btn_atualizar.configure(state="normal", text="Atualizar agora")
                if hasattr(self, "_btn_verificar"):
                    self._btn_verificar.configure(state="normal")
            return
        if nome in ("salvar_preferencias", "salvar_visual"):
            if hasattr(self, "_aparencia_msg"):
                self._aparencia_msg.configure(text=mensagem or "Salvo! Já vale agora.")
            return
        if nome == "amostra_voz":
            if resultado.get("ok") and resultado.get("dados"):
                self._tocar_amostra(str(resultado["dados"]))
            elif hasattr(self, "_aparencia_msg"):
                self._aparencia_msg.configure(text=mensagem or "Não consegui gerar a amostra.")
            return
        if nome == "salvar_permissoes":
            self._perm_msg.configure(text=mensagem or "Permissões salvas.")
            return
        if mensagem:
            self._escrever_conversa(mensagem)

    def _atualizar_agora(self) -> None:
        """Um clique: checa a release oficial, baixa, confere, instala na mesma
        pasta em silencio e reabre. Sem clique duplo enquanto trabalha."""
        if self._atualizando:
            return
        self._atualizando = True
        self._mostrar_pagina("config")
        for btn, texto in ((getattr(self, "_btn_atualizar", None), "Baixando atualização…"),
                           (getattr(self, "_btn_verificar", None), None)):
            if btn is not None:
                btn.configure(state="disabled", **({"text": texto} if texto else {}))
        if hasattr(self, "_config_msg"):
            self._config_msg.configure(
                text="Procurando atualização… se houver versão nova, baixo, instalo "
                     "na mesma pasta e o Vértice reabre sozinho.")
        self._chamar_api("atualizar_agora")

    def _enviar_chat(self) -> None:
        texto = self._chat.get().strip()
        if not texto or texto == getattr(self, "_chat_placeholder", ""):
            return
        self._chat.delete(0, "end")
        self._escrever_conversa(f"Você: {texto}")
        self._chamar_api("enviar_texto", texto)

    def _comando(self, texto: str) -> None:
        self._mostrar_pagina("conversa")
        self._escrever_conversa(f"Você: {texto}")
        self._chamar_api("enviar_texto", texto)

    def _resumo(self) -> None:
        self._escrever_conversa("Preparando o resumo do dia…")
        self._chamar_api("briefing_dia")

    def _alternar_mudo(self) -> None:
        self._mutado = not self._mutado
        self._btn_mudo.configure(text="🔇" if self._mutado else "🎙")
        if hasattr(self, "_btn_mudo_lado"):
            self._btn_mudo_lado.configure(text="🔇 Mudo" if self._mutado else "🎙 Mudo",
                                          bg="#7F1D1D" if self._mutado else self._pal["cartao2"])
        self._chamar_api("microfone_mutar", self._mutado)

    def _alternar_camera(self) -> None:
        self._camera_ligada = not self._camera_ligada
        self._btn_camera.configure(text="📷●" if self._camera_ligada else "📷")
        if hasattr(self, "_btn_camera_lado"):
            self._btn_camera_lado.configure(text="📷 Ligada" if self._camera_ligada else "📷 Câmera",
                                            bg=self._pal["acento_esc"] if self._camera_ligada else self._pal["cartao2"])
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
        pal = self._pal
        cv.delete("all")
        c = tam / 2
        pulso = 3 * math.sin(self._fase / 3)
        ativo = self._estado in ("listening", "speaking", "thinking")
        visual = self._visual or "galaxia"
        # anéis base (todos os visuais)
        for r, cor, larg in ((c-4, pal["borda"], 2), (c-12, pal["acento_esc"], 2),
                             (c-20+pulso, pal["acento"], 3)):
            cv.create_oval(c-r, c-r, c+r, c+r, outline=cor, width=larg)
        ini = (self._fase * 24) % 360
        cv.create_arc(c-(c-8), c-(c-8), c+(c-8), c+(c-8), start=ini, extent=110,
                      outline=pal["claro_txt"], width=4, style="arc")
        cv.create_arc(c-(c-16), c-(c-16), c+(c-16), c+(c-16), start=ini+180, extent=70,
                      outline=LARANJA, width=3, style="arc")
        # brilho/vidro: halos concêntricos simulando gradiente (leve, sem GPU)
        for k in range(6, 0, -1):
            r = c - 2 - k * 3
            cor = pal["acento_claro"] if k % 2 else pal["cartao2"]
            cv.create_oval(c-r, c-r, c+r, c+r, fill=cor, outline="")
        # marcas de relógio ao redor (cara de reator premium)
        for i in range(36):
            ang = math.radians(i * 10 + self._fase * 2)
            r1, r2 = c - 6, c - (13 if i % 3 == 0 else 9)
            cv.create_line(c + r1 * math.cos(ang), c + r1 * math.sin(ang),
                           c + r2 * math.cos(ang), c + r2 * math.sin(ang),
                           fill=pal["acento"] if i % 3 == 0 else pal["borda"], width=2)
        raio = c - 24
        if visual in ("galaxia", "nebula", "estrelas", "cometa"):
            for i in range(42):
                ang = i * 2.399 + self._fase * 0.02
                dist = raio * ((i * 37 % 100) / 100) ** 0.7
                x, y = c + dist * math.cos(ang), c + dist * math.sin(ang)
                tam_p = 1 + (i % 3)
                cor = pal["claro_txt"] if i % 4 else LARANJA
                cv.create_oval(x-tam_p, y-tam_p, x+tam_p, y+tam_p, fill=cor, outline="")
            if visual == "cometa":
                ang = math.radians(ini)
                x, y = c + raio * math.cos(ang), c + raio * math.sin(ang)
                cv.create_line(c, c, x, y, fill=pal["claro_txt"], width=3)
                cv.create_oval(x-4, y-4, x+4, y+4, fill="#FFFFFF", outline="")
        elif visual in ("onda", "mar", "aurora"):
            for k in range(3):
                pontos = []
                for i in range(25):
                    x = c - raio + 2 * raio * i / 24
                    y = c + (k - 1) * tam * 0.11 + math.sin(i / 3 + self._fase / 2 + k) * tam * 0.05
                    pontos += [x, y]
                cv.create_line(*pontos, fill=(pal["acento"], pal["claro_txt"], LARANJA)[k],
                               width=3, smooth=True)
        elif visual in ("cristal", "prisma"):
            pontos = []
            for i in range(6):
                ang = math.radians(60 * i + self._fase * 4)
                pontos += [c + raio * math.cos(ang), c + raio * math.sin(ang)]
            cv.create_polygon(*pontos, outline=pal["acento"], fill=pal["acento_claro"], width=3)
            for i in range(6):
                cv.create_line(c, c, pontos[2*i], pontos[2*i+1], fill=pal["claro_txt"], width=1)
        elif visual in ("globo", "esfera", "holograma", "mapa"):
            for f in (0.35, 0.7, 1.0):
                cv.create_oval(c-raio*f, c-raio, c+raio*f, c+raio, outline=pal["acento"], width=1)
                cv.create_oval(c-raio, c-raio*f, c+raio, c+raio*f, outline=pal["acento"], width=1)
        elif visual in ("reator", "cortex", "cerebro", "codigo"):
            for i in range(8):
                ang = math.radians(45 * i + self._fase * 6)
                cv.create_line(c + raio*0.35*math.cos(ang), c + raio*0.35*math.sin(ang),
                               c + raio*math.cos(ang), c + raio*math.sin(ang),
                               fill=pal["acento"], width=3)
            if visual == "codigo":
                cv.create_text(c, c, text="</>", fill=pal["claro_txt"],
                               font=("Consolas", max(10, tam//6), "bold"))
        elif visual in ("aneis", "duplo", "aura"):
            for k, f in enumerate((0.55, 0.8, 1.0)):
                r = raio * f + (pulso if k == 2 else 0)
                cv.create_oval(c-r, c-r*0.55, c+r, c+r*0.55,
                               outline=(pal["acento"], pal["claro_txt"], LARANJA)[k], width=3)
        if visual == "pessoinha":
            self._desenhar_pessoinha(cv, tam, c, ativo)
        elif visual != "codigo":
            for k in range(5, 0, -1):
                r = tam * 0.15 * k / 5
                cor = (pal["acento"], pal["acento_esc"], pal["acento_claro"],
                       pal["cartao2"], pal["campo"])[5 - k]
                cv.create_oval(c-r, c-r, c+r, c+r, fill=cor, outline="")
            cv.create_oval(c-tam*0.15, c-tam*0.15, c+tam*0.15, c+tam*0.15,
                           outline=pal["claro_txt"], width=2)
            cv.create_text(c, c, text="V", fill="#FFFFFF",
                           font=("Segoe UI", max(12, tam//5), "bold"))
            if ativo:  # onda de voz embaixo do núcleo
                for i in range(9):
                    h = 4 + abs(math.sin(self._fase / 2 + i)) * tam * 0.05
                    x = c + (i - 4) * tam * 0.045
                    cv.create_line(x, c + tam*0.24 - h/2, x, c + tam*0.24 + h/2,
                                   fill=pal["claro_txt"], width=3, capstyle="round")

    def _desenhar_boneco_vertice(self, cv, cx: float, cy: float) -> None:
        """Figura séria do Vértice: holograma de partículas formando um
        guardião angular (sem fofura: sem bochecha, cachecol ou tênis)."""
        import math
        pal = self._pal
        ativo = self._estado in ("listening", "speaking", "thinking")
        bob = math.sin(self._fase / 3.0) * (2 if ativo else 1)
        cy += bob
        verde, claro = pal["acento"], pal["claro_txt"]
        # plataforma holográfica + anéis de projeção
        for rx, ry, cor, larg in ((88,18,pal["borda"],2),(68,13,verde,2),(44,8,claro,1)):
            cv.create_oval(cx-rx, cy+88-ry, cx+rx, cy+88+ry, outline=cor, width=larg)
        for i in range(24):
            a=math.radians(i*15+self._fase*2)
            x,y=cx+80*math.cos(a),cy+88+15*math.sin(a)
            cv.create_oval(x-1.5,y-1.5,x+1.5,y+1.5,fill=claro if i%4 else LARANJA,outline="")
        # contorno angular da figura (cabeça, ombros, torso, braços)
        seg=[((-30,-78),(30,-78)),((30,-78),(42,-38)),((42,-38),(24,-14)),((24,-14),(-24,-14)),
             ((-24,-14),(-42,-38)),((-42,-38),(-30,-78)),((-24,-14),(-58,8)),((-58,8),(-70,58)),
             ((-70,58),(-54,64)),((-54,64),(-38,22)),((24,-14),(58,8)),((58,8),(70,58)),
             ((70,58),(54,64)),((54,64),(38,22)),((-38,22),(-28,82)),((-28,82),(28,82)),
             ((28,82),(38,22)),((-58,8),(58,8))]
        # linhas-guia finas
        for (x1,y1),(x2,y2) in seg:
            cv.create_line(cx+x1,cy+y1,cx+x2,cy+y2,fill=pal["acento_esc"],width=1)
        # partículas formando a figura (determinísticas, tremulam leve)
        n=0
        for (x1,y1),(x2,y2) in seg:
            dist=math.hypot(x2-x1,y2-y1); passos=max(4,int(dist/5))
            for i in range(passos+1):
                t=i/passos; n+=1
                jx=math.sin(n*12.9898+self._fase*0.35)*1.6
                jy=math.cos(n*7.233+self._fase*0.3)*1.6
                x,y=cx+x1+(x2-x1)*t+jx,cy+y1+(y2-y1)*t+jy
                r=1.1+(n%3)*0.55
                cor=LARANJA if n%23==0 else (claro if n%4==0 else verde)
                cv.create_oval(x-r,y-r,x+r,y+r,fill=cor,outline="")
        # preenchimento interno esparso: poeira dentro do torso/cabeça
        for i in range(90):
            fx=math.sin(i*39.7)*0.5+math.sin(i*11.3)*0.5
            fy=(i*37%100)/100
            y=-72+fy*148
            larg=34 if y<-14 else 30+18*math.sin((y+14)/96*math.pi)
            x=fx*larg
            if abs(x)<7 and 18<y<58: continue
            r=0.8+(i%2)*0.5
            cv.create_oval(cx+x-r,cy+y-r,cx+x+r,cy+y+r,fill=pal["acento_esc"] if i%3 else claro,outline="")
        # crista em V séria + visor angular
        cv.create_line(cx-24,cy-80,cx,cy-98,cx+24,cy-80,fill=claro,width=3,capstyle="round",joinstyle="round")
        cv.create_polygon(cx-34,cy-58,cx+34,cy-58,cx+26,cy-24,cx-26,cy-24,outline=verde,fill="#04120A",width=2)
        # olhos: fendas horizontais firmes (piscam raro)
        pisca=(self._fase%42) in (0,)
        for dx in (-16,16):
            if pisca:
                cv.create_line(cx+dx-9,cy-42,cx+dx+9,cy-42,fill=claro,width=2,capstyle="round")
            else:
                cv.create_line(cx+dx-10,cy-44,cx+dx+10,cy-44,fill=claro,width=4,capstyle="round")
                cv.create_oval(cx+dx-2,cy-46,cx+dx+2,cy-42,fill="#FFFFFF",outline="")
        # boca: linha de voz séria / onda ao falar
        if self._estado=="speaking":
            pts=[]
            for i in range(13):
                pts+=[cx-18+i*3,cy-30+math.sin(i*1.4+self._fase)*3]
            cv.create_line(*pts,fill=LARANJA,width=2,smooth=True)
        elif self._estado=="thinking":
            cv.create_line(cx-8,cy-30,cx+8,cy-30,fill=claro,width=2,capstyle="round")
        else:
            cv.create_line(cx-12,cy-30,cx+12,cy-30,fill=pal["cinza"],width=2,capstyle="round")
        # núcleo V no peito (diamante de energia)
        pulso=1+0.08*math.sin(self._fase/2)
        cv.create_polygon(cx,cy+16,cx+15*pulso,cy+38,cx,cy+62,cx-15*pulso,cy+38,outline=LARANJA,fill="#0A2415",width=2)
        cv.create_text(cx,cy+39,text="V",fill="#FFFFFF",font=("Segoe UI",17,"bold"))
        # ombreiras angulares + asas de energia (guardião sério, sem fofura)
        for s in (-1,1):
            cv.create_polygon(cx+s*24,cy-16,cx+s*72,cy-34,cx+s*86,cy-6,cx+s*58,cy+12,cx+s*36,cy+2,outline=verde,fill="#071A0F",width=2)
            for k in range(3):
                cv.create_line(cx+s*(40+k*12),cy-24+k*8,cx+s*(96+k*16),cy-52+k*22,fill=pal["acento_esc"],width=2,capstyle="round")
                cv.create_oval(cx+s*(96+k*16)-2,cy-52+k*22-2,cx+s*(96+k*16)+2,cy-52+k*22+2,fill=claro,outline="")
        # escudo de segurança no peito (modo seguro visível)
        cv.create_polygon(cx+34,cy+30,cx+48,cy+36,cx+48,cy+52,cx+34,cy+64,cx+20,cy+52,cx+20,cy+36,outline=claro,fill="#0A2415",width=2)
        cv.create_text(cx+34,cy+47,text="✓",fill=claro,font=("Segoe UI",13,"bold"))
        # scanlines holográficas atravessando a figura
        for k in range(5):
            y=cy-66+((self._fase*3+k*34)%160)
            cv.create_line(cx-58,y,cx+58,y,fill=pal["acento_esc"],width=1)

    def _desenhar_hero(self) -> None:
        """1.1.0 (mesma versão, interface refeita comparando com as outras
        IAs): fundo neutro, boneco no centro dentro de anel de luz, saudação
        grande centralizada, um acento só — como ChatGPT/Gemini/Copilot."""
        import datetime
        import math
        cv, pal = self._hero, self._pal
        w = max(cv.winfo_width(), 640); h = 286
        cv.delete("all")
        cx = w // 2
        ativo = self._estado in ("listening", "speaking", "thinking")
        # brilho radial suave atrás do boneco
        for r, cor in ((132, pal["campo"]), (104, pal["acento_claro"]), (78, pal["cartao2"])):
            cv.create_oval(cx-r, 118-r, cx+r, 118+r, fill=cor, outline="")
        ini = (self._fase * (14 if self._estado == "thinking" else 5)) % 360
        cv.create_arc(cx-96, 22, cx+96, 214, start=ini, extent=130,
                      outline=pal["acento"], width=3, style="arc")
        cv.create_arc(cx-96, 22, cx+96, 214, start=ini+210, extent=55,
                      outline=LARANJA, width=3, style="arc")
        for i in range(34):
            ang = i * 2.399 + self._fase * 0.008
            dist = 84 + (i * 29 % 40)
            x, y = cx + dist * math.cos(ang), 118 + dist * 0.9 * math.sin(ang)
            t = 1 + (i % 2)
            cv.create_oval(x-t, y-t, x+t, y+t, fill=pal["claro_txt"] if i % 5 else LARANJA, outline="")
        antes = set(cv.find_all())
        self._desenhar_boneco_vertice(cv, cx, 116)
        for item in set(cv.find_all()) - antes:
            cv.scale(item, cx, 116, 0.86, 0.86)
        agora = datetime.datetime.now()
        hora = agora.hour
        saudacao = "Bom dia" if hora < 12 else "Boa tarde" if hora < 18 else "Boa noite"
        cv.create_text(cx, 232, text=f"{saudacao}, eu sou o Vértice",
                       fill=pal["tinta"], font=("Segoe UI", 24, "bold"))
        estado = ESTADOS.get(self._estado, "")
        cv.create_text(cx, 262, text=f"● {estado}  ·  {agora.strftime('%d/%m · %H:%M')}  ·  249 funções, leve e grátis",
                       fill=pal["cinza"], font=("Segoe UI", 11))
        if ativo:
            for i in range(11):
                hh = 4 + abs(math.sin(self._fase / 2 + i)) * 13
                x = cx + (i - 5) * 13
                cv.create_line(x, 202 - hh/2, x, 202 + hh/2,
                               fill=pal["claro_txt"], width=4, capstyle="round")

    def _desenhar_pessoinha(self, cv, tam: int, c: float, ativo: bool) -> None:
        pal = self._pal
        pele = str(self._pessoinha.get("pele") or "#F2C29B")
        roupa = str(self._pessoinha.get("roupa_cor") or pal["acento_esc"])
        cabelo = str(self._pessoinha.get("cabelo") or "espetado")
        r = tam * 0.16
        cv.create_oval(c-r, c-r-6, c+r, c+r-6, fill=pele, outline="")
        if cabelo != "careca":
            cor_cabelo = LARANJA if cabelo == "bone" else "#173B24"
            cv.create_arc(c-r, c-r-8, c+r, c+r-4, start=0, extent=180, fill=cor_cabelo, outline="")
            if cabelo == "espetado":
                for dx in (-r*0.6, 0, r*0.6):
                    cv.create_line(c+dx, c-r-4, c+dx*1.3, c-r-14, fill=cor_cabelo, width=4,
                                   capstyle="round")
        pisca = (self._fase % 28) in (0, 1)
        for dx in (-r*0.38, r*0.38):
            if pisca:
                cv.create_line(c+dx-3, c-4, c+dx+3, c-4, fill="#102016", width=2)
            else:
                cv.create_oval(c+dx-3, c-7, c+dx+3, c-1, fill="#102016", outline="")
        if self._estado == "speaking":
            cv.create_oval(c-5, c+4, c+5, c+12, fill="#7A3B2E", outline="")
        else:
            cv.create_arc(c-7, c, c+7, c+12, start=200, extent=140, outline="#7A3B2E",
                          width=2, style="arc")
        corpo = tam * 0.20
        cv.create_oval(c-corpo, c+r-8, c+corpo, c+corpo+r+16, fill=roupa, outline="")
        cv.create_text(c, c+r+12, text="V", fill="#FFFFFF",
                       font=("Segoe UI", max(9, tam//9), "bold"))
        onda = 6 if ativo else 0
        cv.create_line(c-corpo, c+r+8, c-corpo-10, c+r-2-onda, fill=pele, width=5,
                       capstyle="round")
        cv.create_line(c+corpo, c+r+8, c+corpo+10,
                       c+r-2-(onda if self._fase % 2 else 0), fill=pele, width=5,
                       capstyle="round")

    def _animar(self) -> None:
        if self._fechando:
            return
        self._fase += 1
        try:
            if self._modo == "mini":
                self._desenhar_orbe(self._orbe_barra, 62)
            else:
                self._desenhar_hero()
        except Exception:  # noqa: BLE001
            pass
        espera = 130 if self._estado in ("listening", "speaking", "thinking") else 420
        try:
            self._root.after(espera, self._animar)
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------------ modos
    def _hover_abrir(self) -> None:
        if self._modo != "mini" or not self._barrinha_hover:
            return
        self._hover_cancelar()
        self._hover_job = self._root.after(
            max(0, self._barrinha_abrir_ms),
            lambda: self._modo == "mini" and self._aplicar_modo("normal"))

    def _hover_cancelar(self) -> None:
        if self._hover_job is not None:
            try:
                self._root.after_cancel(self._hover_job)
            except Exception:  # noqa: BLE001
                pass
            self._hover_job = None

    def _agendar_recolher(self) -> None:
        # Painel aberto pela barrinha recolhe sozinho quando o mouse sai de verdade.
        if True:  # 1.0.4: fica aberto, não recolhe sozinho
            return
        if self._modo != "painel" or not self._barrinha_hover:
            return
        self._cancelar_recolher()
        self._recolher_job = self._root.after(max(200, self._barrinha_fechar_ms),
                                              self._recolher_se_fora)

    def _cancelar_recolher(self) -> None:
        if self._recolher_job is not None:
            try:
                self._root.after_cancel(self._recolher_job)
            except Exception:  # noqa: BLE001
                pass
            self._recolher_job = None

    def _recolher_se_fora(self) -> None:
        self._recolher_job = None
        if self._modo != "painel":
            return
        try:
            px, py = self._root.winfo_pointerxy()
            x, y = self._root.winfo_rootx(), self._root.winfo_rooty()
            dentro = x <= px <= x + self._root.winfo_width() and y <= py <= y + self._root.winfo_height()
        except Exception:  # noqa: BLE001
            dentro = True
        if not dentro:
            self._aplicar_modo("mini")

    def _arrasto_inicio(self, evento) -> None:
        self._arrasto = (evento.x_root - self._root.winfo_rootx(),
                         evento.y_root - self._root.winfo_rooty(),
                         evento.x_root, evento.y_root, False)

    def _arrasto_mover(self, evento) -> None:
        if not self._arrasto:
            return
        dx, dy, x0, y0, _ = self._arrasto
        if abs(evento.x_root - x0) + abs(evento.y_root - y0) > 6:
            self._arrasto = (dx, dy, x0, y0, True)
            self._hover_cancelar()
            self._root.geometry(f"+{evento.x_root - dx}+{evento.y_root - dy}")

    def _arrasto_fim(self, _evento) -> None:
        arrasto, self._arrasto = self._arrasto, None
        if arrasto and arrasto[4]:
            self._barrinha_posicao = "livre"
            if hasattr(self, "_barra_pos_var"):
                self._barra_pos_var.set("livre")
            try:
                preferencias.atualizar({
                    preferencias.CHAVE_BARRINHA_POSICAO: "livre",
                    preferencias.CHAVE_POSICAO_BARRINHA: {
                        "x": self._root.winfo_rootx(), "y": self._root.winfo_rooty(), "tela": None},
                })
            except Exception:  # noqa: BLE001
                logger.debug("não salvei a posição da barrinha", exc_info=True)
        elif self._modo == "mini":
            self._aplicar_modo("normal")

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
            largura = max(360, min(680, self._barrinha_largura))
            if self._barrinha_posicao == "esquerda":
                x, y = 16, 16
            elif self._barrinha_posicao == "direita":
                x, y = max(0, largura_tela - largura - 16), 16
            elif self._barrinha_posicao == "livre":
                salva = preferencias.carregar().get(preferencias.CHAVE_POSICAO_BARRINHA) or {}
                x = int(salva.get("x", (largura_tela - largura) // 2))
                y = int(salva.get("y", 16))
            else:
                x, y = max(0, (largura_tela - largura) // 2), 16
            root.geometry(f"{largura}x{MINI_SIZE[1]}+{x}+{y}")
            root.minsize(360, MINI_SIZE[1])
            root.attributes("-topmost", True)
        else:
            self._barra.pack_forget()
            self._app.pack(fill="both", expand=True)
            tamanho = PAINEL_SIZE if self._modo == "painel" else WINDOW_SIZE
            x = max(0, (largura_tela - tamanho[0]) // 2)
            root.geometry(f"{tamanho[0]}x{tamanho[1]}+{x}+40")
            root.minsize(760, 540)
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
        if texto.startswith("Você: "):
            self._conversa.insert("end", "VOCÊ\n", "quem_voce")
            self._conversa.insert("end", texto[6:] + "\n", "fala_voce")
        else:
            self._conversa.insert("end", "VÉRTICE\n", "quem")
            self._conversa.insert("end", texto + "\n", "fala")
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
            self._mostrar_pagina({"permissoes": "permissoes", "aparencia": "aparencia", "visual": "aparencia", "tema": "aparencia", "voz": "aparencia"}.get(str(args[0]) if args else "", "config"))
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
            self._btn_camera.configure(text="📷●" if args[0] else "📷")
            if args[1]:
                self._escrever_conversa(str(args[1]))
        elif nome == "vendo_tela":
            self._vendo_lbl.configure(text="● Vendo sua tela agora" if args[0] else "")
        elif nome == "aviso_chave":
            self._aplicar_modo("normal")
            self._mostrar_pagina("config")
            self._config_msg.configure(text=str(args[0]))
        elif nome == "resultado_api":
            api_nome, resultado, ao_voltar = args
            self._mostrar_resultado(str(api_nome), resultado)
            if ao_voltar is not None:
                ao_voltar(resultado)
