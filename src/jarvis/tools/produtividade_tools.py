"""Produtividade embutida (0.26.0): notas, diario, rotinas, copiados e backup.

Tudo local, em JSON na pasta de dados do app (``jarvis.dados``), sem login e
sem internet: igual a memoria e as financas, sobrevive as atualizacoes porque
fica na pasta do usuario, fora da pasta do programa. Nenhuma funcao levanta
excecao para quem chama: erro vira frase simples em portugues.
"""

from __future__ import annotations

import logging
import random
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from jarvis import dados

logger = logging.getLogger(__name__)

TEXTO_MAX = 2000
ITENS_MAX = 300

# Catalogo falavel das habilidades (aba Habilidades da interface usa a mesma
# ideia): categoria -> exemplos de frases que a pessoa pode falar.
HABILIDADES: dict[str, tuple[str, ...]] = {
    "Calendário": (
        "marca reunião amanhã às 14h",
        "o que eu tenho hoje?",
        "apaga o compromisso de sexta",
    ),
    "Criação": (
        "cria um desenho de um robô",
        "faz uma capa com o título Meu Vídeo",
        "monta um plano pra editar meu vídeo",
    ),
    "Computador": (
        "abre o navegador", "tira um print da tela", "como está meu PC?",
        "pausa a música", "otimiza meu PC", "liga o modo foco por 25 minutos",
        "adiciona leite na lista de compras",
    ),
    "Internet": ("como está o clima?", "quais as notícias de hoje?", "pesquisa sobre gatos"),
    "Estudo": ("cria flashcards de história", "monta um plano de estudo", "me faz um quiz"),
    "Organização": ("adiciona tarefa comprar leite", "anota essa ideia", "lista minhas notas"),
    "Diversão": ("conta uma piada", "joga cara ou coroa", "me dá um desafio"),
}


def _limpar(texto: object, limite: int = TEXTO_MAX) -> str:
    return " ".join(str(texto or "").split())[:limite].strip()


class ProdutividadeTools:
    """Notas, diario, rotinas proprias, copiados, plano do dia e backup local."""

    TOOL_NAMES: tuple[str, ...] = (
        "criar_nota",
        "listar_notas",
        "buscar_nota",
        "apagar_nota",
        "registrar_diario",
        "ler_diario",
        "criar_rotina",
        "listar_rotinas",
        "executar_rotina",
        "apagar_rotina",
        "salvar_copiado",
        "listar_copiados",
        "habilidades",
        "plano_do_dia",
        "backup_dados",
        "decidir_por_mim",
        "conversa_proativa",
    )

    def __init__(self, pasta: Path | None = None, aleatorio: random.Random | None = None) -> None:
        """Cria as ferramentas de produtividade.

        Args:
            pasta: pasta dos dados locais; None usa a pasta do app.
            aleatorio: fonte de sorteio injetavel para testes.
        """
        self._pasta = pasta
        self._aleatorio = aleatorio or random.Random()

    # ------------------------------------------------------------- internos
    def _ler_lista(self, arquivo: str, chave: str) -> list[dict[str, Any]]:
        bruto = dados.ler(arquivo, {chave: []}, self._pasta)
        itens = bruto.get(chave) if isinstance(bruto, dict) else None
        if not isinstance(itens, list):
            return []
        return [item for item in itens if isinstance(item, dict)][:ITENS_MAX]

    def _gravar_lista(self, arquivo: str, chave: str, itens: list[dict[str, Any]]) -> bool:
        return dados.gravar(arquivo, {chave: itens[-ITENS_MAX:]}, self._pasta)

    @staticmethod
    def _agora() -> str:
        return datetime.now().strftime("%d/%m/%Y %H:%M")

    # ---------------------------------------------------------------- notas
    def criar_nota(self, texto: str, titulo: str = "") -> str:
        """Guarda uma nota rapida no Vértice, sem precisar de arquivo nem login.

        Args:
            texto: conteudo da nota.
            titulo: titulo curto opcional.
        """
        conteudo = _limpar(texto)
        if not conteudo:
            return "Me diga o que anotar, senhor."
        notas = self._ler_lista("notas.json", "notas")
        notas.append(
            {"titulo": _limpar(titulo, 80), "texto": conteudo, "quando": self._agora()}
        )
        if not self._gravar_lista("notas.json", "notas", notas):
            return "Não consegui salvar a nota agora, senhor."
        return f"Nota guardada, senhor. Agora são {len(notas)} notas."

    def listar_notas(self, quantidade: int = 10) -> str:
        """Lista as notas guardadas, da mais nova para a mais antiga.

        Args:
            quantidade: quantas mostrar (padrao 10, maximo 50).
        """
        notas = self._ler_lista("notas.json", "notas")
        if not notas:
            return "Nenhuma nota guardada ainda, senhor. É só falar: anota isso."
        try:
            total = min(max(int(quantidade), 1), 50)
        except (TypeError, ValueError):
            total = 10
        linhas = []
        for numero, nota in enumerate(reversed(notas[-total:]), 1):
            titulo = _limpar(nota.get("titulo"), 80)
            prefixo = f"{titulo}: " if titulo else ""
            linhas.append(f"{numero}) {prefixo}{_limpar(nota.get('texto'), 160)}")
        return "Suas notas: " + "; ".join(linhas) + "."

    def buscar_nota(self, termo: str) -> str:
        """Procura uma palavra nas notas guardadas.

        Args:
            termo: palavra ou trecho para procurar.
        """
        busca = _limpar(termo, 80).lower()
        if not busca:
            return "Me diga o que procurar nas notas, senhor."
        achadas = [
            nota
            for nota in self._ler_lista("notas.json", "notas")
            if busca in f"{nota.get('titulo', '')} {nota.get('texto', '')}".lower()
        ]
        if not achadas:
            return f"Nada nas notas com '{busca}', senhor."
        linhas = [_limpar(nota.get("texto"), 160) for nota in achadas[-10:]]
        return f"Achei {len(achadas)} nota(s): " + "; ".join(linhas) + "."

    def apagar_nota(self, numero: int = 0, termo: str = "") -> str:
        """Apaga uma nota pelo numero da lista ou por uma palavra dela.

        Args:
            numero: posicao na lista (1 = mais nova); 0 ignora.
            termo: palavra que so aquela nota tem.
        """
        notas = self._ler_lista("notas.json", "notas")
        if not notas:
            return "Não há notas para apagar, senhor."
        alvo: int | None = None
        try:
            posicao = int(numero)
        except (TypeError, ValueError):
            posicao = 0
        if 1 <= posicao <= len(notas):
            alvo = len(notas) - posicao
        elif _limpar(termo, 80):
            busca = _limpar(termo, 80).lower()
            for indice in range(len(notas) - 1, -1, -1):
                if busca in str(notas[indice].get("texto", "")).lower():
                    alvo = indice
                    break
        if alvo is None:
            return "Não achei essa nota, senhor. Peça a lista de notas para ver os números."
        removida = notas.pop(alvo)
        self._gravar_lista("notas.json", "notas", notas)
        return f"Nota apagada, senhor: {_limpar(removida.get('texto'), 80)}."

    # --------------------------------------------------------------- diario
    def registrar_diario(self, texto: str) -> str:
        """Guarda uma entrada no diario pessoal, com data e hora automaticas.

        Args:
            texto: o que aconteceu ou o que esta pensando.
        """
        conteudo = _limpar(texto)
        if not conteudo:
            return "Me conte o que guardar no diário, senhor."
        entradas = self._ler_lista("diario.json", "entradas")
        entradas.append({"texto": conteudo, "quando": self._agora()})
        if not self._gravar_lista("diario.json", "entradas", entradas):
            return "Não consegui salvar no diário agora, senhor."
        return "Guardado no seu diário, senhor. Só fica neste computador."

    def ler_diario(self, quantidade: int = 5) -> str:
        """Le as entradas mais recentes do diario pessoal.

        Args:
            quantidade: quantas ler (padrao 5, maximo 20).
        """
        entradas = self._ler_lista("diario.json", "entradas")
        if not entradas:
            return "Seu diário ainda está vazio, senhor."
        try:
            total = min(max(int(quantidade), 1), 20)
        except (TypeError, ValueError):
            total = 5
        linhas = [
            f"{_limpar(e.get('quando'), 20)}: {_limpar(e.get('texto'), 200)}"
            for e in entradas[-total:]
        ]
        return "Do seu diário: " + "; ".join(linhas) + "."

    # -------------------------------------------------------------- rotinas
    def criar_rotina(self, nome: str, passos: str) -> str:
        """Cria uma rotina propria: um nome e os passos separados por virgula.

        Args:
            nome: nome da rotina, ex.: "manha de estudo".
            passos: passos separados por virgula, ex.: "abrir o caderno, pomodoro, revisar".
        """
        titulo = _limpar(nome, 60)
        lista = [_limpar(p, 120) for p in str(passos or "").split(",") if _limpar(p, 120)]
        if not titulo or not lista:
            return "Me diga o nome da rotina e os passos separados por vírgula, senhor."
        rotinas = self._ler_lista("rotinas.json", "rotinas")
        rotinas = [r for r in rotinas if str(r.get("nome", "")).lower() != titulo.lower()]
        rotinas.append({"nome": titulo, "passos": lista[:20]})
        if not self._gravar_lista("rotinas.json", "rotinas", rotinas):
            return "Não consegui salvar a rotina agora, senhor."
        return f"Rotina '{titulo}' criada com {len(lista[:20])} passos, senhor."

    def listar_rotinas(self) -> str:
        """Lista as rotinas proprias criadas."""
        rotinas = self._ler_lista("rotinas.json", "rotinas")
        if not rotinas:
            return "Nenhuma rotina própria ainda, senhor. Fale: cria a rotina manhã, com os passos."
        nomes = ", ".join(_limpar(r.get("nome"), 60) for r in rotinas)
        return f"Suas rotinas: {nomes}."

    def executar_rotina(self, nome: str) -> str:
        """Mostra os passos de uma rotina, um por um, para seguir na ordem.

        Args:
            nome: nome da rotina criada.
        """
        busca = _limpar(nome, 60).lower()
        for rotina in self._ler_lista("rotinas.json", "rotinas"):
            if str(rotina.get("nome", "")).lower() == busca:
                passos = rotina.get("passos") or []
                linhas = [f"{i}) {_limpar(p, 120)}" for i, p in enumerate(passos, 1)]
                return f"Rotina {rotina.get('nome')}: " + "; ".join(linhas) + ". Vamos lá, senhor."
        return "Não achei essa rotina, senhor. Peça a lista de rotinas."

    def apagar_rotina(self, nome: str) -> str:
        """Apaga uma rotina propria pelo nome.

        Args:
            nome: nome da rotina.
        """
        busca = _limpar(nome, 60).lower()
        rotinas = self._ler_lista("rotinas.json", "rotinas")
        restantes = [r for r in rotinas if str(r.get("nome", "")).lower() != busca]
        if len(restantes) == len(rotinas):
            return "Não achei essa rotina, senhor."
        self._gravar_lista("rotinas.json", "rotinas", restantes)
        return f"Rotina '{_limpar(nome, 60)}' apagada, senhor."

    # -------------------------------------------------------------- copiados
    def salvar_copiado(self, texto: str) -> str:
        """Guarda um texto importante na lista de copiados, para reusar depois.

        Args:
            texto: texto para guardar.
        """
        conteudo = _limpar(texto)
        if not conteudo:
            return "Me diga o texto para guardar, senhor."
        copiados = self._ler_lista("copiados.json", "copiados")
        copiados.append({"texto": conteudo, "quando": self._agora()})
        if not self._gravar_lista("copiados.json", "copiados", copiados):
            return "Não consegui guardar agora, senhor."
        return f"Guardado nos copiados, senhor. São {len(copiados)} itens."

    def listar_copiados(self, quantidade: int = 10) -> str:
        """Lista os textos guardados nos copiados.

        Args:
            quantidade: quantos mostrar (padrao 10, maximo 30).
        """
        copiados = self._ler_lista("copiados.json", "copiados")
        if not copiados:
            return "Nada guardado nos copiados ainda, senhor."
        try:
            total = min(max(int(quantidade), 1), 30)
        except (TypeError, ValueError):
            total = 10
        linhas = [
            f"{i}) {_limpar(c.get('texto'), 120)}"
            for i, c in enumerate(reversed(copiados[-total:]), 1)
        ]
        return "Copiados guardados: " + "; ".join(linhas) + "."

    # ---------------------------------------------------- habilidades e dia
    def habilidades(self, categoria: str = "") -> str:
        """Mostra o que o Vértice sabe fazer, com exemplos de frases para falar.

        Args:
            categoria: categoria opcional (calendario, criacao, computador,
                internet, estudo, organizacao, diversao).
        """
        busca = _limpar(categoria, 40).lower()
        for nome, exemplos in HABILIDADES.items():
            if busca and busca in nome.lower():
                return f"{nome}: tente falar " + "; ".join(f"'{e}'" for e in exemplos) + "."
        if busca:
            return "Categorias: " + ", ".join(HABILIDADES) + ". Peça uma delas, senhor."
        return (
            "Eu sei ajudar com: "
            + ", ".join(HABILIDADES)
            + ". Peça uma categoria para ver exemplos, senhor."
        )

    def plano_do_dia(self) -> str:
        """Resume o dia: compromissos do calendario, tarefas e notas recentes."""
        partes: list[str] = []
        try:
            from jarvis import calendario

            hoje = datetime.now().date()
            eventos = calendario.Calendario(pasta=self._pasta).listar_periodo(hoje, hoje)
            if eventos:
                titulos = "; ".join(
                    _limpar(e.get("titulo") if isinstance(e, dict) else e, 80)
                    for e in eventos[:6]
                )
                partes.append(f"Compromissos de hoje: {titulos}.")
            else:
                partes.append("Nenhum compromisso hoje no calendário.")
        except Exception:  # noqa: BLE001 - plano do dia nunca trava
            logger.debug("calendario indisponivel no plano do dia", exc_info=True)
            partes.append("Calendário sem compromissos para hoje.")
        tarefas = self._ler_lista("tarefas.json", "tarefas")
        abertas = [t for t in tarefas if not t.get("feita")]
        if abertas:
            nomes = "; ".join(_limpar(t.get("texto"), 80) for t in abertas[:6])
            partes.append(f"Tarefas abertas ({len(abertas)}): {nomes}.")
        else:
            partes.append("Nenhuma tarefa aberta.")
        notas = self._ler_lista("notas.json", "notas")
        if notas:
            partes.append(f"Última nota: {_limpar(notas[-1].get('texto'), 120)}.")
        return " ".join(partes)

    def backup_dados(self) -> str:
        """Faz uma copia de seguranca dos dados locais do Vértice (notas, calendario etc.)."""
        origem = self._pasta or dados.pasta_dados()
        destino = origem / "backup" / datetime.now().strftime("%Y%m%d-%H%M%S")
        try:
            destino.mkdir(parents=True, exist_ok=True)
            copiados = 0
            for arquivo in sorted(origem.glob("*.json")):
                shutil.copy2(arquivo, destino / arquivo.name)
                copiados += 1
        except OSError:
            logger.warning("backup falhou", exc_info=True)
            return "Não consegui fazer o backup agora, senhor."
        if not copiados:
            return "Ainda não há dados para backup, senhor."
        return (
            f"Backup pronto, senhor: {copiados} arquivos copiados para a pasta "
            "backup dentro dos dados do Vértice."
        )

    def decidir_por_mim(self, opcoes: str) -> str:
        """Escolhe uma opcao no sorteio, para desempatar decisoes pequenas.

        Args:
            opcoes: opcoes separadas por virgula ou pela palavra "ou".
        """
        texto = str(opcoes or "").replace(" ou ", ",")
        lista = [_limpar(p, 80) for p in texto.split(",") if _limpar(p, 80)]
        if len(lista) < 2:
            return "Me diga pelo menos duas opções, senhor. Ex.: pizza ou hambúrguer."
        escolha = self._aleatorio.choice(lista)
        return f"Sorteio feito, senhor: {escolha}. Sem volta!"


    def conversa_proativa(self, ligar: str = "") -> str:
        """Liga/desliga o Vértice puxar assunto quando ninguém está falando.

        Args:
            ligar: "ligar", "desligar" ou vazio para só dizer como está.
        """
        from jarvis.ui import preferencias

        pedido = _limpar(ligar).lower()
        atual = preferencias.carregar().get("puxar_assunto", True) is not False
        if pedido in ("ligar", "liga", "sim", "ativar"):
            preferencias.atualizar({"puxar_assunto": True})
            return "Pronto, senhor: quando ficar quieto por uns minutos, eu puxo assunto. É só mandar desligar se enjoar."
        if pedido in ("desligar", "desliga", "não", "nao", "desativar"):
            preferencias.atualizar({"puxar_assunto": False})
            return "Desligado, senhor. Fico quietinho até o senhor falar comigo."
        return "Puxar assunto está " + ("ligado" if atual else "desligado") + ", senhor."
