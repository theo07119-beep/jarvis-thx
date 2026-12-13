"""0.20.0: IA do Jarvis local (Ollama mockado), planos Gratis/Pro e admin."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import httpx
import pytest

from jarvis import admin, ed25519_puro, ia_local, planos


def _transporte(handler) -> httpx.MockTransport:
    return httpx.MockTransport(handler)


# ------------------------------------------------------------------ ed25519
def test_ed25519_assina_e_confere() -> None:
    semente = ed25519_puro.gerar_semente()
    publica = ed25519_puro.chave_publica(semente)
    assinatura = ed25519_puro.assinar(semente, b"mensagem")
    assert ed25519_puro.verificar(publica, b"mensagem", assinatura)
    assert not ed25519_puro.verificar(publica, b"outra", assinatura)
    assert not ed25519_puro.verificar(publica, b"mensagem", b"x" * 64)
    assert not ed25519_puro.verificar(b"curta", b"mensagem", assinatura)


# ------------------------------------------------------------------ ia local
def test_ia_local_sem_ollama_mensagem_amigavel() -> None:
    def handler(_pedido: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("sem ollama")

    estado = ia_local.estado(transporte=_transporte(handler))
    assert estado["ollama_aberto"] is False
    assert estado["pronto"] is False
    assert "grátis" in estado["mensagem"]


def test_ia_local_pronta_com_modelo_baixado() -> None:
    def handler(pedido: httpx.Request) -> httpx.Response:
        assert pedido.url.path == "/api/tags"
        return httpx.Response(200, json={"models": [{"name": "qwen2.5:3b"}]})

    estado = ia_local.estado(transporte=_transporte(handler))
    assert estado["pronto"] is True
    assert estado["modelo_baixado"] is True


def test_ia_local_baixar_modelo_progresso() -> None:
    linhas = "\n".join(
        [
            json.dumps({"status": "pulling", "total": 100, "completed": 40}),
            json.dumps({"status": "success", "total": 100, "completed": 100}),
        ]
    )

    def handler(pedido: httpx.Request) -> httpx.Response:
        corpo = json.loads(pedido.content)
        assert corpo["name"] == ia_local.MODELO_RECOMENDADO
        return httpx.Response(200, text=linhas)

    vistos: list[int] = []
    ok, _ = ia_local.baixar_modelo(
        transporte=_transporte(handler), progresso=lambda p, _s: vistos.append(p)
    )
    assert ok
    assert vistos == [40, 100, 100]


def test_ia_local_conversa_chama_ferramenta_da_lista() -> None:
    chamadas = {"n": 0}

    def handler(pedido: httpx.Request) -> httpx.Response:
        corpo = json.loads(pedido.content)
        chamadas["n"] += 1
        if chamadas["n"] == 1:
            assert corpo["tools"][0]["function"]["name"] == "current_time"
            return httpx.Response(
                200,
                json={
                    "message": {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [{"function": {"name": "current_time", "arguments": {}}}],
                    }
                },
            )
        assert corpo["messages"][-1]["role"] == "tool"
        assert "12:00" in corpo["messages"][-1]["content"]
        return httpx.Response(
            200, json={"message": {"role": "assistant", "content": "São 12:00, senhor."}}
        )

    def current_time() -> str:
        """Diz a hora atual."""
        return "12:00"

    resposta = ia_local.conversar(
        [{"role": "user", "content": "que horas são?"}],
        ferramentas={"current_time": current_time},
        transporte=_transporte(handler),
    )
    assert resposta == "São 12:00, senhor."


def test_ia_local_ferramenta_fora_da_lista_nao_roda() -> None:
    respostas = iter(
        [
            {
                "message": {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [{"function": {"name": "apagar_tudo", "arguments": {}}}],
                }
            },
            {"message": {"role": "assistant", "content": "Não fiz isso, senhor."}},
        ]
    )

    def handler(_pedido: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=next(respostas))

    resposta = ia_local.conversar(
        [{"role": "user", "content": "apaga tudo"}],
        ferramentas={"current_time": lambda: "12:00"},
        transporte=_transporte(handler),
    )
    assert resposta == "Não fiz isso, senhor."


# --------------------------------------------------------------------- planos
def test_quem_ja_usava_continua_legado() -> None:
    assert planos.plano_das_preferencias({"configurado": True}) == planos.LEGADO
    assert planos.plano_das_preferencias({}) == planos.LEGADO
    assert planos.plano_das_preferencias({"plano": "gratis"}) == planos.GRATIS
    assert planos.ferramenta_liberada("clicar_mouse", planos.LEGADO)
    assert planos.ferramenta_liberada("clicar_mouse", planos.PRO)
    assert not planos.ferramenta_liberada("clicar_mouse", planos.GRATIS)
    assert planos.ferramenta_liberada("contar_piada", planos.GRATIS)
    assert planos.ferramenta_liberada("lembrar", planos.GRATIS)


def test_ferramentas_gratis_existem_no_registro() -> None:
    from jarvis.tools.permissoes import EXIGENCIAS

    assert planos.FERRAMENTAS_GRATIS <= set(EXIGENCIAS)
    # Pro de verdade: controle do PC, Alexa, financas, tradutor, camera/tela
    for nome in (
        "digitar_texto",
        "acionar_alexa",
        "registrar_gasto",
        "ativar_tradutor",
        "descrever_tela",
        "ler_emails",
    ):
        assert nome not in planos.FERRAMENTAS_GRATIS


def _codigo(semente: bytes, **kwargs) -> str:
    codigo, _ = planos.gerar_codigo(semente, **kwargs)
    return codigo


def test_codigo_pro_valido_vencido_adulterado_revogado() -> None:
    semente = ed25519_puro.gerar_semente()
    publica = ed25519_puro.chave_publica(semente)
    agora = 1_800_000_000.0

    vale, _, dados = planos.conferir_codigo(
        _codigo(semente, dias=30, agora=agora), publica=publica, agora=agora, revogados=set()
    )
    assert vale and dados["plano"] == "pro"

    vale, mensagem, _ = planos.conferir_codigo(
        _codigo(semente, dias=1, agora=agora),
        publica=publica,
        agora=agora + 2 * 86400,
        revogados=set(),
    )
    assert not vale and "venceu" in mensagem

    bom = _codigo(semente, dias=30, agora=agora)
    adulterado = bom[:-4] + ("AAAA" if not bom.endswith("AAAA") else "BBBB")
    vale, _, _ = planos.conferir_codigo(adulterado, publica=publica, agora=agora, revogados=set())
    assert not vale

    codigo, dados = planos.gerar_codigo(semente, dias=30, agora=agora)
    vale, mensagem, _ = planos.conferir_codigo(
        codigo, publica=publica, agora=agora, revogados={dados["id"]}
    )
    assert not vale and "cancelado" in mensagem

    # outra chave nao assina codigo que vale
    outra = ed25519_puro.gerar_semente()
    vale, _, _ = planos.conferir_codigo(
        _codigo(outra, dias=30, agora=agora), publica=publica, agora=agora, revogados=set()
    )
    assert not vale


def test_ativar_pro_grava_plano(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # usa a chave de teste como se fosse a do criador
    semente = ed25519_puro.gerar_semente()
    monkeypatch.setattr(planos, "CHAVE_PUBLICA_CRIADOR", ed25519_puro.chave_publica(semente))
    from jarvis.ui import preferencias

    preferencias.atualizar({"configurado": True, "plano": "gratis"})
    ok, _ = planos.ativar_pro(_codigo(semente, dias=365, nome="Teste"))
    assert ok
    assert planos.plano_atual() == planos.PRO
    assert planos.estado_para_janela()["pro_nome"] == "Teste"


def test_registro_trava_ferramenta_pro_no_gratis(tmp_path: Path) -> None:
    from jarvis.config import Settings
    from jarvis.tools import ToolRegistry

    tudo = {
        "arquivos": "ler_gravar_excluir",
        "apps": True,
        "internet": True,
        "email": True,
        "outros_drives": True,
    }
    registro = ToolRegistry(
        Settings(api_key="x", project_root=tmp_path),
        confirm=lambda *_: False,
        permissoes_atuais=lambda: dict(tudo),
        plano_atual=lambda: planos.GRATIS,
    )
    mover = registro.get("mover_mouse")
    assert mover is not None and "Plano Pro" in mover("centro")
    piada = registro.get("contar_piada")
    assert piada is not None and "Plano Pro" not in piada()


# ---------------------------------------------------------------------- admin
def test_admin_senha_codigo_e_revogacao(tmp_path: Path) -> None:
    assert not admin.senha_definida(tmp_path)
    ok, _ = admin.definir_senha("curta", tmp_path)
    assert not ok
    ok, _ = admin.definir_senha("senha-do-criador", tmp_path)
    assert ok and admin.senha_definida(tmp_path)
    assert admin.senha_correta("senha-do-criador", tmp_path)
    assert not admin.senha_correta("errada", tmp_path)
    # a senha em texto nao fica no arquivo
    assert "senha-do-criador" not in (tmp_path / "admin.json").read_text()

    ok, _, codigo = admin.gerar_codigo_pro(pasta=tmp_path)
    assert not ok and codigo == ""  # sem chave importada ainda

    semente = ed25519_puro.gerar_semente()
    chave_b32 = base64.b32encode(semente).decode()
    ok, _ = admin.importar_chave_privada(chave_b32, tmp_path)
    assert ok and admin.chave_configurada(tmp_path)

    ok, _, codigo = admin.gerar_codigo_pro(dias=30, nome="Amigo", pasta=tmp_path)
    assert ok and codigo.startswith(planos.PREFIXO_CODIGO)
    publica = ed25519_puro.chave_publica(semente)
    vale, _, dados = planos.conferir_codigo(codigo, publica=publica, revogados=set())
    assert vale

    lista = admin.listar_codigos(tmp_path)
    assert len(lista) == 1 and lista[0]["nome"] == "Amigo"

    ok, _ = admin.revogar_codigo(dados["id"], tmp_path)
    assert ok
    assert dados["id"] in planos.ids_revogados(tmp_path)
    vale, _, _ = planos.conferir_codigo(
        codigo, publica=publica, revogados=planos.ids_revogados(tmp_path)
    )
    assert not vale

    stats = admin.estatisticas(tmp_path)
    assert stats["codigos_gerados"] == 1
    assert stats["codigos_revogados"] == 1


def test_api_admin_exige_senha() -> None:
    from jarvis.ui.api_config import ApiJs

    api = ApiJs()
    assert api.admin_estado()["senha_definida"] is False
    assert api.admin_gerar_codigo(30, "")["ok"] is False
    assert api.admin_listar_codigos()["ok"] is False
    ok = api.admin_definir_senha("senha-do-criador")
    assert ok["ok"] is True
    assert api.admin_estado()["liberado"] is True
    # sem chave importada, gerar falha com mensagem clara (nao quebra)
    resultado = api.admin_gerar_codigo(30, "Teste")
    assert resultado["ok"] is False and "chave" in resultado["mensagem"]


def test_api_plano_e_ia_local_estado() -> None:
    from jarvis.ui.api_config import ApiJs

    api = ApiJs()
    plano = api.plano_estado()
    assert plano["ok"] is True and plano["plano"] == "legado"
    ia = api.ia_local_estado()
    assert ia["ok"] is True and ia["pronto"] is False  # sem Ollama nos testes
