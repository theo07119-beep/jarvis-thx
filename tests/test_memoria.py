"""Memoria persistente, novas vozes e amostra gerada na hora (0.12.0)."""

from __future__ import annotations

import base64
import io
import json
import wave
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from jarvis import memoria, persona, vozes
from jarvis.config import Settings
from jarvis.tools import ToolRegistry
from jarvis.tools.memoria_tools import MemoriaTools
from jarvis.tools.permissoes import EXIGENCIAS, PADRAO, permitido
from jarvis.ui.api_config import ApiJs


@pytest.fixture()
def arquivo(tmp_path: Path) -> Path:
    return tmp_path / "Jarvis" / "memoria.json"


# ---------------------------------------------------------------------- memoria
def test_lembrar_salva_e_persiste_entre_instancias(arquivo: Path) -> None:
    ok, mensagem = memoria.lembrar("O nome dele é Theo", arquivo)
    assert ok and "guardado" in mensagem.lower()
    memoria.lembrar("Ele mora em Goiânia", arquivo)
    # "Fechar e abrir de novo": uma leitura nova do arquivo enxerga os fatos.
    assert memoria.carregar(arquivo) == ["O nome dele é Theo", "Ele mora em Goiânia"]
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    assert dados == {"fatos": ["O nome dele é Theo", "Ele mora em Goiânia"]}


def test_lembrar_limpa_espacos_e_nao_repete(arquivo: Path) -> None:
    assert memoria.lembrar("  Gosta   de\nfutebol ", arquivo)[0]
    ok, mensagem = memoria.lembrar("gosta de futebol", arquivo)
    assert ok and "já lembrava" in mensagem
    assert memoria.carregar(arquivo) == ["Gosta de futebol"]


def test_lembrar_vazio_ou_longo_demais(arquivo: Path) -> None:
    assert memoria.lembrar("", arquivo) == (False, memoria.MSG_FATO_VAZIO)
    assert memoria.lembrar("   ", arquivo) == (False, memoria.MSG_FATO_VAZIO)
    assert memoria.lembrar(None, arquivo) == (False, memoria.MSG_FATO_VAZIO)
    ok, mensagem = memoria.lembrar("x" * (memoria.FATO_MAX + 1), arquivo)
    assert not ok and mensagem == memoria.MSG_FATO_LONGO
    assert memoria.carregar(arquivo) == []


def test_memoria_tem_limite_de_fatos(arquivo: Path) -> None:
    for i in range(memoria.MAX_FATOS):
        assert memoria.lembrar(f"fato número {i}", arquivo)[0]
    ok, mensagem = memoria.lembrar("um fato a mais", arquivo)
    assert not ok and mensagem == memoria.MSG_MEMORIA_CHEIA
    assert len(memoria.carregar(arquivo)) == memoria.MAX_FATOS


def test_esquecer_um_fato_e_tudo(arquivo: Path) -> None:
    memoria.lembrar("O nome dele é Theo", arquivo)
    memoria.lembrar("Ele mora em Goiânia", arquivo)
    ok, mensagem = memoria.esquecer("goiânia", arquivo)
    assert ok and "esqueci" in mensagem.lower()
    assert memoria.carregar(arquivo) == ["O nome dele é Theo"]
    ok, mensagem = memoria.esquecer("nada a ver", arquivo)
    assert not ok and mensagem == memoria.MSG_NAO_ACHEI
    ok, _ = memoria.esquecer("tudo", arquivo)
    assert ok and memoria.carregar(arquivo) == []
    ok, mensagem = memoria.esquecer("tudo", arquivo)
    assert ok and mensagem == memoria.MSG_MEMORIA_VAZIA


def test_arquivo_corrompido_nao_quebra(arquivo: Path) -> None:
    arquivo.parent.mkdir(parents=True)
    arquivo.write_text("isso nao e json {{{", encoding="utf-8")
    assert memoria.carregar(arquivo) == []
    assert memoria.lembrar("O nome dele é Theo", arquivo)[0]
    assert memoria.carregar(arquivo) == ["O nome dele é Theo"]
    arquivo.write_text('{"fatos": "nao e lista"}', encoding="utf-8")
    assert memoria.carregar(arquivo) == []
    arquivo.write_text('{"fatos": [1, null, " fato bom ", ""]}', encoding="utf-8")
    assert memoria.carregar(arquivo) == ["fato bom"]


def test_listar_e_fatos_para_prompt(arquivo: Path) -> None:
    assert memoria.listar(arquivo) == memoria.MSG_MEMORIA_VAZIA
    memoria.lembrar("O nome dele é Theo", arquivo)
    memoria.lembrar("Ele gosta de futebol", arquivo)
    texto = memoria.listar(arquivo)
    assert "O nome dele é Theo" in texto and "Ele gosta de futebol" in texto
    assert memoria.fatos_para_prompt(arquivo) == ["O nome dele é Theo", "Ele gosta de futebol"]
    # Teto de tamanho: ficam os mais recentes que cabem.
    assert memoria.fatos_para_prompt(arquivo, max_chars=25) == ["Ele gosta de futebol"]


# ------------------------------------------------------------------ ferramentas
def test_ferramentas_de_memoria_registradas_e_sem_permissao(arquivo: Path) -> None:
    for nome in ("lembrar", "esquecer", "o_que_voce_lembra"):
        assert nome in EXIGENCIAS and EXIGENCIAS[nome] is None  # sempre liberadas
        assert permitido(nome, dict(PADRAO))  # mesmo com tudo desligado
    registro = ToolRegistry(Settings.from_env(exigir_chave=False))
    for nome in ("lembrar", "esquecer", "o_que_voce_lembra"):
        assert nome in registro.names
        assert registro.get(nome) is not None
    # O provedor em si, apontado para o arquivo de teste.
    ferramentas = MemoriaTools(arquivo)
    assert "Guardado" in ferramentas.lembrar(fato="O nome dele é Theo")
    assert "Theo" in ferramentas.o_que_voce_lembra()
    assert "esqueci" in ferramentas.esquecer(o_que="Theo").lower()
    assert memoria.carregar(arquivo) == []


def test_persona_inclui_fatos_salvos_e_instrucoes() -> None:
    prompt = persona.build_system_prompt(
        {}, [], memoria=["O nome dele é Theo", "Ele mora em Goiânia"]
    )
    assert "O que voce lembra sobre o senhor" in prompt
    assert "- O nome dele é Theo" in prompt
    assert "- Ele mora em Goiânia" in prompt
    assert "lembrar" in prompt and "esquecer" in prompt
    assert "criado por Theo Marques Melo" in prompt
    sem = persona.build_system_prompt({}, [])
    assert "O que voce lembra sobre o senhor" not in sem
    assert "MEMORIA" in sem  # as instrucoes existem mesmo sem fatos


def test_memoria_so_muda_por_voz_sem_gerenciamento_na_tela(
    arquivo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """0.18.0: sem secao de memoria nas configuracoes; so a conversa muda a memoria."""
    monkeypatch.setattr(memoria, "caminho_memoria", lambda: arquivo)
    memoria.lembrar("O nome dele é Theo")
    api = ApiJs(
        carregar_settings=lambda: Settings.from_env(exigir_chave=False),
        abrir_url=lambda url: True,
        abrir_pasta=lambda pasta: True,
    )
    estado = api.estado_config()
    assert "memoria" not in estado  # a tela nem recebe os fatos
    assert not hasattr(api, "apagar_memoria")
    from jarvis.ui.api_config import METODOS_PUBLICOS

    assert "apagar_memoria" not in METODOS_PUBLICOS
    assert not hasattr(memoria, "apagar_fato_exato")
    orb = (Path(__file__).resolve().parents[1] / "src" / "jarvis" / "ui" / "orb.html").read_text(
        encoding="utf-8"
    )
    assert "cfg-memoria" not in orb and "apagar_memoria" not in orb
    # As ferramentas de voz continuam guardando, listando e esquecendo.
    ferramentas = MemoriaTools(arquivo)
    assert "Theo" in ferramentas.o_que_voce_lembra()
    assert "esqueci" in ferramentas.esquecer(o_que="Theo").lower()
    assert memoria.carregar(arquivo) == []


# ------------------------------------------------------------------------ vozes
def test_trinta_vozes_declaradas_e_selecionaveis() -> None:
    assert len(vozes.IDS) == 30
    assert len(set(vozes.IDS)) == 30
    for id_voz, descricao in vozes.VOZES:
        assert vozes.voz_valida(id_voz)
        assert descricao.strip()
    for nova in ("Achernar", "Sulafat", "Umbriel", "Pulcherrima", "Algieba", "Sadachbia"):
        assert nova in vozes.IDS
    # A configuracao aceita as vozes novas salvas pela janela.
    from jarvis.ui import preferencias

    preferencias.atualizar({"voz": "Sulafat"})
    assert Settings.from_env(exigir_chave=False).voice == "Sulafat"
    preferencias.atualizar({"voz": "VozInventada"})
    assert Settings.from_env(exigir_chave=False).voice == vozes.VOZ_PADRAO


def _wav_teste() -> bytes:
    saida = io.BytesIO()
    with wave.open(saida, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24_000)
        w.writeframes(b"\x00\x10" * 2400)
    return saida.getvalue()


class _TtsFalso:
    """Cliente Gemini falso: devolve o WAV de teste e conta as chamadas."""

    chamadas = 0
    ultimo_modelo = ""
    ultima_voz = ""

    def __init__(self, chave: str) -> None:
        assert chave == "chave-do-usuario"
        self.models = self

    def generate_content(self, *, model: str, contents: Any, config: Any) -> Any:
        type(self).chamadas += 1
        type(self).ultimo_modelo = model
        voz = config.speech_config.voice_config
        type(self).ultima_voz = getattr(voz, "voice", None) or voz.prebuilt_voice_config.voice_name
        parte = SimpleNamespace(
            inline_data=SimpleNamespace(data=_wav_teste(), mime_type="audio/wav")
        )
        return SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[parte]))])


def test_amostra_gerada_na_hora_e_guardada(tmp_path: Path) -> None:
    _TtsFalso.chamadas = 0
    pasta = tmp_path / "amostras"
    dados, mensagem = vozes.amostra_data_url(
        "Achernar", "chave-do-usuario", fabrica=_TtsFalso, pasta_usuario=pasta
    )
    assert mensagem == "" and dados is not None
    bruto = base64.b64decode(dados.split(",", 1)[1])
    assert bruto.startswith(b"RIFF")
    assert _TtsFalso.chamadas == 1
    assert _TtsFalso.ultimo_modelo == vozes.MODELO_TTS
    assert _TtsFalso.ultima_voz == "Achernar"
    # Guardou na pasta do usuario: a segunda vez nao chama o TTS de novo.
    assert (pasta / "Achernar.wav").is_file()
    dados2, _ = vozes.amostra_data_url(
        "Achernar", "chave-do-usuario", fabrica=_TtsFalso, pasta_usuario=pasta
    )
    assert dados2 == dados and _TtsFalso.chamadas == 1
    assert vozes.tem_amostra("Achernar", pasta)


def test_amostra_sem_chave_ou_com_erro_avisa_sem_quebrar(tmp_path: Path) -> None:
    pasta = tmp_path / "amostras"
    dados, mensagem = vozes.amostra_data_url("Sulafat", "", pasta_usuario=pasta)
    assert dados is None and mensagem == vozes.MSG_SEM_CHAVE

    def fabrica_quebrada(chave: str) -> Any:
        raise RuntimeError("sem internet")

    dados, mensagem = vozes.amostra_data_url(
        "Sulafat", "chave-do-usuario", fabrica=fabrica_quebrada, pasta_usuario=pasta
    )
    assert dados is None and mensagem == vozes.MSG_GERAR_FALHOU
    assert not (pasta / "Sulafat.wav").exists()
    # Voz invalida nunca gera nada.
    assert vozes.amostra_data_url("../Sulafat", "chave-do-usuario", pasta_usuario=pasta)[0] is None
