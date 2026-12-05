"""Testes do broker sem tocar na rede.

Cobrem justamente os pontos onde o robô já quebrou uma vez:
  - reconexão depois de queda de rede
  - leitura do resultado de uma ordem
  - ativo fora do mapa de instrumentos
"""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.broker import Broker, ConnectionLost  # noqa: E402


class LogNulo:
    def info(self, *a, **k): pass
    def warning(self, *a, **k): pass
    def error(self, *a, **k): pass
    def debug(self, *a, **k): pass


class ApiFalsa:
    """Imita o pouco que o Broker usa da IQ_Option."""

    def __init__(self, falhar_n=0, resultado=None):
        self.falhar_n = falhar_n
        self.resultado = resultado or {}
        self.chamadas = 0
        self.reconectou = 0

    def get_server_timestamp(self):
        self.chamadas += 1
        if self.falhar_n > 0:
            self.falhar_n -= 1
            raise ConnectionError("connection reset by peer")
        return 1796462400.0

    def get_async_order(self, order_id):
        return self.resultado

    def connect(self):
        return True, "success"


def broker_com(api) -> Broker:
    b = Broker(LogNulo())
    b.api = api
    b._reconnect = lambda: setattr(api, "reconectou", api.reconectou + 1)
    return b


# ─────────────────────────────────────────────────────────────────────
#  Reconexão
# ─────────────────────────────────────────────────────────────────────
def test_reconecta_e_repete_depois_de_queda_de_rede():
    api = ApiFalsa(falhar_n=1)
    b = broker_com(api)

    assert b.server_time() == 1796462400.0
    assert api.reconectou == 1, "deveria ter reconectado uma vez"


def test_nao_reconecta_em_erro_que_nao_e_de_rede():
    class ApiRuim(ApiFalsa):
        def get_server_timestamp(self):
            raise ValueError("payload invalido")

    api = ApiRuim()
    b = broker_com(api)

    with pytest.raises(ValueError):
        b.server_time()
    assert api.reconectou == 0, "erro de lógica não deve disparar reconexão"


def test_segunda_falha_propaga():
    api = ApiFalsa(falhar_n=2)
    b = broker_com(api)

    with pytest.raises(ConnectionError):
        b.server_time()
    assert api.reconectou == 1, "só uma tentativa de reconexão"


def test_identifica_erros_de_rede():
    from src.broker import Broker as B
    assert B._looks_like_network(TimeoutError("timed out"))
    assert B._looks_like_network(ConnectionResetError("reset"))
    assert B._looks_like_network(OSError("socket closed"))
    assert not B._looks_like_network(KeyError("ativo"))


# ─────────────────────────────────────────────────────────────────────
#  Instrumentos
# ─────────────────────────────────────────────────────────────────────
def test_ativo_desconhecido_nao_entra_em_laco_infinito():
    """A biblioteca engole o KeyError e reconecta para sempre. Nós não."""
    b = broker_com(ApiFalsa())
    with pytest.raises(KeyError):
        b.candles("ATIVO-QUE-NAO-EXISTE-XYZ", 60, 5)


# ─────────────────────────────────────────────────────────────────────
#  Resultado de ordem
# ─────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("creditado,stake,esperado,pl", [
    (187.0, 100.0, "win", 87.0),      # 100 apostado, 187 devolvido
    (0.0, 100.0, "loose", -100.0),    # perdeu tudo
    (100.0, 100.0, "equal", 0.0),     # devolvido, empate
    (1.87, 1.0, "win", 0.87),
])
def test_interpreta_option_closed(creditado, stake, esperado, pl):
    resultado, liquido = Broker._interpretar(
        {"amount": stake, "profit_amount": creditado}, 1
    )
    assert resultado == esperado
    assert liquido == pytest.approx(pl, abs=0.01)


def test_interpreta_por_rotulo_quando_faltam_numeros():
    assert Broker._interpretar({"status": "win"}, 1)[0] == "win"
    assert Broker._interpretar({"win": "loose"}, 1)[0] == "loose"
    assert Broker._interpretar({"status": "tie"}, 1)[0] == "equal"


def test_resultado_ilegivel_levanta_erro():
    with pytest.raises(ConnectionLost):
        Broker._interpretar({"foo": "bar"}, 1)


def test_result_le_a_ordem_fechada():
    api = ApiFalsa(resultado={
        "option-closed": {"msg": {"amount": 2.0, "profit_amount": 3.74}}
    })
    b = broker_com(api)
    resultado, pl = b.result(123, limite=1.0)
    assert resultado == "win"
    assert pl == pytest.approx(1.74, abs=0.01)


def test_result_sem_resposta_estoura_prazo():
    b = broker_com(ApiFalsa(resultado={}))
    with pytest.raises(ConnectionLost):
        b.result(123, limite=1.0)


# ─────────────────────────────────────────────────────────────────────
#  Stake
# ─────────────────────────────────────────────────────────────────────
def test_buy_recusa_stake_abaixo_do_minimo():
    b = broker_com(ApiFalsa())
    with pytest.raises(ValueError):
        b.buy(0.4, "EURUSD-OTC", "call", 1)
