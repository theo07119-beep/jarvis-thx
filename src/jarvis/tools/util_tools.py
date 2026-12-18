"""Ferramentas de utilidade: calculadora, conversoes, área de transferência e tela.

Calculadora segura via ``ast`` (so numeros e ``+ - * / // % **`` com parenteses;
nada de nomes, chamadas ou atributos). Area de transferência e print usam APIs
do Windows (ctypes/PIL) ou ferramentas do Linux (xclip/xsel/wl-clipboard,
gnome-screenshot/scrot/grim) protegidas: sem elas a resposta e uma frase
simples explicando o que instalar. Resumo/quiz/explicacao pedem texto ao provedor configurado
(``jarvis.provedores.gerar_texto``, importado tarde); sem IA, frase simples.
Nenhuma ferramenta levanta excecao.
"""

from __future__ import annotations

import ast
import logging
import math
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    import httpx

    from jarvis.config import Settings
    from jarvis.tools.security import PathGuard

logger = logging.getLogger(__name__)

MSG_CONTA = "Não entendi a conta, senhor. Diga algo como: quanto e 15 vezes 8?"
MSG_CONTA_GRANDE = "Essa conta e grande demais para mim, senhor."
MSG_DIV_ZERO = "Divisão por zero não existe, senhor."
MSG_MEDIDA = (
    "Consigo converter quilômetros, milhas, metros, pés, centímetros, polegadas, "
    "quilos, libras, litros, galões, celsius e fahrenheit, senhor."
)
MSG_MEDIDA_INCOMPATIVEL = "Essas medidas não combinam, senhor (ex.: quilos não viram litros)."
MSG_VALOR = "Diga um valor válido para converter, senhor."
MSG_COPIAR_VAZIO = "Diga o texto para copiar, senhor."
MSG_CLIPBOARD_WINDOWS = (
    "Senhor, para a área de transferência no Linux instale o xclip "
    "(X11) ou o wl-clipboard (Wayland)."
)
MSG_CLIPBOARD_FALHOU = "Senhor, não consegui usar a área de transferência agora."
MSG_CLIPBOARD_VAZIO = "Não há texto copiado agora, senhor."
MSG_SEM_IA = (
    "Para isso eu preciso da IA de texto configurada, senhor. Confira a chave nas configurações."
)
MSG_DITADO_VAZIO = "Diga o ditado, senhor."
MSG_DITADO_FALHOU = "Senhor, não consegui salvar o ditado. Tente de novo."
MSG_PRINT_WINDOWS = "Tirar print só funciona no Windows e no Linux, senhor."
MSG_PRINT_FALHOU = "Senhor, não consegui tirar o print agora."
MSG_TELA_SEM_CHAVE = "Para descrever a tela eu preciso da chave do Google configurada, senhor."
MSG_TELA_FALHOU = "Senhor, não consegui olhar a tela agora. Tente de novo em instantes."
MSG_TEMA_VAZIO = "Sobre qual tema, senhor?"

EXPRESSAO_MAX_CHARS = 100
NOS_MAX = 50
EXPOENTE_MAX = 100
RESULTADO_MAX = 1e15
CLIPBOARD_MAX_CHARS = 20_000

_PALAVRAS_CONTA = (
    ("elevado a", "**"),
    ("dividido por", "/"),
    ("vezes", "*"),
    ("mais", "+"),
    ("menos", "-"),
)

# unidade canonica -> (dimensao, fator para a base, nome falado)
_UNIDADES: dict[str, tuple[str, float, str]] = {
    "quilometro": ("comprimento", 1000.0, "quilômetros"),
    "milha": ("comprimento", 1609.344, "milhas"),
    "metro": ("comprimento", 1.0, "metros"),
    "pe": ("comprimento", 0.3048, "pés"),
    "centimetro": ("comprimento", 0.01, "centímetros"),
    "polegada": ("comprimento", 0.0254, "polegadas"),
    "milimetro": ("comprimento", 0.001, "milímetros"),
    "quilo": ("massa", 1.0, "quilos"),
    "libra": ("massa", 0.45359237, "libras"),
    "grama": ("massa", 0.001, "gramas"),
    "tonelada": ("massa", 1000.0, "toneladas"),
    "litro": ("volume", 1.0, "litros"),
    "galao": ("volume", 3.785411784, "galões"),
    "mililitro": ("volume", 0.001, "mililitros"),
    "celsius": ("temperatura", 1.0, "graus celsius"),
    "fahrenheit": ("temperatura", 1.0, "graus fahrenheit"),
    "kelvin": ("temperatura", 1.0, "kelvin"),
}
# nome falado no singular (para "1 milha é ...")
_SINGULAR: dict[str, str] = {
    "quilometro": "quilômetro",
    "milha": "milha",
    "metro": "metro",
    "pe": "pé",
    "centimetro": "centímetro",
    "polegada": "polegada",
    "milimetro": "milímetro",
    "quilo": "quilo",
    "libra": "libra",
    "grama": "grama",
    "tonelada": "tonelada",
    "litro": "litro",
    "galao": "galão",
    "mililitro": "mililitro",
    "celsius": "grau celsius",
    "fahrenheit": "grau fahrenheit",
    "kelvin": "kelvin",
}

_ALIASES_MEDIDA: dict[str, str] = {
    "km": "quilometro",
    "quilometros": "quilometro",
    "milhas": "milha",
    "mi": "milha",
    "m": "metro",
    "metros": "metro",
    "pes": "pe",
    "ft": "pe",
    "cm": "centimetro",
    "centimetros": "centimetro",
    "polegadas": "polegada",
    "in": "polegada",
    "mm": "milimetro",
    "milimetros": "milimetro",
    "kg": "quilo",
    "quilos": "quilo",
    "quilograma": "quilo",
    "quilogramas": "quilo",
    "libras": "libra",
    "lb": "libra",
    "lbs": "libra",
    "gramas": "grama",
    "g": "grama",
    "toneladas": "tonelada",
    "t": "tonelada",
    "l": "litro",
    "litros": "litro",
    "galoes": "galao",
    "gal": "galao",
    "ml": "mililitro",
    "mililitros": "mililitro",
    "c": "celsius",
    "centigrados": "celsius",
    "f": "fahrenheit",
    "k": "kelvin",
}


def _normalizar(texto: object) -> str:
    """Minusculas, sem acento e com espacos simples."""
    bruto = unicodedata.normalize("NFKD", str(texto or ""))
    sem_acento = "".join(c for c in bruto if not unicodedata.combining(c))
    return " ".join(sem_acento.lower().split())


def _fmt(valor: float, casas: int = 4) -> str:
    """Numero falavel em pt-BR: virgula decimal, sem zeros sobrando."""
    if valor == int(valor) and abs(valor) < 1e15:
        texto = f"{int(valor):,}".replace(",", ".")
        return texto
    texto = f"{valor:,.{casas}f}"
    texto = texto.replace(",", "X").replace(".", ",").replace("X", ".")
    return texto.rstrip("0").rstrip(",") if "," in texto else texto


class Clipboard(Protocol):
    """Area de transferência injetavel (testes usam um objeto falso)."""

    def copiar(self, texto: str) -> bool:
        """Coloca ``texto`` na área de transferência; True se deu certo."""
        ...

    def ler(self) -> str:
        """Texto atual da área de transferência ("" se não houver)."""
        ...


class _ClipboardWindows:
    """Area de transferência do Windows via ctypes (CF_UNICODETEXT)."""

    _CF_UNICODETEXT = 13
    _GMEM_MOVEABLE = 0x0002

    def _api(self) -> tuple[Any, Any]:
        import ctypes

        user32 = ctypes.windll.user32  # type: ignore[attr-defined]
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        user32.OpenClipboard.argtypes = [ctypes.c_void_p]
        user32.GetClipboardData.restype = ctypes.c_void_p
        user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
        user32.SetClipboardData.restype = ctypes.c_void_p
        kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
        kernel32.GlobalAlloc.restype = ctypes.c_void_p
        kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
        kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
        return user32, kernel32

    def copiar(self, texto: str) -> bool:
        import ctypes

        user32, kernel32 = self._api()
        dados = texto.encode("utf-16-le") + b"\x00\x00"
        if not user32.OpenClipboard(None):
            return False
        try:
            user32.EmptyClipboard()
            memoria = kernel32.GlobalAlloc(self._GMEM_MOVEABLE, len(dados))
            if not memoria:
                return False
            destino = kernel32.GlobalLock(memoria)
            if not destino:
                kernel32.GlobalFree(memoria)
                return False
            ctypes.memmove(destino, dados, len(dados))
            kernel32.GlobalUnlock(memoria)
            if not user32.SetClipboardData(self._CF_UNICODETEXT, memoria):
                kernel32.GlobalFree(memoria)
                return False
            return True  # o Windows fica dono da memoria
        finally:
            user32.CloseClipboard()

    def ler(self) -> str:
        import ctypes

        user32, kernel32 = self._api()
        if not user32.OpenClipboard(None):
            return ""
        try:
            memoria = user32.GetClipboardData(self._CF_UNICODETEXT)
            if not memoria:
                return ""
            origem = kernel32.GlobalLock(memoria)
            if not origem:
                return ""
            try:
                return ctypes.wstring_at(origem)
            finally:
                kernel32.GlobalUnlock(memoria)
        finally:
            user32.CloseClipboard()


class _ClipboardLinux:
    """Area de transferencia do Linux: wl-copy/wl-paste (Wayland) ou xclip/xsel (X11)."""

    def _comandos(self) -> tuple[list[str], list[str]] | None:
        import os
        import shutil

        if os.environ.get("WAYLAND_DISPLAY") and shutil.which("wl-copy"):
            return ["wl-copy"], ["wl-paste", "--no-newline"]
        if shutil.which("xclip"):
            return (
                ["xclip", "-selection", "clipboard"],
                ["xclip", "-selection", "clipboard", "-o"],
            )
        if shutil.which("xsel"):
            return ["xsel", "--clipboard", "--input"], ["xsel", "--clipboard", "--output"]
        if shutil.which("wl-copy"):
            return ["wl-copy"], ["wl-paste", "--no-newline"]
        return None

    def copiar(self, texto: str) -> bool:
        import subprocess

        comandos = self._comandos()
        if comandos is None:
            return False
        try:
            resultado = subprocess.run(  # noqa: S603 - comando de lista fechada
                comandos[0],
                input=texto,
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            logger.warning("falha ao copiar no Linux", exc_info=True)
            return False
        return resultado.returncode == 0

    def ler(self) -> str:
        import subprocess

        comandos = self._comandos()
        if comandos is None:
            return ""
        try:
            resultado = subprocess.run(  # noqa: S603
                comandos[1],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            logger.warning("falha ao ler a area de transferencia no Linux", exc_info=True)
            return ""
        return resultado.stdout if resultado.returncode == 0 else ""


def _avaliar(no: ast.AST) -> float:
    """Avalia a arvore da conta; qualquer no fora da lista levanta ValueError."""
    if isinstance(no, ast.Expression):
        return _avaliar(no.body)
    if isinstance(no, ast.Constant):
        if isinstance(no.value, bool) or not isinstance(no.value, int | float):
            raise ValueError("constante não numerica")
        return float(no.value)
    if isinstance(no, ast.UnaryOp) and isinstance(no.op, ast.UAdd | ast.USub):
        valor = _avaliar(no.operand)
        return valor if isinstance(no.op, ast.UAdd) else -valor
    if isinstance(no, ast.BinOp):
        esquerda, direita = _avaliar(no.left), _avaliar(no.right)
        if isinstance(no.op, ast.Add):
            resultado = esquerda + direita
        elif isinstance(no.op, ast.Sub):
            resultado = esquerda - direita
        elif isinstance(no.op, ast.Mult):
            resultado = esquerda * direita
        elif isinstance(no.op, ast.Div):
            resultado = esquerda / direita
        elif isinstance(no.op, ast.FloorDiv):
            resultado = esquerda // direita
        elif isinstance(no.op, ast.Mod):
            resultado = esquerda % direita
        elif isinstance(no.op, ast.Pow):
            if abs(direita) > EXPOENTE_MAX:
                raise OverflowError("expoente grande demais")
            if esquerda != 0 and direita > 0:
                if direita * math.log10(abs(esquerda)) > 15:
                    raise OverflowError("resultado grande demais")
            resultado = esquerda**direita
        else:
            raise ValueError("operador não permitido")
        if not math.isfinite(resultado) or abs(resultado) > RESULTADO_MAX:
            raise OverflowError("resultado grande demais")
        return resultado
    raise ValueError("expressao não permitida")


def _unidade(nome: object) -> str | None:
    """Unidade canonica a partir do nome falado, ou None."""
    texto = _normalizar(nome).replace("graus ", "").strip(" .")
    if texto in _UNIDADES:
        return texto
    return _ALIASES_MEDIDA.get(texto)


def _para_celsius(valor: float, unidade: str) -> float:
    if unidade == "fahrenheit":
        return (valor - 32) * 5 / 9
    if unidade == "kelvin":
        return valor - 273.15
    return valor


def _de_celsius(valor: float, unidade: str) -> float:
    if unidade == "fahrenheit":
        return valor * 9 / 5 + 32
    if unidade == "kelvin":
        return valor + 273.15
    return valor


class UtilTools:
    """Calculadora, conversoes, clipboard, ditado, print, tela, quiz e explicacao."""

    TOOL_NAMES: tuple[str, ...] = (
        "calculadora",
        "converter_medida",
        "copiar_texto",
        "ler_copiado",
        "resumir_copiado",
        "salvar_ditado",
        "tirar_print",
        "descrever_tela",
        "gerar_quiz",
        "explicar_simples",
    )

    def __init__(
        self,
        settings: Settings,
        guard: PathGuard | None = None,
        transporte: httpx.BaseTransport | None = None,
        pasta: Path | None = None,
        clipboard: Clipboard | None = None,
        fabrica_gemini: Any | None = None,
    ) -> None:
        """Cria as ferramentas de utilidade.

        Args:
            settings: configurações (chave do Google para descrever a tela).
            guard: guarda de caminhos (atalhos documentos/imagens); None usa a
                pasta pessoal padrao.
            transporte: reservado para rede futura (aceito por simetria).
            pasta: pasta base alternativa para ditados/prints (testes); com
                ``guard`` dado, o guard manda.
            clipboard: área de transferência injetavel; None usa a do Windows.
            fabrica_gemini: cria o cliente Gemini de visao (injetavel em testes).
        """
        self._settings = settings
        self._guard = guard
        self._transporte = transporte
        self._pasta = pasta
        self._clipboard = clipboard
        self._fabrica_gemini = fabrica_gemini

    # ------------------------------------------------------------- contas
    def calculadora(self, expressao: str) -> str:
        """Faz uma conta simples (+ - * / // % ** e parenteses) e diz o resultado.

        Args:
            expressao: a conta, ex.: "15 vezes 8" ou "(2 + 3) * 4".
        """
        texto = _normalizar(expressao)
        if not texto or len(texto) > EXPRESSAO_MAX_CHARS:
            return MSG_CONTA
        for palavra, simbolo in _PALAVRAS_CONTA:
            texto = texto.replace(palavra, f" {simbolo} ")
        texto = texto.replace(",", ".").replace("x", "*").replace("^", "**")
        try:
            arvore = ast.parse(texto, mode="eval")
            if sum(1 for _ in ast.walk(arvore)) > NOS_MAX:
                return MSG_CONTA_GRANDE
            resultado = _avaliar(arvore)
        except ZeroDivisionError:
            return MSG_DIV_ZERO
        except OverflowError:
            return MSG_CONTA_GRANDE
        except (SyntaxError, ValueError, MemoryError):
            return MSG_CONTA
        except Exception:  # noqa: BLE001 - a ferramenta nunca levanta
            logger.warning("falha na calculadora", exc_info=True)
            return MSG_CONTA
        bonita = " ".join(texto.split()).replace(".", ",")
        return f"{bonita} é igual a {_fmt(resultado)}, senhor."

    def converter_medida(self, valor: float, de: str, para: str) -> str:
        """Converte medidas: distancia, peso, volume e temperatura.

        Args:
            valor: quanto converter (ex.: 10).
            de: unidade de origem, ex.: "quilômetros", "quilos", "celsius".
            para: unidade de destino, ex.: "milhas", "libras", "fahrenheit".
        """
        origem, destino = _unidade(de), _unidade(para)
        if origem is None or destino is None:
            return MSG_MEDIDA
        try:
            quantia = float(str(valor).replace(",", "."))
        except (TypeError, ValueError):
            return MSG_VALOR
        if not math.isfinite(quantia):
            return MSG_VALOR
        dimensao_o, fator_o, nome_o = _UNIDADES[origem]
        dimensao_d, fator_d, nome_d = _UNIDADES[destino]
        if dimensao_o != dimensao_d:
            return MSG_MEDIDA_INCOMPATIVEL
        if dimensao_o == "temperatura":
            resultado = _de_celsius(_para_celsius(quantia, origem), destino)
        else:
            resultado = quantia * fator_o / fator_d
        if quantia == 1:
            nome_o = _SINGULAR[origem]
        if resultado == 1:
            nome_d = _SINGULAR[destino]
        verbo = "é" if quantia == 1 else "são"
        return f"{_fmt(quantia)} {nome_o} {verbo} {_fmt(resultado)} {nome_d}, senhor."

    # ------------------------------------------------------------- clipboard
    def _clip(self) -> Clipboard | None:
        if self._clipboard is not None:
            return self._clipboard
        if sys.platform.startswith("win"):
            return _ClipboardWindows()
        if sys.platform.startswith("linux"):
            return _ClipboardLinux()
        return None

    def copiar_texto(self, texto: str) -> str:
        """Copia um texto para a área de transferência (Ctrl+V cola depois).

        Args:
            texto: o texto a copiar.
        """
        limpo = str(texto or "")
        if not limpo.strip():
            return MSG_COPIAR_VAZIO
        clip = self._clip()
        if clip is None:
            return MSG_CLIPBOARD_WINDOWS
        try:
            deu_certo = clip.copiar(limpo[:CLIPBOARD_MAX_CHARS])
        except Exception:  # noqa: BLE001 - a ferramenta nunca levanta
            logger.warning("falha ao copiar texto", exc_info=True)
            return MSG_CLIPBOARD_FALHOU
        return "Copiado, senhor. É só colar com Ctrl+V." if deu_certo else MSG_CLIPBOARD_FALHOU

    def _ler_clipboard(self) -> str | None:
        """Texto copiado, "" se vazio, None se não deu para ler."""
        clip = self._clip()
        if clip is None:
            return None
        try:
            return str(clip.ler() or "")
        except Exception:  # noqa: BLE001 - a ferramenta nunca levanta
            logger.warning("falha ao ler área de transferência", exc_info=True)
            return None

    def ler_copiado(self) -> str:
        """Le em voz alta o texto que está copiado (área de transferência)."""
        if self._clip() is None:
            return MSG_CLIPBOARD_WINDOWS
        texto = self._ler_clipboard()
        if texto is None:
            return MSG_CLIPBOARD_FALHOU
        if not texto.strip():
            return MSG_CLIPBOARD_VAZIO
        if len(texto) > 2000:
            return "O texto copiado começa assim, senhor: " + texto[:2000] + "..."
        return "O texto copiado é: " + texto

    def _gerar(self, prompt: str) -> str | None:
        """Texto do provedor configurado, ou None sem IA/erro (import tardio)."""
        try:
            from jarvis.provedores import gerar_texto

            resultado = gerar_texto(self._settings, prompt)
        except Exception:  # noqa: BLE001 - provedor ausente/erro vira frase simples
            logger.warning("provedor de texto indisponivel", exc_info=True)
            return None
        texto = str(resultado or "").strip()
        return texto or None

    def resumir_copiado(self) -> str:
        """Resume o texto que está copiado (área de transferência)."""
        if self._clip() is None:
            return MSG_CLIPBOARD_WINDOWS
        texto = self._ler_clipboard()
        if texto is None:
            return MSG_CLIPBOARD_FALHOU
        if not texto.strip():
            return MSG_CLIPBOARD_VAZIO
        prompt = (
            "Resuma o texto abaixo em português do Brasil, em poucas frases, "
            "mantendo só as ideias principais.\n\nTexto:\n" + texto[:8000]
        )
        return self._gerar(prompt) or MSG_SEM_IA

    # ------------------------------------------------------------- arquivos
    def _destino(self, atalho: str, nome_arquivo: str, pasta_padrao: str) -> Path:
        """Caminho final: guard manda; senao pasta injetada; senao pasta pessoal."""
        if self._guard is not None:
            return self._guard.resolve(atalho)
        if self._pasta is not None:
            return Path(self._pasta) / nome_arquivo
        return Path.home() / pasta_padrao / "Vértice" / nome_arquivo

    def salvar_ditado(self, texto: str) -> str:
        """Salva um ditado em Documentos/Vértice/ditados.md (acrescenta, nunca apaga).

        Args:
            texto: o texto ditado a guardar, com data e hora.
        """
        limpo = str(texto or "").strip()
        if not limpo:
            return MSG_DITADO_VAZIO
        try:
            alvo = self._destino("documentos/Vértice/ditados.md", "ditados.md", "Documents")
            if self._guard is not None and self._guard.is_protected(alvo):
                return MSG_DITADO_FALHOU
            alvo.parent.mkdir(parents=True, exist_ok=True)
            agora = datetime.now().strftime("%d/%m/%Y %H:%M")
            with alvo.open("a", encoding="utf-8") as handle:
                handle.write(f"\n- [{agora}] {limpo}\n")
        except Exception:  # noqa: BLE001 - a ferramenta nunca levanta
            logger.warning("falha ao salvar ditado", exc_info=True)
            return MSG_DITADO_FALHOU
        return "Ditado salvo em Documentos/Vértice/ditados.md, senhor."

    def _capturar_tela(self) -> Any | None:
        """Imagem da tela (PIL): ImageGrab no Windows/X11; ferramenta do Linux se preciso."""
        try:
            from PIL import ImageGrab

            return ImageGrab.grab()
        except Exception:  # noqa: BLE001 - tenta o caminho do Linux abaixo
            logger.debug("ImageGrab indisponivel; tentando ferramenta do Linux", exc_info=True)
        if not sys.platform.startswith("linux"):
            return None
        import shutil
        import subprocess
        import tempfile

        for comando in (
            ["gnome-screenshot", "-f", "{arquivo}"],
            ["scrot", "{arquivo}"],
            ["grim", "{arquivo}"],
            ["import", "-window", "root", "{arquivo}"],
        ):
            if shutil.which(comando[0]) is None:
                continue
            try:
                with tempfile.TemporaryDirectory(prefix="jarvis-print-") as pasta:
                    arquivo = str(Path(pasta) / "tela.png")
                    resultado = subprocess.run(  # noqa: S603 - comando de lista fechada
                        [parte.format(arquivo=arquivo) for parte in comando],
                        capture_output=True,
                        timeout=20,
                        check=False,
                    )
                    if resultado.returncode != 0 or not Path(arquivo).exists():
                        continue
                    from PIL import Image

                    with Image.open(arquivo) as imagem:
                        return imagem.copy()
            except Exception:  # noqa: BLE001 - proxima ferramenta ou frase simples
                logger.debug("print com %s falhou", comando[0], exc_info=True)
        return None

    def tirar_print(self) -> str:
        """Tira um print da tela e salva em Imagens/Vértice como PNG."""
        imagem = self._capturar_tela()
        if imagem is None:
            return MSG_PRINT_FALHOU
        nome = datetime.now().strftime("print-%Y-%m-%d-%H%M%S.png")
        try:
            alvo = self._destino(f"imagens/Vértice/{nome}", nome, "Pictures")
            if self._guard is not None and self._guard.is_protected(alvo):
                return MSG_PRINT_FALHOU
            alvo.parent.mkdir(parents=True, exist_ok=True)
            imagem.save(alvo, format="PNG")
        except Exception:  # noqa: BLE001 - a ferramenta nunca levanta
            logger.warning("falha ao salvar print", exc_info=True)
            return MSG_PRINT_FALHOU
        return f"Print salvo em Imagens/Vértice/{nome}, senhor."

    def descrever_tela(self) -> str:
        """Olha a tela agora e descreve o que está aberto (o print não e salvo)."""
        if not str(getattr(self._settings, "api_key", "") or "").strip():
            return MSG_TELA_SEM_CHAVE
        imagem = self._capturar_tela()
        if imagem is None:
            return MSG_TELA_FALHOU
        try:
            import io

            buffer = io.BytesIO()
            imagem.save(buffer, format="PNG")
            png = buffer.getvalue()
            if self._fabrica_gemini is not None:
                cliente = self._fabrica_gemini()
            else:
                from google import genai
                from google.genai import types

                cliente = genai.Client(
                    api_key=self._settings.api_key,
                    http_options=types.HttpOptions(
                        timeout=15_000,
                        retry_options=types.HttpRetryOptions(attempts=1),
                    ),
                )
            from google.genai import types as genai_types

            resposta = cliente.models.generate_content(
                model=getattr(self._settings, "text_model", "gemini-3.5-flash-lite"),
                contents=[
                    genai_types.Part.from_bytes(data=png, mime_type="image/png"),
                    (
                        "Descreva em português do Brasil, em poucas frases, o que está "
                        "na tela do computador: qual programa/site está aberto e o "
                        "conteúdo principal. Seja curto e direto."
                    ),
                ],
            )
            texto = str(getattr(resposta, "text", "") or "").strip()
            return texto or MSG_TELA_FALHOU
        except Exception:  # noqa: BLE001 - a ferramenta nunca levanta
            logger.warning("falha ao descrever a tela", exc_info=True)
            return MSG_TELA_FALHOU

    # ------------------------------------------------------------- estudo
    def gerar_quiz(self, tema: str, perguntas: int = 5) -> str:
        """Cria um quiz de estudo sobre um tema, com gabarito no final.

        Args:
            tema: assunto do quiz, ex.: "fracoes" ou "Segunda Guerra Mundial".
            perguntas: quantas perguntas (1 a 10; padrao 5).
        """
        assunto = " ".join(str(tema or "").split())
        if not assunto:
            return MSG_TEMA_VAZIO
        try:
            quantidade = max(1, min(10, int(perguntas)))
        except (TypeError, ValueError):
            quantidade = 5
        prompt = (
            f"Crie um quiz de estudo em português do Brasil sobre {assunto}, com "
            f"{quantidade} perguntas de múltipla escolha (alternativas A a D) e o "
            "gabarito no final. Seja claro e direto."
        )
        return self._gerar(prompt) or MSG_SEM_IA

    def explicar_simples(self, tema: str) -> str:
        """Explica um assunto de forma simples, como para uma criança.

        Args:
            tema: o assunto a explicar, ex.: "fotossintese".
        """
        assunto = " ".join(str(tema or "").split())
        if not assunto:
            return MSG_TEMA_VAZIO
        prompt = (
            f"Explique {assunto} em português do Brasil de forma bem simples, como "
            "para uma criança de 10 anos, com um exemplo do dia a dia. Poucas frases."
        )
        return self._gerar(prompt) or MSG_SEM_IA
