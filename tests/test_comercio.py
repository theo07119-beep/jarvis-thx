"""0.22.0: Plano Comércios (R$ 19,90/mês) sem tocar nas 150 funções grátis."""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta
from pathlib import Path

from jarvis import comercio, ed25519_puro
from jarvis.tools.comercio_tools import ComercioTools

AGORA = datetime(2026, 12, 13, 10, 0, 0)


def _ferramentas(pasta: Path) -> ComercioTools:
    return ComercioTools(pasta=pasta, agora=lambda: AGORA)


def _ativar(pasta: Path, dias: int = 30) -> str:
    segredo = secrets.token_bytes(32)
    codigo = comercio.gerar_codigo(segredo, dias=dias, agora=AGORA)
    publica = ed25519_puro.chave_publica(segredo).hex()
    resultado = comercio.ativar_com_codigo(
        codigo, pasta=pasta, agora=AGORA, chave_publica_hex=publica
    )
    assert resultado["ok"], resultado
    return codigo


def test_ed25519_vetor_da_rfc8032() -> None:
    segredo = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
    publica = ed25519_puro.chave_publica(segredo)
    assert publica.hex() == ("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
    assinatura = ed25519_puro.assinar(segredo, b"")
    assert ed25519_puro.conferir(publica, b"", assinatura)
    assert not ed25519_puro.conferir(publica, b"outra", assinatura)


def test_payload_pix_tem_crc_valido_e_valor() -> None:
    payload = comercio.payload_pix()
    assert "br.gov.bcb.pix" in payload
    assert comercio.CHAVE_PIX in payload
    assert "19.90" in payload
    assert payload[-8:-4] == "6304"
    assert comercio._crc16(payload[:-4]) == payload[-4:]


def test_qr_svg_desenha_sem_url_externa() -> None:
    svg = comercio.qr_svg(comercio.payload_pix())
    if svg:  # segno instalado no ambiente de build/testes
        assert svg.startswith("<svg")
        assert "http://" not in svg and "https://" not in svg


def test_plano_inativo_bloqueia_so_comercio(tmp_path: Path) -> None:
    ferramentas = _ferramentas(tmp_path)
    resposta = ferramentas.comercio_cadastrar_produto("corte", 35.0)
    assert "Plano Comércios" in resposta
    assert "19,90" in resposta
    assert ferramentas.comercio_listar_produtos() == comercio.MSG_PLANO_INATIVO
    assert "inativo" in ferramentas.comercio_status_plano() or "Plano" in (
        ferramentas.comercio_status_plano()
    )
    # nada foi gravado
    assert comercio.carregar(tmp_path)["produtos"] == []


def test_codigo_valido_ativa_30_dias_e_nao_reusa(tmp_path: Path) -> None:
    segredo = secrets.token_bytes(32)
    publica = ed25519_puro.chave_publica(segredo).hex()
    codigo = comercio.gerar_codigo(segredo, agora=AGORA)
    resultado = comercio.ativar_com_codigo(
        codigo, pasta=tmp_path, agora=AGORA, chave_publica_hex=publica
    )
    assert resultado["ok"] and resultado["ativo"]
    assert comercio.plano_ativo_ate(pasta=tmp_path) == AGORA + timedelta(days=30)
    de_novo = comercio.ativar_com_codigo(
        codigo, pasta=tmp_path, agora=AGORA, chave_publica_hex=publica
    )
    assert not de_novo["ok"]


def test_codigo_invalido_e_expirado_nao_ativam(tmp_path: Path) -> None:
    segredo = secrets.token_bytes(32)
    publica = ed25519_puro.chave_publica(segredo).hex()
    assert not comercio.ativar_com_codigo(
        "JARVIS-COMERCIO-XXXX.YYYY", pasta=tmp_path, agora=AGORA, chave_publica_hex=publica
    )["ok"]
    outro = comercio.gerar_codigo(secrets.token_bytes(32), agora=AGORA)
    assert not comercio.ativar_com_codigo(
        outro, pasta=tmp_path, agora=AGORA, chave_publica_hex=publica
    )["ok"]
    vencido = comercio.gerar_codigo(segredo, validade_dias=1, agora=AGORA - timedelta(days=5))
    resultado = comercio.ativar_com_codigo(
        vencido, pasta=tmp_path, agora=AGORA, chave_publica_hex=publica
    )
    assert not resultado["ok"] and "venceu" in resultado["mensagem"]
    assert not comercio.plano_ativo(pasta=tmp_path, agora=AGORA)


def test_funcoes_de_loja_com_plano_ativo(tmp_path: Path) -> None:
    _ativar(tmp_path)
    ferramentas = _ferramentas(tmp_path)
    assert "cadastrado" in ferramentas.comercio_cadastrar_produto("corte de cabelo", 35.0, 10)
    assert "R$ 35,00" in ferramentas.comercio_preco_produto("corte")
    assert "corte de cabelo" in ferramentas.comercio_listar_produtos()
    ferramentas.comercio_definir_loja(
        "Barbearia do Zé", "segunda a sábado, das 9h às 19h", "Rua A, 123"
    )
    assert "9h" in ferramentas.comercio_info_loja()
    assert "Agendado" in ferramentas.comercio_agendar_cliente(
        "João", "2026-12-13", "15:30", "corte"
    )
    assert "ocupado" in ferramentas.comercio_agendar_cliente("Maria", "2026-12-13", "15:30")
    assert "João" in ferramentas.comercio_listar_agenda()
    assert "Venda registrada" in ferramentas.comercio_registrar_venda("corte de cabelo", 2)
    assert "R$ 70,00" in ferramentas.comercio_caixa_do_dia()
    assert "corte de cabelo: 8" in ferramentas.comercio_estoque()
    resposta = ferramentas.comercio_resposta_whatsapp("catalogo")
    assert "Barbearia do Zé" in resposta and "R$ 35,00" in resposta
    assert "cancelado" in ferramentas.comercio_cancelar_agendamento("João", "2026-12-13", "15:30")
    assert "ativo" in ferramentas.comercio_status_plano()


def test_estoque_baixo_avisa(tmp_path: Path) -> None:
    _ativar(tmp_path)
    ferramentas = _ferramentas(tmp_path)
    ferramentas.comercio_cadastrar_produto("pomada", 25.0, 4)
    resposta = ferramentas.comercio_registrar_venda("pomada", 2)
    assert "estoque" in resposta.lower() and "2" in resposta
    assert "Estoque baixo" in ferramentas.comercio_estoque()


def test_dados_preservados_ao_recarregar(tmp_path: Path) -> None:
    _ativar(tmp_path)
    ferramentas = _ferramentas(tmp_path)
    ferramentas.comercio_cadastrar_produto("barba", 20.0, 5)
    estado = comercio.carregar(tmp_path)
    assert estado["produtos"][0]["nome"] == "barba"
    assert comercio.plano_ativo(estado, agora=AGORA)
    assert (tmp_path / "comercio.json").exists()


def test_tutorial_e_assinatura_na_tela() -> None:
    html = (Path(__file__).parent.parent / "src/jarvis/ui/orb.html").read_text(encoding="utf-8")
    assert "Plano Comércios" in html
    assert "R$ 19,90/mês" in html
    assert "Tutorial: como usar cada função" in html
    assert "cfg-comercio-codigo" in html
    assert "não é automática" in html
    assert "http://" not in html.split("cfg-painel-comercios")[1].split("</section>")[0]


def test_painel_admin_senha_registro_e_geracao(tmp_path: Path, monkeypatch) -> None:
    from jarvis import admin_comercio

    segredo = secrets.token_bytes(32)
    monkeypatch.setattr(comercio, "CHAVE_PUBLICA_HEX", ed25519_puro.chave_publica(segredo).hex())
    assert not admin_comercio.configurado(tmp_path)
    # chave errada nao configura
    errada = admin_comercio.definir_senha("senha123", secrets.token_bytes(32).hex(), pasta=tmp_path)
    assert not errada["ok"]
    assert admin_comercio.definir_senha("senha123", segredo.hex(), pasta=tmp_path)["ok"]
    assert admin_comercio.conferir_senha("senha123", pasta=tmp_path)
    assert not admin_comercio.conferir_senha("outra", pasta=tmp_path)
    gerado = admin_comercio.gerar_codigo("Barbearia do Zé", pasta=tmp_path, agora=AGORA)
    assert gerado["ok"] and gerado["codigo"].startswith("JARVIS-COMERCIO-")
    assert gerado["codigos_validos"] == 1
    assert gerado["vendas"][0]["nome"] == "Barbearia do Zé"
    # o codigo gerado no painel ativa o plano do cliente
    cliente = tmp_path / "cliente"
    cliente.mkdir()
    ativacao = comercio.ativar_com_codigo(
        gerado["codigo"],
        pasta=cliente,
        agora=AGORA,
        chave_publica_hex=ed25519_puro.chave_publica(segredo).hex(),
    )
    assert ativacao["ok"] and ativacao["ativo"]
    # registro preservado ao recarregar; senha nunca em texto puro no arquivo
    bruto = (tmp_path / "admin_comercio.json").read_text(encoding="utf-8")
    assert "senha123" not in bruto
    assert admin_comercio.resumo(pasta=tmp_path, agora=AGORA)["codigos_gerados"] == 1


def test_painel_admin_oculto_na_interface_comum() -> None:
    html = (Path(__file__).parent.parent / "src/jarvis/ui/orb.html").read_text(encoding="utf-8")
    # a secao do painel nasce oculta e o titulo fica dentro dela
    assert '<div id="cfg-admin-secao" hidden>' in html
    secao = html.split('id="cfg-admin-secao"')[1]
    assert "Painel do administrador" in secao.split("</section>")[0]
    antes = html.split('id="cfg-admin-secao"')[0].split('id="cfg-painel-comercios"')[1]
    assert "administrador" not in antes.lower()
    # preencher o painel de configuracoes nao revela a area reservada
    preencher = html.split("function preencherPainel()")[1].split("// ---------------- Conexoes")[0]
    assert "atualizarAdmin" not in preencher
    # a ferramenta reservada nao aparece na atividade visivel
    assert 'nome === "comercio_area_reservada") return;' in html


def test_comando_de_voz_solicita_abertura_uma_vez() -> None:
    from jarvis import admin_comercio
    from jarvis.tools.comercio_tools import ComercioTools

    admin_comercio.consumir_solicitacao()  # limpa qualquer resto
    assert not admin_comercio.consumir_solicitacao()
    resposta = ComercioTools().comercio_area_reservada()
    assert "senha" in resposta.lower()
    assert admin_comercio.consumir_solicitacao()
    assert not admin_comercio.consumir_solicitacao()  # consumida: nao repete


def test_api_admin_senha_errada_nao_abre_e_certa_abre(tmp_path: Path, monkeypatch) -> None:
    from jarvis import admin_comercio
    from jarvis.ui import api_config

    segredo = secrets.token_bytes(32)
    monkeypatch.setattr(comercio, "CHAVE_PUBLICA_HEX", ed25519_puro.chave_publica(segredo).hex())
    monkeypatch.setattr(admin_comercio.dados, "pasta_dados", lambda: tmp_path)
    api = api_config.ApiJs()
    # sem comando, nenhuma solicitacao; com comando, solicitado uma vez
    assert api.admin_estado()["solicitado"] is False
    admin_comercio.solicitar_abertura()
    assert api.admin_estado()["solicitado"] is True
    assert api.admin_estado()["solicitado"] is False
    # primeira configuracao no fluxo oculto, depois senha errada nao abre
    assert api.admin_definir_senha("senha123", segredo.hex())["ok"]
    api.admin_bloquear()
    errada = api.admin_desbloquear("outra-senha")
    assert not errada["ok"] and not errada["desbloqueado"]
    assert "vendas" not in errada
    certa = api.admin_desbloquear("senha123")
    assert certa["ok"] and certa["desbloqueado"]
