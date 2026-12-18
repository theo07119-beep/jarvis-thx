import math
import struct

from jarvis.confirmacao import Confirmacoes, eh_nao, eh_sim
from jarvis.voz_dono import carregar_perfil, eh_dono, salvar_perfil, semelhanca, treinar


def _tom(freq, segundos=0.6, taxa=16000):
    return struct.pack(
        f"<{int(segundos*taxa)}h",
        *[int(12000*math.sin(2*math.pi*freq*i/taxa)) for i in range(int(segundos*taxa))])


def test_voz_dono_reconhece_mesma_voz_e_recusa_outra():
    perfil = treinar([_tom(140), _tom(145), _tom(138)])
    assert perfil
    assert semelhanca(perfil, _tom(142)) > semelhanca(perfil, _tom(320))
    assert eh_dono(perfil, _tom(142))


def test_perfil_salva_e_carrega(tmp_path):
    perfil = treinar([_tom(140)])
    caminho = tmp_path / "voz.json"
    salvar_perfil(perfil, caminho)
    assert carregar_perfil(caminho) == perfil
    assert carregar_perfil(tmp_path / "nada.json") == []


def test_confirmacao_sim_executa_nao_cancela():
    feito = []
    c = Confirmacoes()
    pergunta = c.pedir("enviar a mensagem", lambda: feito.append(1) or "Enviado.")
    assert "sim" in pergunta and c.aguardando
    assert c.responder("talvez") is None and not feito
    assert c.responder("sim") == "Enviado." and feito == [1]
    c.pedir("apagar o arquivo", lambda: feito.append(2))
    assert "Cancelado" in c.responder("não") and feito == [1]
    assert eh_sim("pode sim") and eh_nao("cancela")
