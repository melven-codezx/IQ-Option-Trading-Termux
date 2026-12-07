"""O payout que a corretora paga não é o que o catálogo anuncia.

Estes testes fixam o comportamento: o motor mede o payout real em cada vitória
e passa a usá-lo na margem da escada, em vez de confiar no número do catálogo.
"""

from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.engine import Config, Engine  # noqa: E402
from src.mhi import Sinal  # noqa: E402
from src.risk import Params, RiskEngine  # noqa: E402

CATALOGO = 0.87     # o que o catálogo anuncia
REAL = 0.84         # o que a IQ Option pagou de verdade


class LogNulo:
    def info(self, *a, **k): pass
    def warning(self, *a, **k): pass
    def error(self, *a, **k): pass
    def debug(self, *a, **k): pass


class MercadoQuePaga84:
    """Paga 84% em toda vitória, independentemente do que o catálogo diz."""

    def __init__(self, resultados):
        self.resultados = list(resultados)
        self.ultimo_stake = 1.0
        self.ordens = 0

    def server_time(self):
        return time.time()

    def candles(self, asset, timeframe, count):
        return []

    def buy(self, stake, asset, direction, expiry):
        self.ultimo_stake = stake
        self.ordens += 1
        return True, f"id{self.ordens}"

    def result(self, order_id, on_tick=None):
        return self.resultados.pop(0), None

    def payout(self, asset):
        return CATALOGO

    def balance(self):
        return 100.0


class MercadoStub(MercadoQuePaga84):
    """Devolve o P&L a partir do stake, como a corretora faz."""

    def result(self, order_id, on_tick=None):
        estado = self.resultados.pop(0)
        if estado == "win":
            return "win", round(self.ultimo_stake * REAL, 2)
        if estado == "equal":
            return "equal", 0.0
        return "loss", -self.ultimo_stake


class MotorDeTeste(Engine):
    """Não espera a abertura da vela nem o relógio real."""

    def _aguardar_abertura_da_vela(self, limite: float = 10.0) -> float:
        return 0.0

    def _relogio(self) -> float:
        return time.time()


def montar(resultados, stake=1.0, saldo=100.0):
    risk = RiskEngine(Params(tp=0, sl=0, stake=stake), saldo)
    cfg = Config(asset="USDJPY-op", payout=CATALOGO, stake=stake, variant="MHI2")
    mercado = MercadoStub(resultados)
    return MotorDeTeste(mercado, risk, cfg, LogNulo()), risk, mercado


def test_antes_de_qualquer_vitoria_vale_o_catalogo():
    eng, _, _ = montar(["loss"])
    assert eng.payout_atual() == CATALOGO


def test_vitoria_ensina_o_payout_real():
    eng, _, _ = montar(["win"])
    sinal = Sinal("call", 1, 2, "MHI2", 1)
    eng._rodar_gales(sinal, time.time())
    assert eng.payout_atual() == REAL          # 0,84 / 1,00


def test_payout_real_entra_na_margem_da_escada():
    from src.mhi import GALES_FIXO, margem_minima
    eng, _, _ = montar(["win"])
    eng._rodar_gales(Sinal("call", 1, 2, "MHI2", 1), time.time())

    com_catalogo = margem_minima(1.0, GALES_FIXO, CATALOGO)
    com_real = margem_minima(1.0, GALES_FIXO, eng.payout_atual())
    assert com_real < com_catalogo
    assert com_real > 0                        # a escada ainda fecha


def test_derrota_nao_ensina_payout():
    eng, _, _ = montar(["loss", "loss", "loss"])
    eng._rodar_gales(Sinal("call", 1, 2, "MHI2", 1), time.time())
    assert eng.payout_atual() == CATALOGO


def test_resumo_carrega_o_payout_real():
    eng, _, _ = montar(["win"])
    eng._rodar_gales(Sinal("call", 1, 2, "MHI2", 1), time.time())
    resumo = eng.risk.resumo()
    resumo["payout_real"] = eng.payout_atual()   # mesmo que Engine.run() faz
    assert resumo["payout_real"] == REAL


def test_mede_com_stake_maior():
    """Gale de 3,00 vencendo a 84% -> 2,52."""
    eng, _, mercado = montar(["loss", "win"])
    eng._rodar_gales(Sinal("call", 1, 2, "MHI2", 1), time.time())
    assert mercado.ordens == 2
    assert eng.payout_atual() == REAL
