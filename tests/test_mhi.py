"""Testes da regra MHI — a parte que estava errada na primeira versão."""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.mhi import (  # noqa: E402
    ANALISE,
    ENTRADA_POR_VARIANTE,
    GALES_FIXO,
    analisar,
    cor,
    entrada_da_variante,
    exposicao_da_escada,
    gales_da_variante,
    inicio_do_quadrante,
    posicao_no_quadrante,
    stake_do_gale,
    stake_inteiro,
    variante_valida,
    vela_do_gale,
    velas_do_ciclo,
)


def vela(open_, close):
    return {"open": open_, "close": close, "from": 0, "to": 60}


VERDE = vela(1.0, 1.1)
VERMELHA = vela(1.1, 1.0)
DOJI = vela(1.0, 1.0)


# ─────────────────────────────────────────────────────────────────────
#  Cor da vela
# ─────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("candle,esperado", [
    (VERDE, 1), (VERMELHA, 0), (DOJI, -1),
])
def test_cor(candle, esperado):
    assert cor(candle) == esperado


# ─────────────────────────────────────────────────────────────────────
#  Quadrantes
# ─────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("minuto,esperado", [
    (0, 0), (1, 1), (2, 2), (3, 3), (4, 4),
    (5, 0), (9, 4), (10, 0), (14, 4),
    (55, 0), (59, 4),
])
def test_posicao_no_quadrante(minuto, esperado):
    ts = 1796462400 + minuto * 60      # 09:20:00 UTC
    assert posicao_no_quadrante(ts) == esperado


def test_inicio_do_quadrante_alinha_em_5_minutos():
    ts = 1796462400 + 7 * 60 + 23      # :27:23
    inicio = inicio_do_quadrante(ts)
    assert inicio % 300 == 0
    assert inicio <= ts < inicio + 300
    assert posicao_no_quadrante(inicio) == 0


def test_inicio_da_mesma_vela_e_igual_para_qualquer_segundo():
    base = 1796462400
    assert inicio_do_quadrante(base + 3) == inicio_do_quadrante(base + 57)


# ─────────────────────────────────────────────────────────────────────
#  Análise: minoria define a direção
# ─────────────────────────────────────────────────────────────────────
def test_duas_verdes_uma_vermelha_vira_put():
    sinal = analisar([VERDE, VERDE, VERMELHA])
    assert sinal is not None
    assert sinal.direcao == "put"
    assert (sinal.verdes, sinal.vermelhas) == (2, 1)


def test_duas_vermelhas_uma_verde_vira_call():
    sinal = analisar([VERMELHA, VERDE, VERMELHA])
    assert sinal is not None
    assert sinal.direcao == "call"
    assert (sinal.verdes, sinal.vermelhas) == (1, 2)


def test_doji_invalida_o_sinal():
    assert analisar([VERDE, DOJI, VERMELHA]) is None


def test_menos_de_tres_velas_nao_gera_sinal():
    assert analisar([VERDE, VERMELHA]) is None
    assert analisar([]) is None


def test_variante_invalida_levanta_erro():
    with pytest.raises(ValueError):
        analisar([VERDE, VERDE, VERMELHA], "MHI9")


def test_usa_apenas_as_tres_ultimas_velas():
    # cinco verdes + três vermelhas → a janela são as 3 últimas (vermelhas)
    velas = [VERDE] * 5 + [VERMELHA] * 3
    sinal = analisar(velas)
    assert sinal.direcao == "call"          # minoria = verde... 0 verdes? não: 0v x 3r
    assert (sinal.verdes, sinal.vermelhas) == (0, 3)


# ─────────────────────────────────────────────────────────────────────
#  MHI1 / MHI2 / MHI3 — entrada na 1ª, 2ª, 3ª vela
# ─────────────────────────────────────────────────────────────────────
def test_entrada_por_variante_e_a_definicao_correta():
    assert ENTRADA_POR_VARIANTE == {"MHI1": 0, "MHI2": 1, "MHI3": 2}


@pytest.mark.parametrize("variante,vela_esperada", [
    ("MHI1", 0), ("MHI2", 1), ("MHI3", 2),
])
def test_entrada_da_variante(variante, vela_esperada):
    assert entrada_da_variante(variante) == vela_esperada


def test_analise_nao_muda_com_a_variante():
    """A direção é a mesma; o que muda é só a vela de entrada."""
    velas = [VERDE, VERDE, VERMELHA]
    direcoes = {analisar(velas, v).direcao for v in ("MHI1", "MHI2", "MHI3")}
    assert direcoes == {"put"}


def test_vela_de_entrada_marcada_no_sinal():
    assert analisar([VERDE, VERDE, VERMELHA], "MHI1").vela_entrada == 0
    assert analisar([VERDE, VERDE, VERMELHA], "MHI2").vela_entrada == 1
    assert analisar([VERDE, VERDE, VERMELHA], "MHI3").vela_entrada == 2


# ─────────────────────────────────────────────────────────────────────
#  Gales: 3 fixos, velas seguintes
# ─────────────────────────────────────────────────────────────────────
def test_gales_fixos_em_tres():
    assert GALES_FIXO == 3
    for v in ("MHI1", "MHI2", "MHI3"):
        assert gales_da_variante(v) == 3


def test_velas_do_ciclo():
    assert velas_do_ciclo("MHI1") == 4
    assert velas_do_ciclo("MHI2") == 4
    assert velas_do_ciclo("MHI3") == 4


@pytest.mark.parametrize("variante,gale,vela_esperada", [
    ("MHI1", 0, 1), ("MHI1", 1, 2), ("MHI1", 2, 3), ("MHI1", 3, 4),
    ("MHI2", 0, 2), ("MHI2", 1, 3), ("MHI2", 2, 4), ("MHI2", 3, 5),
    ("MHI3", 0, 3), ("MHI3", 1, 4), ("MHI3", 2, 5), ("MHI3", 3, 6),
])
def test_vela_de_cada_gale(variante, gale, vela_esperada):
    assert vela_do_gale(variante, gale) == vela_esperada


def test_mhi3_terceiro_gale_atravessa_o_quadrante():
    """Decisão do operador: o ciclo da MHI3 vai até a vela 6."""
    assert posicao_no_quadrante(300) == 0          # vela 6 = 1ª do quadrante seguinte
    assert vela_do_gale("MHI3", 3) == 6


# ─────────────────────────────────────────────────────────────────────
#  Escada de recuperação
# ─────────────────────────────────────────────────────────────────────
def test_escada_com_base_um_e_payout_87():
    assert stake_do_gale(1.0, 0, 0.87) == 1.00
    assert stake_do_gale(1.0, 1, 0.87) == 2.30
    assert stake_do_gale(1.0, 2, 0.87) == 4.95
    assert stake_do_gale(1.0, 3, 0.87) == 10.63


def test_cada_gale_recupera_o_perdido_e_lucra_a_base():
    base, payout = 1.0, 0.87
    perdido = 0.0
    for g in range(4):
        stake = stake_do_gale(base, g, payout)
        # se este gale ganhar, o resultado do ciclo tem que ser positivo
        liquido = stake * payout - perdido
        assert liquido > 0, f"gale {g} nao cobre a escada"
        perdido += stake


def test_exposicao_da_escada_usa_stakes_inteiros():
    # teórico daria 18,88; a corretora só aceita inteiro, então 1+2+5+11 = 19
    assert exposicao_da_escada(1.0, 3, 0.87) == pytest.approx(19.0, abs=0.01)


def test_stake_inteiro_nunca_deixa_o_gale_no_prejuizo():
    base, payout = 1.0, 0.87
    perdido = 0.0
    for g in range(4):
        n = stake_inteiro(base, g, payout)
        assert isinstance(n, int) and n >= 1
        assert n * payout > perdido, f"gale {g} nao cobre a perda"
        perdido += n


def test_stake_inteiro_com_base_um():
    assert [stake_inteiro(1.0, g, 0.87) for g in range(4)] == [1, 2, 5, 11]


def test_variante_valida():
    assert variante_valida("MHI1") and variante_valida("mhi2")
    assert not variante_valida("MHI0")
    assert not variante_valida("")
