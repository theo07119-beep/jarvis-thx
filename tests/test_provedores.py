"""Testes dos provedores de IA de texto (provedores.py), sem rede (MockTransport)."""

from __future__ import annotations

import json

import httpx
import pytest

from jarvis import provedores
from jarvis.config import Settings

CHAVE_GROQ = "gsk_segredo1234abcd"


def _settings(**kwargs: object) -> Settings:
    # api_key vazio por padrao: a reserva p/ o Gemini nao toca a rede nos testes.
    kwargs.setdefault("api_key", "")
    return Settings(**kwargs)  # type: ignore[arg-type]


def _transporte_ok(pedidos: list[httpx.Request], texto: str = "resposta pronta"):
    def tratar(pedido: httpx.Request) -> httpx.Response:
        pedidos.append(pedido)
        return httpx.Response(
            200, json={"choices": [{"message": {"role": "assistant", "content": texto}}]}
        )

    return httpx.MockTransport(tratar)


def _transporte_erro(status: int = 500):
    return httpx.MockTransport(lambda pedido: httpx.Response(status, json={"error": "x"}))


def _transporte_proibido():
    def tratar(pedido: httpx.Request) -> httpx.Response:
        raise AssertionError("nao deveria chamar a rede")

    return httpx.MockTransport(tratar)


def test_catalogo_ordem_tipos_e_modelos() -> None:
    assert list(provedores.PROVEDORES) == [
        "gemini",
        "groq",
        "openrouter",
        "ollama",
        "openai",
        "anthropic",
    ]
    assert provedores.PROVEDORES["gemini"]["modelo_padrao"] == ""  # usa text_model
    assert provedores.PROVEDORES["groq"]["tipo"] == "gratis"
    assert provedores.PROVEDORES["ollama"]["precisa_chave"] is False
    assert provedores.PROVEDORES["openai"]["tipo"] == "pago"
    assert provedores.PROVEDORES["anthropic"]["tipo"] == "pago"
    for dados in provedores.PROVEDORES.values():
        assert dados["nome"] and dados["descricao"] and dados["onde_pegar"]


@pytest.mark.parametrize(
    ("provedor", "campo_chave", "url", "modelo"),
    [
        (
            "groq",
            "groq_api_key",
            "https://api.groq.com/openai/v1/chat/completions",
            "openai/gpt-oss-120b",
        ),
        (
            "openrouter",
            "openrouter_api_key",
            "https://openrouter.ai/api/v1/chat/completions",
            "openrouter/free",
        ),
        ("openai", "openai_api_key", "https://api.openai.com/v1/chat/completions", "gpt-5-mini"),
        ("ollama", None, "http://localhost:11434/v1/chat/completions", "llama3.1:8b"),
    ],
)
def test_compativel_openai_sucesso(provedor, campo_chave, url, modelo) -> None:
    pedidos: list[httpx.Request] = []
    extra = {campo_chave: "chave-de-teste-1234"} if campo_chave else {}
    settings = _settings(provedor_texto=provedor, **extra)
    texto = provedores.gerar_texto(settings, "oi", transporte=_transporte_ok(pedidos))
    assert texto == "resposta pronta"
    (pedido,) = pedidos
    assert str(pedido.url) == url
    corpo = json.loads(pedido.content)
    assert corpo["model"] == modelo
    assert corpo["messages"] == [{"role": "user", "content": "oi"}]
    if campo_chave:
        assert pedido.headers["authorization"] == "Bearer chave-de-teste-1234"


def test_modelo_texto_personalizado_e_usado() -> None:
    pedidos: list[httpx.Request] = []
    settings = _settings(provedor_texto="groq", modelo_texto="modelo-x", groq_api_key=CHAVE_GROQ)
    provedores.gerar_texto(settings, "oi", transporte=_transporte_ok(pedidos))
    assert json.loads(pedidos[0].content)["model"] == "modelo-x"


def test_anthropic_formato_e_resposta() -> None:
    pedidos: list[httpx.Request] = []

    def tratar(pedido: httpx.Request) -> httpx.Response:
        pedidos.append(pedido)
        return httpx.Response(
            200,
            json={"content": [{"type": "text", "text": "olá "}, {"type": "text", "text": "mundo"}]},
        )

    settings = _settings(provedor_texto="anthropic", anthropic_api_key="sk-ant-teste1234")
    texto = provedores.gerar_texto(settings, "oi", transporte=httpx.MockTransport(tratar))
    assert texto == "olá mundo"
    (pedido,) = pedidos
    assert str(pedido.url) == "https://api.anthropic.com/v1/messages"
    assert pedido.headers["x-api-key"] == "sk-ant-teste1234"
    assert pedido.headers["anthropic-version"] == "2023-06-01"
    corpo = json.loads(pedido.content)
    assert corpo["model"] == "claude-sonnet-4-5"
    assert corpo["max_tokens"] == 1024
    assert corpo["messages"] == [{"role": "user", "content": "oi"}]


@pytest.mark.parametrize("provedor", ["groq", "openrouter", "openai", "anthropic", "ollama"])
def test_erro_http_vira_none(provedor: str) -> None:
    campo = f"{provedor}_api_key" if provedor != "ollama" else None
    extra = {campo: "chave-de-teste-1234"} if campo else {}
    settings = _settings(provedor_texto=provedor, **extra)  # sem chave Google: sem reserva
    assert provedores.gerar_texto(settings, "oi", transporte=_transporte_erro(401)) is None


@pytest.mark.parametrize("provedor", ["gemini", "groq", "openrouter", "openai", "anthropic"])
def test_sem_chave_nao_chama_rede_e_vira_none(provedor: str) -> None:
    settings = _settings(provedor_texto=provedor)
    assert provedores.chave_configurada(settings, provedor) is False
    assert provedores.gerar_texto(settings, "oi", transporte=_transporte_proibido()) is None
    ok, mensagem = provedores.testar_provedor(settings, provedor, transporte=_transporte_proibido())
    assert ok is False and "chave" in mensagem.lower()


def test_ollama_nao_precisa_de_chave() -> None:
    settings = _settings(provedor_texto="ollama")
    assert provedores.chave_configurada(settings, "ollama") is True
    assert provedores.chave_configurada(settings, "desconhecido") is False


def test_resposta_vazia_ou_inesperada_vira_none() -> None:
    settings = _settings(provedor_texto="groq", groq_api_key=CHAVE_GROQ)
    vazio = httpx.MockTransport(lambda p: httpx.Response(200, json={"choices": []}))
    assert provedores.gerar_texto(settings, "oi", transporte=vazio) is None
    pedidos: list[httpx.Request] = []
    assert provedores.gerar_texto(settings, "oi", transporte=_transporte_ok(pedidos, "  ")) is None


def test_fallback_para_gemini_quando_escolhido_falha(monkeypatch: pytest.MonkeyPatch) -> None:
    chamadas: list[str] = []

    def gemini_falso(settings, prompt, modelo="", timeout_s=None):
        chamadas.append(modelo)
        return "reserva do gemini", ""

    monkeypatch.setattr(provedores, "_tentar_gemini", gemini_falso)
    settings = _settings(
        provedor_texto="openai",
        modelo_texto="gpt-x",
        openai_api_key="sk-1234",
        api_key="chave-google-1234",  # reserva no Gemini precisa da chave do Google
    )
    texto = provedores.gerar_texto(settings, "oi", transporte=_transporte_erro())
    assert texto == "reserva do gemini"
    assert chamadas == [settings.text_model]  # reserva usa text_model, nao o do outro provedor


def test_sem_fallback_quando_gemini_e_o_escolhido(monkeypatch: pytest.MonkeyPatch) -> None:
    chamadas: list[int] = []
    monkeypatch.setattr(
        provedores,
        "_tentar_gemini",
        lambda s, p, modelo="", timeout_s=None: (chamadas.append(1), (None, "erro"))[1],
    )
    settings = _settings(provedor_texto="gemini", api_key="chave-google-1234")
    assert provedores.gerar_texto(settings, "oi", transporte=_transporte_proibido()) is None
    assert chamadas == [1]  # uma tentativa so


def test_provedor_desconhecido_cai_para_gemini(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        provedores, "_tentar_gemini", lambda s, p, modelo="", timeout_s=None: ("do gemini", "")
    )
    settings = _settings(provedor_texto="inventado", api_key="chave-google-1234")
    assert provedores.gerar_texto(settings, "oi") == "do gemini"


def test_testar_provedor_sucesso_falha_e_desconhecido() -> None:
    pedidos: list[httpx.Request] = []
    settings = _settings(provedor_texto="gemini", groq_api_key=CHAVE_GROQ)
    ok, mensagem = provedores.testar_provedor(
        settings, "groq", transporte=_transporte_ok(pedidos, "ok")
    )
    assert ok is True and "Groq" in mensagem
    # Testar outro provedor usa o modelo padrao dele, nao o modelo_texto atual.
    assert json.loads(pedidos[0].content)["model"] == "openai/gpt-oss-120b"

    ok, mensagem = provedores.testar_provedor(settings, "groq", transporte=_transporte_erro())
    assert ok is False and "Groq" in mensagem
    ok, mensagem = provedores.testar_provedor(_settings(), "ollama", transporte=_transporte_erro())
    assert ok is False and "Ollama" in mensagem
    ok, _ = provedores.testar_provedor(settings, "inventado")
    assert ok is False


def test_catalogo_para_janela_sem_vazar_chave() -> None:
    settings = _settings(api_key="chave-google-1234wxyz", groq_api_key=CHAVE_GROQ)
    catalogo = provedores.catalogo_para_janela(settings)
    assert [item["id"] for item in catalogo] == list(provedores.PROVEDORES)
    assert CHAVE_GROQ not in repr(catalogo)
    assert "chave-google-1234wxyz" not in repr(catalogo)
    por_id = {item["id"]: item for item in catalogo}
    assert por_id["groq"]["configurado"] is True
    assert por_id["groq"]["chave_final"] == "…abcd"
    assert por_id["openai"]["configurado"] is False
    assert por_id["openai"]["chave_final"] == ""
    assert por_id["ollama"]["configurado"] is True
    assert por_id["ollama"]["precisa_chave"] is False
    assert por_id["gemini"]["modelo_padrao"] == settings.text_model
