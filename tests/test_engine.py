"""Testes do motor: janela de entrada, quadrante anterior, gales, resiliência."""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.engine import Config, Engine  # noqa: E402
from src.mhi import inicio_do_quadrante  # noqa: E402
from src.risk import Params, RiskEngine  # noqa: E402

BASE = 1796462400.0        # 09:20:00 UTC — início de quadrante


class LogNulo:
    def info(self, *a, **k): pass
    def warning(self, *a, **k): pass
    def error(self, *a, **k): pass
    def debug(self, *a, **k): pass


def velas_de(minuto_ini: int, n: int, padrao=("v", "v", "r")):
    """n velas M1 a partir de `minuto_ini`, com o padrão de cores dado."""
    saida = []
    for i in range(n):
        cor = padrao[i % len(padrao)]
        if cor == "v":
            o, c = 1.00, 1.10
        elif cor == "r":
            o, c = 1.10, 1.00
        else:
            o, c = 1.00, 1.00
        saida.append({"from": BASE + minuto_ini * 60 + i * 60,
                      "to": BASE + minuto_ini * 60 + (i + 1) * 60,
                      "open": o, "close": c})
    return saida


def motor(variant="MHI1", stake=1.0):
    risk = RiskEngine(Params(stake=stake), 100.0)
    cfg = Config(asset="EURUSD-OTC", payout=0.87, variant=variant, stake=stake)
    return Engine(market=None, risk=risk, cfg=cfg, log=LogNulo())


# ─────────────────────────────────────────────────────────────────────
#  Janela de entrada — entra na vela certa, no começo dela
# ─────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("variante,minuto_ok", [
    ("MHI1", 0), ("MHI2", 1), ("MHI3", 2),
])
def test_entra_na_vela_da_variante(variante, minuto_ok):
    eng = motor(variante)
    assert eng._janela_de_entrada(BASE + minuto_ok * 60 + 1) is True

    # uma vela antes não entra
    if minuto_ok > 0:
        assert eng._janela_de_entrada(BASE + (minuto_ok - 1) * 60 + 1) is False
    # uma vela depois também não
    assert eng._janela_de_entrada(BASE + (minuto_ok + 1) * 60 + 1) is False


def test_nao_entra_atrasado():
    eng = motor("MHI1")
    assert eng._janela_de_entrada(BASE + 1) is True
    assert eng._janela_de_entrada(BASE + 2.9) is True
    assert eng._janela_de_entrada(BASE + 5) is False
    assert eng._janela_de_entrada(BASE + 30) is False


def test_janela_se_repete_a_cada_cinco_velas():
    eng = motor("MHI2")
    for q in range(4):
        assert eng._janela_de_entrada(BASE + q * 300 + 60 + 1) is True


# ─────────────────────────────────────────────────────────────────────
#  Quadrante anterior
# ─────────────────────────────────────────────────────────────────────
def test_pega_as_tres_ultimas_do_quadrante_anterior():
    eng = motor("MHI1")
    # quadrante anterior completo: posições 0..4 = v v r v r
    anteriores = velas_de(0, 5, padrao=("v", "v", "r", "v", "r"))
    agora = BASE + 300 + 1                 # começo do quadrante seguinte
    sel = eng._ultimas_do_quadrante_anterior(anteriores, agora)

    assert len(sel) == 3
    # posições 2, 3 e 4 → cores r, v, r
    assert [v["from"] for v in sel] == [BASE + 120, BASE + 180, BASE + 240]


def test_nao_mistura_quadrante_seguinte():
    eng = motor("MHI1")
    velas = velas_de(0, 10)
    agora = BASE + 300 + 1
    sel = eng._ultimas_do_quadrante_anterior(velas, agora)
    assert all(v["from"] < BASE + 300 for v in sel)


def test_quadrante_incompleto_devolve_o_que_existe():
    eng = motor("MHI1")
    velas = velas_de(0, 2)                 # só 2 velas no quadrante anterior
    sel = eng._ultimas_do_quadrante_anterior(velas, BASE + 300 + 1)
    assert len(sel) == 2


# ─────────────────────────────────────────────────────────────────────
#  Velas fechadas
# ─────────────────────────────────────────────────────────────────────
def test_descarta_a_vela_em_formacao():
    eng = motor()
    velas = velas_de(0, 3)
    agora = BASE + 120 + 30                # no meio da 3ª vela
    fechadas = eng._apenas_fechadas(velas, agora, 60)
    assert len(fechadas) == 2


def test_aceita_vela_fechada_no_limite():
    eng = motor()
    velas = velas_de(0, 3)
    fechadas = eng._apenas_fechadas(velas, BASE + 180, 60)
    assert len(fechadas) == 3


# ─────────────────────────────────────────────────────────────────────
#  Relógio e próximo instante de entrada
# ─────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("variante,dentro,esperado_offset", [
    # estamos na vela 1 (:20:30). MHI1 já passou → próxima é :25:00 = +270s
    ("MHI1", 30, 270),
    # MHI2 entra na vela 2 (:21:00), ainda à frente = +30s
    ("MHI2", 30, 30),
    # MHI3 entra na vela 3 (:22:00) = +90s
    ("MHI3", 30, 90),
    # já passamos a vela de entrada → volta no próximo quadrante
    ("MHI2", 90, 270),      # :21:30 → próxima vela 2 é :26:00
    ("MHI3", 150, 270),     # :22:30 → próxima vela 3 é :27:00
])
def test_proximo_instante_de_entrada(variante, dentro, esperado_offset):
    eng = motor(variante)
    agora = BASE + dentro
    alvo = eng._proximo_instante_de_entrada(agora)
    assert alvo - agora == esperado_offset


def test_proximo_instante_nunca_esta_no_passado():
    eng = motor("MHI3")
    for s in range(0, 300, 7):
        assert eng._proximo_instante_de_entrada(BASE + s) > BASE + s


# ─────────────────────────────────────────────────────────────────────
#  Risco
# ─────────────────────────────────────────────────────────────────────
def test_para_na_meta_de_lucro():
    risk = RiskEngine(Params(tp=5.0, sl=0.0, stake=1.0), 100.0)
    risk.registrar_ciclo([(1.0, 6.0)], 6.0)
    assert risk.pode_operar()[0].value == "meta_de_lucro_atingida"


def test_para_na_meta_de_perda():
    risk = RiskEngine(Params(tp=0.0, sl=5.0, stake=1.0), 100.0)
    risk.registrar_ciclo([(1.0, -6.0)], -6.0)
    assert risk.pode_operar()[0].value == "meta_de_perda_atingida"


def test_para_sem_saldo():
    risk = RiskEngine(Params(stake=50.0), 10.0)
    assert risk.pode_operar()[0].value == "saldo_insuficiente"


def test_limite_de_ciclos():
    risk = RiskEngine(Params(stake=1.0, max_ciclos=2), 100.0)
    risk.registrar_ciclo([(1.0, 0.87)], 0.87)
    risk.registrar_ciclo([(1.0, 0.87)], 0.87)
    assert risk.pode_operar()[0].value == "limite_de_ciclos"


def test_drawdown_registrado():
    risk = RiskEngine(Params(stake=1.0), 100.0)
    risk.registrar_ciclo([(1.0, 10.0)], 10.0)     # pico 110
    risk.registrar_ciclo([(1.0, -11.0)], -11.0)   # 99
    assert risk.e.pico == 110.0
    assert risk.e.drawdown == pytest.approx(0.10, abs=0.001)


# ─────────────────────────────────────────────────────────────────────
#  Resiliência — queda de rede no meio da operação
# ─────────────────────────────────────────────────────────────────────
class MercadoInstavel:
    """Falha nas primeiras N leituras do relógio e depois funciona."""

    def __init__(self, falhas=2, base=BASE):
        self.falhas = falhas
        self.base = base
        self.compras = 0
        self.leituras = 0
        self.ultimo_stake = 0.0

    def server_time(self):
        self.leituras += 1
        if self.leituras <= self.falhas:
            raise ConnectionError("network is unreachable")
        # sempre no primeiro segundo de um quadrante → janela de entrada aberta
        return self.base + 0.5

    def candles(self, asset, timeframe, count):
        velas = []
        for i in range(5):
            cor = ("v", "v", "r", "v", "r")[i]
            o, c = (1.0, 1.1) if cor == "v" else (1.1, 1.0)
            f = self.base - 300 + i * 60
            velas.append({"from": f, "to": f + 60, "open": o, "close": c})
        return velas

    def buy(self, stake, asset, direction, expiry):
        self.compras += 1
        self.ultimo_stake = float(stake)
        return True, f"ORD{self.compras}"

    def result(self, order_id, on_tick=None):
        return "win", self.ultimo_stake * 0.87

    def payout(self, asset): return 0.87
    def balance(self): return 100.0


def test_sobrevive_a_quedas_de_rede_e_opera_depois(monkeypatch):
    """Duas falhas de rede seguidas não podem derrubar o robô."""
    monkeypatch.setattr("src.engine.time.sleep", lambda s: None)

    mercado = MercadoInstavel(falhas=2)
    risk = RiskEngine(Params(stake=1.0, max_ciclos=1), 100.0)
    cfg = Config(asset="EURUSD-OTC", payout=0.87, variant="MHI1", stake=1.0)

    resumo = Engine(mercado, risk, cfg, LogNulo()).run()

    assert resumo["ciclos"] == 1, "deveria ter operado depois de reconectar"
    assert resumo["vitorias"] == 1
    assert mercado.compras == 1


def test_encerra_apos_dez_falhas_consecutivas(monkeypatch):
    """Sem conexão nenhuma, o robô para em vez de insistir para sempre."""
    monkeypatch.setattr("src.engine.time.sleep", lambda s: None)

    class MercadoMorto:
        def server_time(self): raise ConnectionError("sem rede")
        def candles(self, *a): raise ConnectionError("sem rede")
        def buy(self, *a): raise ConnectionError("sem rede")
        def result(self, *a, **k): raise ConnectionError("sem rede")
        def payout(self, a): return 0.0
        def balance(self): return 100.0

    risk = RiskEngine(Params(stake=1.0), 100.0)
    cfg = Config(asset="EURUSD-OTC", payout=0.87, variant="MHI1", stake=1.0)
    eng = Engine(MercadoMorto(), risk, cfg, LogNulo())

    resumo = eng.run()
    assert resumo["ciclos"] == 0
    assert resumo["pnl"] == 0.0
