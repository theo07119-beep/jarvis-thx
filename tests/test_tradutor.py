"""Testes do Modo Tradutor: estado, idiomas persistidos e validacao (sem janela)."""

from __future__ import annotations

from pathlib import Path

from jarvis import tradutor
from jarvis.tradutor import GerenciadorTradutor


def _gerenciador(salvo: dict | None = None) -> tuple[GerenciadorTradutor, list[dict]]:
    gravados: list[dict] = []
    gerenciador = GerenciadorTradutor(
        salvar=lambda idiomas: gravados.append(dict(idiomas)) or True,
        carregar=lambda: dict(salvo or {}),
    )
    return gerenciador, gravados


def test_tradutor_comeca_desligado_com_padrao_pt_en() -> None:
    gerenciador, _ = _gerenciador()
    assert gerenciador.ativo is False
    assert gerenciador.estado() == {
        "tradutor_ativo": False,
        "tradutor_de": "português",
        "tradutor_para": "inglês",
    }


def test_tradutor_alterna_e_persiste_idiomas() -> None:
    gerenciador, gravados = _gerenciador()
    resposta = gerenciador.alternar(True, "português", "espanhol")
    assert resposta["ok"] and resposta["tradutor_ativo"] is True
    assert resposta["tradutor_para"] == "espanhol"
    assert "espanhol" in resposta["mensagem"]
    assert gravados == [{"de": "português", "para": "espanhol"}]

    resposta = gerenciador.alternar(False)  # idiomas vazios mantem os atuais
    assert resposta["ok"] and resposta["tradutor_ativo"] is False
    assert resposta["tradutor_para"] == "espanhol"
    assert len(gravados) == 1


def test_tradutor_carrega_idiomas_salvos_e_ignora_quebrados() -> None:
    gerenciador, _ = _gerenciador({"de": "inglês", "para": "francês"})
    assert (gerenciador.de, gerenciador.para) == ("inglês", "francês")
    quebrado, _ = _gerenciador({"de": "x" * 100, "para": "a\nb"})
    assert (quebrado.de, quebrado.para) == ("português", "inglês")


def test_tradutor_recusa_idioma_invalido_sem_mudar_nada() -> None:
    gerenciador, gravados = _gerenciador()
    for invalido in ("inglês\nfrancês", "x" * (tradutor.IDIOMA_MAX + 1)):
        resposta = gerenciador.alternar(True, "português", invalido)
        assert resposta["ok"] is False
        assert gerenciador.ativo is False and gerenciador.para == "inglês"
    assert gravados == []


def test_tradutor_log_so_eventos(tmp_path: Path) -> None:
    arquivo = tmp_path / "tradutor.log"
    tradutor.registrar_log("tradutor ligado: português -> inglês", arquivo)
    assert "tradutor ligado" in arquivo.read_text(encoding="utf-8")


def test_tradutor_singleton_de_modulo() -> None:
    assert isinstance(tradutor.ESTADO, GerenciadorTradutor)
    assert set(tradutor.estado()) == {"tradutor_ativo", "tradutor_de", "tradutor_para"}
