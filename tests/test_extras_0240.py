"""0.24.0: 50 funcoes (WhatsApp honesto, aparencia, utilidades) + 3 WhatsApp 0.31.0."""

from __future__ import annotations

import json
import random
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from jarvis.tools import permissoes
from jarvis.tools.extras_tools import ExtrasTools
from jarvis.tools.security import PathGuard
from jarvis.ui import preferencias


def _settings() -> SimpleNamespace:
    return SimpleNamespace(cidade="Goiânia", api_key="chave-teste", text_model="modelo-teste")


def _transporte(respostas: dict[str, httpx.Response]) -> httpx.MockTransport:
    def responder(request: httpx.Request) -> httpx.Response:
        for trecho, resposta in respostas.items():
            if trecho in str(request.url):
                return resposta
        return httpx.Response(404)

    return httpx.MockTransport(responder)


def _tools(tmp_path: Path, **kwargs: object) -> ExtrasTools:
    kwargs.setdefault("pasta", tmp_path / "dados")
    kwargs.setdefault("copiar", lambda texto: True)
    kwargs.setdefault("aleatorio", random.Random(7))
    kwargs.setdefault("agora", lambda: datetime(2026, 12, 13, 9, 0))
    kwargs.setdefault("caminho_preferencias", tmp_path / "preferencias.json")
    kwargs.setdefault("gerar", lambda prompt: f"IA respondeu: {prompt[:60]}")
    return ExtrasTools(_settings(), **kwargs)  # type: ignore[arg-type]


def test_sao_53_funcoes_todas_na_lista_fechada() -> None:
    assert len(ExtrasTools.TOOL_NAMES) == 53  # 50 da 0.24.0 + 3 de confirmacao WhatsApp
    assert len(set(ExtrasTools.TOOL_NAMES)) == 53
    for nome in ExtrasTools.TOOL_NAMES:
        assert nome in permissoes.EXIGENCIAS, nome
        assert nome in permissoes.NOMES_AMIGAVEIS, nome
        assert callable(getattr(ExtrasTools, nome)), nome
        assert getattr(ExtrasTools, nome).__doc__.strip(), nome


def test_extras_no_registro_sem_duplicar() -> None:
    from jarvis.config import Settings
    from jarvis.tools import ToolRegistry

    registro = ToolRegistry(Settings(api_key="chave-teste"), permissoes_atuais=lambda: {})
    assert len(registro.names) == len(set(registro.names))
    assert len(registro.names) == 249  # 241 + 5 leves + 3 WhatsApp confirmacao (0.31.0)
    for nome in ExtrasTools.TOOL_NAMES:
        assert nome in registro.names


def test_permissoes_das_extras() -> None:
    nada: dict[str, object] = {}
    internet = {"internet": True}
    assert not permissoes.permitido("whatsapp_abrir_conversa", nada)
    assert permissoes.permitido("whatsapp_abrir_conversa", internet)
    assert permissoes.permitido("whatsapp_link_mensagem", nada)  # so gera e copia
    assert permissoes.permitido("validar_cpf", nada)
    assert permissoes.permitido("mudar_tema_cor", nada)
    assert not permissoes.permitido("arquivos_grandes", nada)
    assert permissoes.permitido("arquivos_grandes", {"arquivos": "ler"})
    assert not permissoes.permitido("buscar_cep", nada)
    assert permissoes.permitido("jogo_da_forca", nada)


# ------------------------------------------------------------------ WhatsApp
def test_whatsapp_abrir_conversa_com_mensagem_pede_confirmacao(tmp_path: Path) -> None:
    abertos: list[str] = []
    tools = _tools(tmp_path, abrir=lambda url: abertos.append(url) or True)
    # Com mensagem: nao abre nem envia; mostra numero/texto e espera o "sim".
    frase = tools.whatsapp_abrir_conversa("(11) 98765-4321", "Olá, tudo bem?")
    assert abertos == []
    assert "+55 (11) 98765-4321" in frase and "Olá, tudo bem?" in frase
    assert "NÃO enviei" in frase
    frase = tools.whatsapp_confirmar_envio("sim, pode enviar")
    assert abertos == ["https://wa.me/5511987654321?text=Ol%C3%A1%2C%20tudo%20bem%3F"]
    assert "aperte enviar" in frase
    assert "Não entendi o número" in tools.whatsapp_abrir_conversa("123", "oi")
    assert "Não entendi o número" in tools.whatsapp_abrir_conversa("11 18765-4321", "oi")


def test_whatsapp_link_e_modelos_copiam(tmp_path: Path) -> None:
    copiados: list[str] = []
    tools = _tools(tmp_path, copiar=lambda texto: copiados.append(texto) or True)
    frase = tools.whatsapp_link_mensagem("+55 62 99999-0000", "Oi!")
    assert "https://wa.me/5562999990000?text=Oi%21" in frase
    assert copiados and copiados[0].startswith("https://wa.me/")
    modelo = tools.whatsapp_modelos_mensagem("orçamento", "Ana", "o conserto fica R$ 150")
    assert "Olá, Ana!" in modelo and "R$ 150" in modelo
    assert "agradecimento" in tools.whatsapp_modelos_mensagem()
    assert "lembrete" in tools.whatsapp_modelos_mensagem("lembrete", detalhe="a prova é amanhã")


def test_whatsapp_preparar_resposta_usa_ia_sem_enviar(tmp_path: Path) -> None:
    tools = _tools(tmp_path, gerar=lambda prompt: "Claro! Amanhã às 10h está ótimo.")
    frase = tools.whatsapp_preparar_resposta("cliente perguntou se pode amanhã às 10h")
    assert "Claro! Amanhã" in frase and "não envio" in frase
    sem_ia = _tools(tmp_path, gerar=lambda prompt: None)
    assert "IA de texto" in sem_ia.whatsapp_preparar_resposta("oi")


# ------------------------------------------------------------------ aparencia
def test_mudar_tema_cor_e_visual(tmp_path: Path) -> None:
    tools = _tools(tmp_path)
    assert "roxo" in tools.mudar_tema_cor("Roxo")
    assert preferencias.tema_cor_inicial(tmp_path / "preferencias.json") == "roxo"
    assert "azul" in tools.mudar_tema_cor("azul jarvis")
    tools.mudar_tema_cor("branco")
    assert preferencias.tema_cor_inicial(tmp_path / "preferencias.json") == "claro"
    assert "Não tenho essa cor" in tools.mudar_tema_cor("marrom")
    assert "reator" in tools.mudar_visual("reator")
    salvo = json.loads((tmp_path / "preferencias.json").read_text(encoding="utf-8"))
    assert salvo["visual"] == "reator" and salvo["tema_cor"] == "claro"  # preserva o resto
    assert "Não achei esse visual" in tools.mudar_visual("visual-que-nao-existe")


# ------------------------------------------------------------------ utilidades
def test_documentos_romano_e_bases(tmp_path: Path) -> None:
    tools = _tools(tmp_path)
    assert "válido" in tools.validar_cpf("529.982.247-25")
    assert "não é válido" in tools.validar_cpf("111.111.111-11")
    assert "11 dígitos" in tools.validar_cpf("123")
    assert "válido" in tools.validar_cnpj("11.222.333/0001-81")
    assert "não é válido" in tools.validar_cnpj("11.222.333/0001-82")
    assert "MMXXVI" in tools.numero_romano("2026")
    assert "2026" in tools.numero_romano("MMXXVI")
    assert "1 a 3999" in tools.numero_romano("5000")
    assert "FF" in tools.converter_base_numerica("255", "decimal", "hexadecimal")
    assert "1010" in tools.converter_base_numerica("10", "10", "binário")
    assert "não parece" in tools.converter_base_numerica("9", "binario", "decimal")


def test_contas_do_dia_a_dia(tmp_path: Path) -> None:
    tools = _tools(tmp_path)
    assert "R$ 1.126,83" in tools.juros_compostos(1000, 1, 12)
    assert "parcelas de" in tools.parcela_financiamento(12000, 0, 12)
    assert "R$ 1.000,00" in tools.parcela_financiamento(12000, 0, 12)
    assert "R$ 49,50" in tools.dividir_conta(180, 4, 10)
    assert "25 litros" in tools.custo_combustivel_viagem(300, 12, 6)
    assert "+55 (11) 98765-4321" in tools.formatar_telefone("11987654321")
    assert "13 minutos" in tools.tempo_para_baixar(10, 100)
    assert "2.500 MB" in tools.converter_bytes(2.5, "GB", "MB")
    assert "muito fraca" in tools.forca_da_senha("123456")
    assert "excelente" in tools.forca_da_senha("Cavalo!Azul#2026")
    assert "Diga o valor" in tools.juros_compostos(0, 0, 0) or "meses" in tools.juros_compostos(
        -1, 1, 12
    )


def test_horario_em_outra_cidade(tmp_path: Path) -> None:
    tools = _tools(tmp_path)
    assert "Lisboa" in tools.horario_em_outra_cidade("Lisboa")
    assert "Não conheço" in tools.horario_em_outra_cidade("Cidade Inventada")


# ------------------------------------------------------------------ estudo (IA)
def test_estudo_com_ia_e_elemento_local(tmp_path: Path) -> None:
    prompts: list[str] = []
    tools = _tools(tmp_path, gerar=lambda prompt: prompts.append(prompt) or "resposta da IA")
    assert tools.flashcards_estudo("frações", 3) == "resposta da IA"
    assert tools.plano_de_estudo("matemática", 5) == "resposta da IA"
    assert "corrigido" in tools.corrigir_texto("eu foi na escola")
    assert tools.sinonimos_antonimos("feliz") == "resposta da IA"
    assert tools.criar_mnemonico("ordem dos planetas") == "resposta da IA"
    assert any("frações" in p for p in prompts)
    assert "Ferro" in tools.elemento_tabela_periodica("Fe")
    assert "número atômico 26" in tools.elemento_tabela_periodica("ferro")
    assert "Oganessônio" in tools.elemento_tabela_periodica("118")
    assert "Não achei" in tools.elemento_tabela_periodica("vibranium")


# ------------------------------------------------------------------ produtividade
def test_tarefas_e_priorizacao(tmp_path: Path) -> None:
    tools = _tools(tmp_path)
    assert "Nenhuma tarefa" in tools.listar_tarefas()
    tools.adicionar_tarefa("estudar matemática")
    tools.adicionar_tarefa("arrumar o quarto")
    lista = tools.listar_tarefas()
    assert "1. estudar matemática" in lista and "2. arrumar o quarto" in lista
    assert "IA respondeu" in tools.priorizar_tarefas()
    assert "concluída" in tools.concluir_tarefa("1")
    assert "apagada" in tools.apagar_tarefa("quarto")
    assert "Nenhuma tarefa aberta" in tools.listar_tarefas()
    assert "Não achei" in tools.concluir_tarefa("nada")


def test_habitos_com_sequencia(tmp_path: Path) -> None:
    relogio = [datetime(2026, 12, 12, 9, 0)]
    tools = _tools(tmp_path, agora=lambda: relogio[0])
    assert "Sequência de 1" in tools.registrar_habito("estudar")
    assert "já está registrado" in tools.registrar_habito("estudar")
    relogio[0] = datetime(2026, 12, 13, 9, 0)
    assert "Sequência de 2" in tools.registrar_habito("estudar")
    assert "estudar: 2 dia(s)" in tools.ver_habitos()


# ------------------------------------------------------------------ PC
def test_info_sistema_ping_e_ip(tmp_path: Path) -> None:
    tempos = iter([0.0, 0.123])
    tools = _tools(
        tmp_path,
        transporte=_transporte({"youtube.com": httpx.Response(200, text="ok")}),
        relogio=lambda: next(tempos),
        ip_local=lambda: "192.168.0.10",
    )
    assert "Seu PC" in tools.info_do_sistema()
    assert "123 milissegundos" in tools.ping_site("youtube.com")
    assert "sites públicos" in tools.ping_site("localhost")
    assert "site válido" in tools.ping_site("sem-dominio")
    assert "192.168.0.10" in tools.endereco_ip_local()


def test_arquivos_grandes_na_pasta_pessoal(tmp_path: Path) -> None:
    casa = tmp_path / "home"
    documentos = casa / "Documents"
    documentos.mkdir(parents=True)
    (documentos / "pequeno.txt").write_bytes(b"x" * 10)
    (documentos / "video.mp4").write_bytes(b"x" * 5000)
    guard = PathGuard(project_root=tmp_path / "projeto", home=casa)
    tools = _tools(tmp_path, guard=guard)
    frase = tools.arquivos_grandes("documentos")
    assert frase.index("video.mp4") < frase.index("pequeno.txt")
    assert "Não achei essa pasta" in tools.arquivos_grandes("documentos/nao-existe")


# ------------------------------------------------------------------ acessibilidade
def test_descrever_imagem_e_bem_estar(tmp_path: Path) -> None:
    casa = tmp_path / "home"
    imagens = casa / "Pictures"
    imagens.mkdir(parents=True)
    (imagens / "foto.jpg").write_bytes(b"\xff\xd8\xff fake")
    guard = PathGuard(project_root=tmp_path / "projeto", home=casa)

    class Modelos:
        @staticmethod
        def generate_content(model: str, contents: list[object]) -> SimpleNamespace:
            return SimpleNamespace(text="Um gato laranja dormindo no sofá.")

    tools = _tools(
        tmp_path,
        guard=guard,
        fabrica_gemini=lambda: SimpleNamespace(models=Modelos()),
    )
    assert "gato laranja" in tools.descrever_imagem_arquivo("imagens/foto.jpg")
    assert "Não achei" in tools.descrever_imagem_arquivo("imagens/sumiu.jpg")
    assert "4-7-8" in tools.respiracao_guiada("4-7-8")
    assert "pescoço" in tools.alongamento_guiado("pescoco").lower()
    assert "20-20-20" in tools.descanso_para_os_olhos()


# ------------------------------------------------------------------ internet
def test_internet_cep_ddd_feriados_cripto_cnpj(tmp_path: Path) -> None:
    transporte = _transporte(
        {
            "viacep": httpx.Response(
                200,
                json={
                    "logradouro": "Avenida Paulista",
                    "bairro": "Bela Vista",
                    "localidade": "São Paulo",
                    "uf": "SP",
                },
            ),
            "ddd/v1/11": httpx.Response(
                200,
                json={
                    "state": "SP",
                    "cities": ["São Paulo", "Guarulhos"],
                },
            ),
            "feriados": httpx.Response(
                200,
                json=[
                    {"date": "2027-01-01", "name": "Confraternização Universal"},
                    {"date": "2027-12-25", "name": "Natal"},
                ],
            ),
            "coingecko": httpx.Response(
                200,
                json={
                    "bitcoin": {"brl": 500000.0, "usd": 90000.0, "brl_24h_change": 2.5},
                },
            ),
            "cnpj": httpx.Response(
                200,
                json={
                    "razao_social": "EMPRESA EXEMPLO LTDA",
                    "nome_fantasia": "Exemplo",
                    "municipio": "GOIANIA",
                    "uf": "GO",
                    "descricao_situacao_cadastral": "ATIVA",
                },
            ),
        }
    )
    tools = _tools(tmp_path, transporte=transporte)
    assert "Avenida Paulista" in tools.buscar_cep("01310-100")
    assert "8 dígitos" in tools.buscar_cep("123")
    assert "DDD 11 é de SP" in tools.consultar_ddd("11")
    assert "Natal" in tools.feriados_do_ano(2027)
    assert "Bitcoin" in tools.cotacao_cripto("btc") and "subiu" in tools.cotacao_cripto("bitcoin")
    assert "Acompanho bitcoin" in tools.cotacao_cripto("moeda-inventada")
    assert "EMPRESA EXEMPLO" in tools.consultar_cnpj("11.222.333/0001-81")
    assert "não é válido" in tools.consultar_cnpj("11.222.333/0001-82")


def test_chuva_proximas_horas_e_falha_de_rede(tmp_path: Path) -> None:
    transporte = _transporte(
        {
            "geocoding": httpx.Response(
                200,
                json={
                    "results": [
                        {"name": "Goiânia", "latitude": -16.68, "longitude": -49.25},
                    ]
                },
            ),
            "forecast": httpx.Response(
                200,
                json={
                    "hourly": {
                        "time": [f"2026-12-13T{hora:02d}:00" for hora in range(8, 16)],
                        "precipitation_probability": [10, 20, 80, 90, 40, 10, 5, 5],
                    }
                },
            ),
        }
    )
    tools = _tools(tmp_path, transporte=transporte)
    frase = tools.chuva_proximas_horas()
    assert "Goiânia" in frase and "90%" in frase and "guarda-chuva" in frase
    sem_rede = _tools(tmp_path, transporte=_transporte({}))
    assert "não consegui" in sem_rede.buscar_cep("01310100")


# ------------------------------------------------------------------ diversao
def test_jogos_com_estado_local(tmp_path: Path) -> None:
    tools = _tools(tmp_path)
    assert "Jogo da forca" in tools.jogo_da_forca()
    estado = json.loads((tmp_path / "dados" / "jogos.json").read_text(encoding="utf-8"))
    palavra = estado["forca"]["palavra"]
    frase = ""
    for letra in sorted(set(palavra)):
        frase = tools.jogo_da_forca(letra)
    assert "venceu" in frase

    assert "capital de" in tools.quiz_capitais()
    estado = json.loads((tmp_path / "dados" / "jogos.json").read_text(encoding="utf-8"))
    assert "Isso mesmo" in tools.quiz_capitais(estado["capitais"]["capital"])

    embaralhada = tools.embaralhar_palavra("jarvis")
    assert "Desafio" in embaralhada and "JARVIS" not in embaralhada

    assert "quanto é" in tools.desafio_matematica_rapido()
    estado = json.loads((tmp_path / "dados" / "jogos.json").read_text(encoding="utf-8"))
    assert "Isso mesmo" in tools.desafio_matematica_rapido(str(estado["matematica"]["resultado"]))


@pytest.mark.parametrize("nome", ExtrasTools.TOOL_NAMES)
def test_nenhuma_ferramenta_nova_levanta_com_entrada_estranha(tmp_path: Path, nome: str) -> None:
    tools = _tools(tmp_path, transporte=_transporte({}), abrir=lambda url: True)
    metodo = getattr(tools, nome)
    import inspect

    argumentos = {
        parametro: "" if parametro not in {"meses", "pessoas", "quantidade", "dias", "ano"} else 0
        for parametro in inspect.signature(metodo).parameters
    }
    resultado = metodo(**argumentos)
    assert isinstance(resultado, str) and resultado.strip()
