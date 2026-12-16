"""Testes do ToolRegistry (tools/__init__.py): a LISTA FECHADA de ferramentas."""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest

from jarvis.config import Settings
from jarvis.tools import ToolRegistry, confirm_timeout_for
from jarvis.tools.security import PathGuard

EXPECTED_NAMES = [
    "current_time",
    "list_open_apps",
    "open_app",
    "close_app",
    "open_website",
    "web_search",
    "ideia_video",
    "titulo_video",
    "roteiro_shorts",
    "descricao_hashtags",
    "ideia_thumbnail",
    "roteiro_video_longo",
    "planejar_semana",
    "abrir_youtube_studio",
    "abrir_meu_canal",
    "resumir_texto",
    "traduzir",
    "anotar",
    "lembrar",
    "esquecer",
    "o_que_voce_lembra",
    "registrar_gasto",
    "registrar_ganho",
    "resumo_financeiro",
    "definir_meta_economia",
    "dicas_financeiras",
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
    "clima",
    "noticias",
    "cambio",
    "converter_moeda",
    "bom_dia",
    "abrir_favorito",
    "listar_favoritos",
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
    "listar_comandos_alexa",
    "acionar_alexa",
    "proximos_compromissos",
    "ler_emails",
    "resumir_emails",
    "listar_aparelhos",
    "ligar_pc",
    "abrir_aparelho",
    "ativar_tradutor",
    "desativar_tradutor",
    "contar_piada",
    "charada",
    "fato_curioso",
    "cara_ou_coroa",
    "rolar_dado",
    "numero_aleatorio",
    "pedra_papel_tesoura",
    "sortear_nome",
    "trava_lingua",
    "frase_motivacional",
    "gerar_senha",
    "contar_texto",
    "inverter_texto",
    "transformar_texto",
    "soletrar",
    "sortear_cor",
    "paleta_cores",
    "calcular_idade",
    "dias_ate",
    "dia_da_semana",
    "calcular_imc",
    "regra_de_tres",
    "porcentagem",
    "media_notas",
    "tabuada",
    "palavra_ingles_do_dia",
    "nome_de_canal",
    "desafio_video",
    "ideia_e_se",
    "bloquear_tela",
    "contar_historia",
    "gerador_apelido",
    "sortear_times",
    "calcular_gorjeta",
    "numero_por_extenso",
    "adivinhar_numero",
    "verdade_ou_desafio",
    "frase_do_dia",
    "horoscopo_divertido",
    "nome_de_pet",
    "rima_com",
    "converter_tempo",
    "numeros_primos",
    "emoji_do_dia",
    "digitar_texto",
    "abrir_e_digitar",
    "pressionar_teclas",
    "clicar_mouse",
    "mover_mouse",
    "rolar_pagina",
    "rotina_bom_dia",
    "rotina_modo_estudo",
    "rotina_modo_jogo",
    "rotina_boa_noite",
    "saude_do_pc",
    "uso_de_disco",
    "limpar_temporarios",
    "velocidade_internet",
    "processos_pesados",
    "manchetes_tecnologia",
    "taxa_selic",
    "tocar_musica",
    "abrir_whatsapp_web",
    "abrir_gmail",
    "abrir_maps",
    "nascer_do_sol",
    "qualidade_do_ar",
    "quiz_pergunta",
    "fato_do_espaco",
    "desafio_fitness_leve",
    "receita_rapida",
    "ideia_de_desenho",
    "fase_da_lua",
    "gerador_nome_usuario",
    "controle_midia",
    "otimizar_pc",
    "modo_foco",
    "energia_pc",
    "lista_de_compras",
    "whatsapp_abrir_conversa",
    "whatsapp_link_mensagem",
    "whatsapp_preparar_resposta",
    "whatsapp_modelos_mensagem",
    "whatsapp_preparar_envio",
    "whatsapp_confirmar_envio",
    "whatsapp_cancelar_envio",
    "mudar_tema_cor",
    "mudar_visual",
    "validar_cpf",
    "validar_cnpj",
    "numero_romano",
    "converter_base_numerica",
    "juros_compostos",
    "parcela_financiamento",
    "dividir_conta",
    "custo_combustivel_viagem",
    "horario_em_outra_cidade",
    "formatar_telefone",
    "tempo_para_baixar",
    "converter_bytes",
    "forca_da_senha",
    "elemento_tabela_periodica",
    "flashcards_estudo",
    "plano_de_estudo",
    "corrigir_texto",
    "sinonimos_antonimos",
    "criar_mnemonico",
    "adicionar_tarefa",
    "listar_tarefas",
    "concluir_tarefa",
    "apagar_tarefa",
    "priorizar_tarefas",
    "registrar_habito",
    "ver_habitos",
    "info_do_sistema",
    "ping_site",
    "arquivos_grandes",
    "endereco_ip_local",
    "descrever_imagem_arquivo",
    "respiracao_guiada",
    "alongamento_guiado",
    "descanso_para_os_olhos",
    "buscar_cep",
    "consultar_ddd",
    "feriados_do_ano",
    "cotacao_cripto",
    "chuva_proximas_horas",
    "consultar_cnpj",
    "jogo_da_forca",
    "quiz_capitais",
    "embaralhar_palavra",
    "desafio_matematica_rapido",
    "create_folder",
    "list_folder",
    "find_file",
    "open_file",
    "move_or_rename",
    "copy_item",
    "create_text_file",
    "delete_to_trash",
    "read_file",
    "write_word_document",
    "draft_email",
    "criar_compromisso",
    "listar_compromissos_calendario",
    "editar_compromisso",
    "apagar_compromisso",
    "buscar_compromisso",
    "proximo_compromisso",
    "exportar_calendario_ics",
    "importar_calendario_ics",
    "criar_desenho",
    "gerar_imagem_ia",
    "editar_imagem",
    "paleta_para_desenho",
    "ideia_desenho_detalhada",
    "briefing_edicao_video",
    "storyboard_video",
    "variantes_gancho",
    "plano_edicao_video",
    "gerar_legenda_video",
    "editar_video",
    "editar_video_profissional",
    "criar_video_slideshow",
    "criar_video_animado",
    "info_video",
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
    "ver_tela",
]


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(api_key="x", project_root=tmp_path)


# Estes testes conferem as ferramentas em si: as permissoes ficam todas ligadas aqui (o
# bloqueio por permissao e testado em test_permissoes*.py).
TUDO_LIBERADO = {
    "arquivos": "ler_gravar_excluir",
    "apps": True,
    "internet": True,
    "email": True,
    "outros_drives": True,
    "tela": True,
}


def _liberado() -> dict[str, object]:
    return dict(TUDO_LIBERADO)


@pytest.fixture
def registry(settings: Settings) -> ToolRegistry:
    return ToolRegistry(settings, confirm=lambda title, message: False, permissoes_atuais=_liberado)


def test_nomes_esperados_na_ordem(registry: ToolRegistry) -> None:
    assert registry.names == EXPECTED_NAMES


def test_functions_batem_com_os_nomes(registry: ToolRegistry) -> None:
    funcs = registry.functions
    assert [f.__name__ for f in funcs] == EXPECTED_NAMES
    assert all(callable(f) for f in funcs)


def test_ferramentas_tem_docstring_e_assinatura(registry: ToolRegistry) -> None:
    for func in registry.functions:
        assert func.__doc__ and func.__doc__.strip(), func.__name__
        params = inspect.signature(func).parameters
        assert "self" not in params, func.__name__


def test_parametros_em_portugues(registry: ToolRegistry) -> None:
    assert list(inspect.signature(registry.get("open_app")).parameters) == ["nome"]
    assert list(inspect.signature(registry.get("close_app")).parameters) == ["nome", "forcar"]
    assert list(inspect.signature(registry.get("move_or_rename")).parameters) == [
        "origem",
        "destino",
    ]


def test_get_nome_valido(registry: ToolRegistry) -> None:
    func = registry.get("current_time")
    assert func is not None
    assert isinstance(func(), str)


@pytest.mark.parametrize("nome", ["rm_rf", "run_command", "", "CURRENT_TIME", "__init__"])
def test_get_nome_invalido_retorna_none(registry: ToolRegistry, nome: str) -> None:
    assert registry.get(nome) is None


def test_ferramentas_embrulhadas_nunca_levantam(registry: ToolRegistry) -> None:
    resultado = registry.get("list_folder")("/caminho/que/nao/existe/mesmo")
    assert isinstance(resultado, str)
    assert "permissões" not in resultado  # chegou a rodar a ferramenta de verdade


def test_timeout_for(registry: ToolRegistry, settings: Settings) -> None:
    assert registry.timeout_for("delete_to_trash", settings) == settings.delete_timeout_s
    assert registry.timeout_for("current_time", settings) == settings.tool_timeout_s
    assert registry.timeout_for("open_app", settings) == settings.tool_timeout_s


def test_guard_protege_project_root(registry: ToolRegistry, settings: Settings) -> None:
    assert isinstance(registry.guard, PathGuard)
    assert registry.guard.is_protected(settings.project_root)


def test_app_names(registry: ToolRegistry) -> None:
    nomes = registry.app_names
    assert isinstance(nomes, list)
    assert "calculadora" in nomes


@pytest.mark.parametrize("total", [120.0, 30.0, 12.0, 5.0])
def test_janela_fecha_antes_do_limite_da_ferramenta(tmp_path: Path, total: float) -> None:
    settings = Settings(api_key="x", project_root=tmp_path, delete_timeout_s=total)
    prazo = confirm_timeout_for(settings)
    assert 0 < prazo < total


def test_prazo_padrao_da_janela(settings: Settings) -> None:
    assert confirm_timeout_for(settings) == settings.delete_timeout_s - 10


def test_registry_sem_confirm_usa_janela_com_prazo(
    settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import jarvis.os_integration.windows as windows

    chamadas: list[float | None] = []

    def janela_falsa(title: str, message: str, timeout_s: float | None = None) -> bool:
        chamadas.append(timeout_s)
        return False

    monkeypatch.setattr(windows, "IS_WINDOWS", True)
    monkeypatch.setattr(windows, "IS_LINUX", False)
    monkeypatch.setattr(windows, "drive_type", lambda _path: windows.DRIVE_FIXED)
    monkeypatch.setattr(windows, "confirm_dialog", janela_falsa)
    alvo = tmp_path.parent / f"{tmp_path.name}_livre" / "a.txt"
    alvo.parent.mkdir()
    alvo.write_text("x", encoding="utf-8")
    resultado = ToolRegistry(settings, permissoes_atuais=_liberado).get("delete_to_trash")(
        str(alvo)
    )
    assert chamadas == [confirm_timeout_for(settings)]
    assert alvo.exists()
    assert "Nada foi apagado" in resultado
