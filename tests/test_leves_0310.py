"""0.31.0 (frente pesquisa+funcoes leves): midia, otimizar, foco, energia,
compras e comandos locais instantaneos. Tudo com executores falsos: nenhum
teste desliga o PC, aperta tecla de verdade ou apaga temporario real."""

from __future__ import annotations

from pathlib import Path

from jarvis import comandos_locais, foco
from jarvis.tools import permissoes
from jarvis.tools.leves_tools import LevesTools
from jarvis.tools.tempo_tools import TempoTools


def _tools(tmp_path: Path, **kwargs: object) -> LevesTools:
    kwargs.setdefault("pasta", tmp_path)
    return LevesTools(**kwargs)  # type: ignore[arg-type]


def test_sao_5_funcoes_leves_na_lista_fechada() -> None:
    assert len(LevesTools.TOOL_NAMES) == 5
    for nome in LevesTools.TOOL_NAMES:
        assert nome in permissoes.EXIGENCIAS, nome
        assert nome in permissoes.NOMES_AMIGAVEIS, nome
    nada: dict[str, object] = {}
    assert not permissoes.permitido("controle_midia", nada)
    assert not permissoes.permitido("energia_pc", nada)
    assert not permissoes.permitido("otimizar_pc", {"arquivos": "ler_gravar"})
    assert permissoes.permitido("otimizar_pc", {"arquivos": "ler_gravar_excluir"})
    assert permissoes.permitido("modo_foco", nada)  # local: sempre liberado
    assert permissoes.permitido("lista_de_compras", nada)


def test_controle_midia_aliases_e_recusa(tmp_path: Path) -> None:
    feitas: list[str] = []
    tools = _tools(tmp_path, midia=lambda acao: feitas.append(acao) or True)
    assert "Pausado" in tools.controle_midia("pausa a música")
    assert "Próxima" in tools.controle_midia("próxima faixa")
    assert "aumentado" in tools.controle_midia("aumentar volume")
    assert feitas == ["pausar", "proxima", "volume mais"]
    assert "consigo pausar" in tools.controle_midia("explodir o pc")
    assert feitas == ["pausar", "proxima", "volume mais"]  # nada a mais rodou
    falho = _tools(tmp_path, midia=lambda acao: False)
    assert "não consegui" in falho.controle_midia("pausar")


def test_otimizar_pc_junta_limpeza_saude_e_pesados(tmp_path: Path) -> None:
    tools = _tools(
        tmp_path,
        limpar=lambda: "Limpei 200 MB de temporários, senhor.",
        saude=lambda: "PC saudável, senhor.",
        pesados=lambda: "Quem mais usa memória agora, senhor: Chrome (900 MB).",
    )
    resposta = tools.otimizar_pc()
    assert "200 MB" in resposta and "saudável" in resposta and "Chrome" in resposta
    sem = _tools(tmp_path)
    assert "não está disponível" in sem.otimizar_pc()


def test_modo_foco_liga_status_vence_e_desliga(tmp_path: Path) -> None:
    relogio = [1_000.0]
    tools = _tools(tmp_path, agora=lambda: relogio[0])
    assert "desligado" in tools.modo_foco("status")
    assert "25 minutos" in tools.modo_foco("ligar", 25)
    assert foco.ativo(tmp_path, relogio[0])
    assert "faltam 25" in tools.modo_foco("status")
    relogio[0] += 26 * 60  # venceu sozinho, sem thread nenhuma
    assert not foco.ativo(tmp_path, relogio[0])
    tools.modo_foco("ligar", 9999)
    assert foco.restante_minutos(tmp_path, relogio[0]) == 480  # teto de 8h
    assert "desligado" in tools.modo_foco("desligar")
    assert not foco.ativo(tmp_path, relogio[0])


def test_foco_silencia_lembrete_mas_nao_timer(tmp_path: Path) -> None:
    apitos: list[str] = []
    tempo = TempoTools(pasta=tmp_path, tocar=lambda msg="": apitos.append(msg))
    foco.ligar(25, tmp_path)
    tempo._apitar("Lembrete: tomar agua")
    tempo._apitar("Compromisso chegando: reuniao")
    tempo._apitar("Timer forno acabou!")
    assert apitos == ["Timer forno acabou!"]
    foco.desligar(tmp_path)
    tempo._apitar("Lembrete: tomar agua")
    assert apitos[-1] == "Lembrete: tomar agua"


def test_energia_so_executa_depois_da_confirmacao(tmp_path: Path) -> None:
    feitas: list[tuple[str, int]] = []
    tools = _tools(tmp_path, energia=lambda acao, atraso: feitas.append((acao, atraso)) or True)
    pergunta = tools.energia_pc("desligar", minutos=2)
    assert "posso desligar" in pergunta and "sim" in pergunta
    assert feitas == []  # sem confirmacao, NADA executou
    assert "vai desligar em 2" in tools.energia_pc("desligar", minutos=2, confirmado=True)
    assert feitas == [("desligar", 120)]
    assert "cancelado" in tools.energia_pc("cancelar")  # cancelar nao pede confirmacao
    assert feitas[-1] == ("cancelar", 0)
    assert "consigo desligar" in tools.energia_pc("explodir", confirmado=True)


def test_lista_de_compras_ciclo_completo(tmp_path: Path) -> None:
    tools = _tools(tmp_path)
    assert "vazia" in tools.lista_de_compras("listar")
    assert "Anotado" in tools.lista_de_compras("adicionar", "leite")
    assert "já está" in tools.lista_de_compras("adicionar", "Leite")
    tools.lista_de_compras("adicionar", "pão")
    assert "leite" in tools.lista_de_compras("listar")
    assert "comprado" in tools.lista_de_compras("marcar", "leite")
    assert "leite" not in tools.lista_de_compras("listar")
    assert "Tirei" in tools.lista_de_compras("remover", "pão")
    assert "não achei" in tools.lista_de_compras("remover", "pão")
    # persiste no disco: outra instancia enxerga o mesmo estado
    tools.lista_de_compras("adicionar", "ovos")
    assert "ovos" in _tools(tmp_path).lista_de_compras("listar")


class _RegistroFalso:
    def __init__(self) -> None:
        self.chamadas: list[tuple[str, tuple, dict]] = []

    def get(self, nome: str):  # noqa: ANN202 - falso de teste
        def ferramenta(*args: object, **kwargs: object) -> str:
            self.chamadas.append((nome, args, kwargs))
            return f"ok {nome}"

        return ferramenta


def test_comandos_locais_instantaneos_e_fechados() -> None:
    registro = _RegistroFalso()
    assert comandos_locais.interpretar("que horas são?", registro) == "ok current_time"
    assert comandos_locais.interpretar("Jarvis, pausa a música", registro) == "ok controle_midia"
    assert comandos_locais.interpretar("otimiza meu PC", registro) == "ok otimizar_pc"
    foco40 = comandos_locais.interpretar("liga o modo foco por 40 minutos", registro)
    assert foco40 == "ok modo_foco"
    assert registro.chamadas[-1] == ("modo_foco", ("ligar", 40), {})
    assert comandos_locais.interpretar("adiciona leite na lista de compras", registro)
    assert registro.chamadas[-1][1] == ("adicionar", "leite")
    assert "Parado" in str(comandos_locais.interpretar("para", registro))
    # desligar pelo comando local so pergunta (sem confirmado=True)
    comandos_locais.interpretar("desliga o pc", registro)
    assert registro.chamadas[-1] == ("energia_pc", ("desligar",), {})
    # fora da lista fechada: vai para a IA normalmente
    assert comandos_locais.interpretar("me conta uma historia sobre um dragao", registro) is None
    assert comandos_locais.interpretar("desliga o pc e apaga tudo", registro) is None
    assert comandos_locais.interpretar("", registro) is None
