"""0.31.0: WhatsApp com confirmacao explicita + varias IAs de texto com reserva.

WhatsApp: preparar mostra numero/texto e nao abre nada; so o "sim" abre a
conversa no WhatsApp Web (quem aperta enviar e a pessoa); cancelar/expirar
apaga o rascunho, que vive so na memoria. Multi-IA: ordem configuravel,
falha/limite cai para a proxima com aviso honesto, sem chave pula sem rede,
orcamento de tempo total e pago so se a pessoa por na lista. Sem rede real.
"""

from __future__ import annotations

import json
import random
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from jarvis import provedores
from jarvis.config import Settings
from jarvis.tools import permissoes
from jarvis.tools.extras_tools import ExtrasTools
from jarvis.ui import preferencias
from jarvis.ui.api_config import ApiJs, _estado_conexoes

# --------------------------------------------------------------------- WhatsApp


def _tools(tmp_path: Path, **kwargs: object) -> ExtrasTools:
    kwargs.setdefault("pasta", tmp_path / "dados")
    kwargs.setdefault("copiar", lambda texto: True)
    kwargs.setdefault("aleatorio", random.Random(7))
    kwargs.setdefault("agora", lambda: datetime(2026, 12, 16, 19, 0))
    kwargs.setdefault("caminho_preferencias", tmp_path / "preferencias.json")
    kwargs.setdefault("gerar", lambda prompt: "Claro! Amanhã às 10h está ótimo.")
    settings = SimpleNamespace(cidade="Goiânia", api_key="x", text_model="modelo-teste")
    return ExtrasTools(settings, **kwargs)  # type: ignore[arg-type]


def test_whatsapp_preparar_mostra_e_confirmar_abre(tmp_path: Path) -> None:
    abertos: list[str] = []
    tools = _tools(tmp_path, abrir=lambda url: abertos.append(url) or True)
    previa = tools.whatsapp_preparar_envio("(11) 98765-4321", "Oi, chego às 10h!")
    assert abertos == []  # preparar nao abre nem envia
    assert "+55 (11) 98765-4321" in previa
    assert '"Oi, chego às 10h!"' in previa
    assert "NÃO enviei" in previa and "só na memória" in previa
    # Confirmacao vaga nao abre nada e mantem o rascunho.
    assert "Não abri nada" in tools.whatsapp_confirmar_envio("talvez")
    assert abertos == []
    frase = tools.whatsapp_confirmar_envio("sim, pode enviar")
    assert abertos == ["https://wa.me/5511987654321?text=Oi%2C%20chego%20%C3%A0s%2010h%21"]
    assert "aperte enviar" in frase and "não leio suas conversas" in frase
    # Rascunho consumido: confirmar de novo nao reabre (nada de reenvio).
    assert "Não tenho nenhuma mensagem" in tools.whatsapp_confirmar_envio("sim")
    assert len(abertos) == 1


def test_whatsapp_cancelar_e_expirar_apagam_rascunho(tmp_path: Path) -> None:
    abertos: list[str] = []
    relogio = [1000.0]
    tools = _tools(
        tmp_path,
        abrir=lambda url: abertos.append(url) or True,
        relogio=lambda: relogio[0],
    )
    tools.whatsapp_preparar_envio("11 98765-4321", "oi")
    assert "Cancelado" in tools.whatsapp_cancelar_envio()
    assert "Não tinha nenhuma" in tools.whatsapp_cancelar_envio()
    assert "Não tenho nenhuma mensagem" in tools.whatsapp_confirmar_envio("sim")
    # "não" na confirmacao tambem cancela.
    tools.whatsapp_preparar_envio("11 98765-4321", "oi de novo")
    assert "Cancelado" in tools.whatsapp_confirmar_envio("não")
    # Rascunho vencido (5 min) some e nao abre.
    tools.whatsapp_preparar_envio("11 98765-4321", "oi vencido")
    relogio[0] += 301
    assert "Não tenho nenhuma mensagem" in tools.whatsapp_confirmar_envio("sim, pode enviar")
    assert abertos == []


def test_whatsapp_preparar_valida_numero_e_texto(tmp_path: Path) -> None:
    tools = _tools(tmp_path, abrir=lambda url: True)
    assert "Não entendi o número" in tools.whatsapp_preparar_envio("123", "oi")
    assert "Qual é a mensagem" in tools.whatsapp_preparar_envio("11 98765-4321", "  ")
    # Um rascunho de cada vez: preparar outro troca o anterior.
    tools.whatsapp_preparar_envio("11 98765-4321", "primeira")
    previa = tools.whatsapp_preparar_envio("62 99999-0000", "segunda")
    assert "+55 (62) 99999-0000" in previa and "segunda" in previa


def test_whatsapp_falha_ao_abrir_mantem_rascunho_para_tentar_de_novo(tmp_path: Path) -> None:
    tentativas = [0]

    def abrir(url: str) -> bool:
        tentativas[0] += 1
        return tentativas[0] > 1

    tools = _tools(tmp_path, abrir=abrir)
    tools.whatsapp_preparar_envio("11 98765-4321", "oi")
    assert "continua guardado" in tools.whatsapp_confirmar_envio("sim")
    assert "Abri a conversa" in tools.whatsapp_confirmar_envio("sim, pode enviar")


def test_whatsapp_resposta_com_numero_vira_rascunho_sem_numero_copia(tmp_path: Path) -> None:
    abertos: list[str] = []
    copiados: list[str] = []
    tools = _tools(
        tmp_path,
        abrir=lambda url: abertos.append(url) or True,
        copiar=lambda texto: copiados.append(texto) or True,
    )
    previa = tools.whatsapp_preparar_resposta(
        "cliente perguntou se pode amanhã às 10h", numero="11 98765-4321"
    )
    assert abertos == [] and "NÃO enviei" in previa
    assert "Claro! Amanhã às 10h está ótimo." in previa
    tools.whatsapp_confirmar_envio("sim, pode enviar")
    assert len(abertos) == 1 and "wa.me/5511987654321" in abertos[0]
    # Sem numero: texto copiado para colar na conversa ja aberta.
    frase = tools.whatsapp_preparar_resposta("cliente perguntou se pode amanhã")
    assert "pronta para colar" in frase and copiados
    # Numero invalido nao gasta IA nem cria rascunho.
    assert "Não entendi o número" in tools.whatsapp_preparar_resposta("oi", numero="123")


def test_whatsapp_abrir_sem_mensagem_so_abre_para_ver(tmp_path: Path) -> None:
    abertos: list[str] = []
    tools = _tools(tmp_path, abrir=lambda url: abertos.append(url) or True)
    frase = tools.whatsapp_abrir_conversa("11 98765-4321")
    assert abertos == ["https://wa.me/5511987654321"]
    assert "não leio suas conversas" in frase and "QR code" in frase


def test_whatsapp_permissoes_dos_dois_passos() -> None:
    nada: dict[str, object] = {}
    internet = {"internet": True}
    assert permissoes.permitido("whatsapp_preparar_envio", nada)  # so rascunho em memoria
    assert permissoes.permitido("whatsapp_cancelar_envio", nada)
    assert not permissoes.permitido("whatsapp_confirmar_envio", nada)  # abre o navegador
    assert permissoes.permitido("whatsapp_confirmar_envio", internet)


# --------------------------------------------------------------------- multi-IA


def _settings(**kwargs: object) -> Settings:
    kwargs.setdefault("api_key", "")
    return Settings(**kwargs)  # type: ignore[arg-type]


def _transporte_por_host(respostas: dict[str, httpx.Response], pedidos: list[str]):
    def tratar(pedido: httpx.Request) -> httpx.Response:
        pedidos.append(str(pedido.url))
        for trecho, resposta in respostas.items():
            if trecho in str(pedido.url):
                return resposta
        return httpx.Response(404, json={})

    return httpx.MockTransport(tratar)


def _ok(texto: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": texto}}]})


def test_normalizar_ordem_apelidos_duplicados_e_lixo() -> None:
    assert provedores.normalizar_ordem("groq, gemini;claude chatgpt") == (
        "groq",
        "gemini",
        "anthropic",
        "openai",
    )
    assert provedores.normalizar_ordem(["Groq", "groq", "inventado", 42, "local"]) == (
        "groq",
        "ollama",
    )
    assert provedores.normalizar_ordem("") == ()
    assert provedores.normalizar_ordem(None) == ()
    assert provedores.normalizar_ordem({"groq"}) == ()  # conjunto nao tem ordem


def test_ordem_padrao_antiga_e_explicita_manda() -> None:
    # Sem lista: escolhido + reserva so no Gemini (pago com chave nao entra).
    settings = _settings(provedor_texto="groq", openai_api_key="sk-x")
    assert provedores.ordem_configurada(settings) == ("groq", "gemini")
    assert provedores.ordem_configurada(_settings()) == ("gemini",)
    # Com lista: exatamente ela, na ordem (pago so porque a pessoa pos).
    settings = _settings(
        provedor_texto="gemini", provedores_texto=("openai", "groq", "ollama")
    )
    assert provedores.ordem_configurada(settings) == ("openai", "groq", "ollama")


def test_reserva_cai_para_proxima_com_aviso_honesto() -> None:
    pedidos: list[str] = []
    transporte = _transporte_por_host(
        {
            "api.groq.com": httpx.Response(429, json={"error": "limite"}),
            "openrouter.ai": _ok("resposta do openrouter"),
        },
        pedidos,
    )
    settings = _settings(
        provedores_texto=("groq", "openrouter", "ollama"),
        groq_api_key="gsk-segredo1234",
        openrouter_api_key="sk-or-segredo1234",
    )
    resultado = provedores.gerar_texto_detalhado(settings, "oi", transporte=transporte)
    assert resultado.texto == "resposta do openrouter"
    assert resultado.provedor == "openrouter"
    assert resultado.falhas == (("groq", "limite"),)
    assert "Groq falhou (limite de uso atingido)" in resultado.aviso
    assert "respondi com o OpenRouter" in resultado.aviso
    assert "segredo" not in resultado.aviso
    assert [p.split("/")[2] for p in pedidos] == ["api.groq.com", "openrouter.ai"]


def test_sem_chave_pula_sem_rede_e_sem_aviso() -> None:
    pedidos: list[str] = []
    transporte = _transporte_por_host({"openrouter.ai": _ok("pronto")}, pedidos)
    settings = _settings(
        provedores_texto=("groq", "openrouter"), openrouter_api_key="sk-or-x1234"
    )
    resultado = provedores.gerar_texto_detalhado(settings, "oi", transporte=transporte)
    assert resultado.texto == "pronto"
    assert resultado.falhas == (("groq", "sem_chave"),)
    assert resultado.aviso == ""  # nao tentou de verdade: sem alarme
    assert len(pedidos) == 1


def test_todas_falham_aviso_com_motivos_e_sem_vazar_chave() -> None:
    pedidos: list[str] = []
    transporte = _transporte_por_host(
        {
            "api.groq.com": httpx.Response(429, json={}),
            "api.openai.com": httpx.Response(401, json={}),
        },
        pedidos,
    )
    settings = _settings(
        provedores_texto=("groq", "openai", "anthropic"),
        groq_api_key="gsk-segredo1234",
        openai_api_key="sk-segredo1234",
    )
    resultado = provedores.gerar_texto_detalhado(settings, "oi", transporte=transporte)
    assert resultado.texto is None and resultado.provedor == ""
    assert "Nenhuma IA de texto respondeu" in resultado.aviso
    assert "Groq (limite de uso atingido)" in resultado.aviso
    assert "OpenAI (ChatGPT) (chave recusada)" in resultado.aviso
    assert "Anthropic (Claude) (sem chave configurada)" in resultado.aviso
    assert "segredo" not in resultado.aviso
    assert provedores.gerar_texto(settings, "oi", transporte=transporte) is None


def test_orcamento_de_tempo_corta_a_cadeia() -> None:
    pedidos: list[str] = []
    relogio = [0.0]

    def tratar(pedido: httpx.Request) -> httpx.Response:
        pedidos.append(str(pedido.url))
        relogio[0] += 100.0  # a primeira IA "demorou" o orcamento inteiro
        return httpx.Response(500, json={})

    settings = _settings(
        provedores_texto=("groq", "openrouter", "ollama"),
        groq_api_key="gsk-x1234",
        openrouter_api_key="sk-or-x1234",
    )
    resultado = provedores.gerar_texto_detalhado(
        settings, "oi", transporte=httpx.MockTransport(tratar), relogio=lambda: relogio[0]
    )
    assert resultado.texto is None
    assert len(pedidos) == 1  # nao tentou as outras: tempo total estourado
    assert ("openrouter", "tempo") in resultado.falhas
    assert ("ollama", "tempo") in resultado.falhas


def test_catalogo_mostra_posicao_na_ordem() -> None:
    settings = _settings(provedores_texto=("groq", "gemini"), groq_api_key="gsk-x1234")
    por_id = {item["id"]: item for item in provedores.catalogo_para_janela(settings)}
    assert por_id["groq"]["ordem_posicao"] == 1
    assert por_id["gemini"]["ordem_posicao"] == 2
    assert por_id["openai"]["ordem_posicao"] is None


def test_config_le_ordem_das_preferencias_e_do_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    prefs = tmp_path / "preferencias.json"
    prefs.write_text(json.dumps({"provedores_texto": ["groq", "gemini"]}), encoding="utf-8")
    monkeypatch.delenv("JARVIS_PROVEDORES_TEXTO", raising=False)
    settings = Settings.from_env(
        tmp_path / "nao-existe.env",
        exigir_chave=False,
        env_usuario=tmp_path / "usuario.env",
        preferencias_arquivo=prefs,
    )
    assert settings.provedores_texto == ("groq", "gemini")
    # .env/ambiente ganha das preferencias (regra de sempre do projeto).
    monkeypatch.setenv("JARVIS_PROVEDORES_TEXTO", "ollama, claude")
    settings = Settings.from_env(
        tmp_path / "nao-existe.env",
        exigir_chave=False,
        env_usuario=tmp_path / "usuario.env",
        preferencias_arquivo=prefs,
    )
    assert settings.provedores_texto == ("ollama", "claude")
    assert provedores.ordem_configurada(settings) == ("ollama", "anthropic")


def test_api_salvar_conexoes_ordem_das_ias(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    arquivo = tmp_path / "preferencias.json"
    monkeypatch.setattr(preferencias, "caminho_preferencias", lambda: arquivo)
    api = ApiJs(carregar_settings=lambda: _settings(provedores_texto=("groq", "gemini")))

    resultado = api.salvar_conexoes({"provedores_texto": ["groq", "gemini", "ollama"]})
    assert resultado["ok"] is True
    salvo = json.loads(arquivo.read_text(encoding="utf-8"))
    assert salvo["provedores_texto"] == ["groq", "gemini", "ollama"]

    # Id inventado recusa tudo e nao mexe no que estava salvo.
    resultado = api.salvar_conexoes({"provedores_texto": ["groq", "inventada"]})
    assert resultado["ok"] is False
    salvo = json.loads(arquivo.read_text(encoding="utf-8"))
    assert salvo["provedores_texto"] == ["groq", "gemini", "ollama"]

    # Trocar a principal sem mandar ordem: ela vira a primeira da reserva.
    resultado = api.salvar_conexoes({"provedor_texto": "ollama"})
    assert resultado["ok"] is True
    salvo = json.loads(arquivo.read_text(encoding="utf-8"))
    assert salvo["provedores_texto"] == ["ollama", "groq", "gemini"]

    # Lista vazia limpa a ordem montada (volta ao padrao antigo).
    resultado = api.salvar_conexoes({"provedores_texto": []})
    assert resultado["ok"] is True
    salvo = json.loads(arquivo.read_text(encoding="utf-8"))
    assert "provedores_texto" not in salvo

    estado = _estado_conexoes(_settings(provedores_texto=("groq", "gemini")))
    assert estado["provedores_texto"] == ["groq", "gemini"]
    assert estado["provedores_texto_montada"] is True
    estado = _estado_conexoes(_settings(provedor_texto="groq"))
    assert estado["provedores_texto"] == ["groq", "gemini"]
    assert estado["provedores_texto_montada"] is False
