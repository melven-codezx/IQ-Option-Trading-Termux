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
    MULTIPLICADOR_GALE,
    analisar,
    cor,
    entrada_da_variante,
    exposicao_da_escada,
    margem_minima,
    gales_da_variante,
    QUADRANTE,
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
#  Gales: 2 fixos, multiplicador 2,2
# ─────────────────────────────────────────────────────────────────────
def test_gales_fixos_em_dois():
    assert GALES_FIXO == 2
    for v in ("MHI1", "MHI2", "MHI3"):
        assert gales_da_variante(v) == 2


def test_multiplicador_e_dois_virgula_dois():
    assert MULTIPLICADOR_GALE == 2.2


def test_velas_do_ciclo():
    assert velas_do_ciclo("MHI1") == 3
    assert velas_do_ciclo("MHI2") == 3
    assert velas_do_ciclo("MHI3") == 3


@pytest.mark.parametrize("variante,gale,vela_esperada", [
    ("MHI1", 0, 1), ("MHI1", 1, 2), ("MHI1", 2, 3),
    ("MHI2", 0, 2), ("MHI2", 1, 3), ("MHI2", 2, 4),
    ("MHI3", 0, 3), ("MHI3", 1, 4), ("MHI3", 2, 5),
])
def test_vela_de_cada_gale(variante, gale, vela_esperada):
    assert vela_do_gale(variante, gale) == vela_esperada


def test_ciclo_cabe_no_quadrante_em_todas_as_variantes():
    """Com 2 gales a MHI3 não precisa mais atravessar para o quadrante seguinte."""
    for variante in ("MHI1", "MHI2", "MHI3"):
        assert vela_do_gale(variante, GALES_FIXO) <= QUADRANTE


# ─────────────────────────────────────────────────────────────────────
#  Escada: cada gale é 2,2× o anterior
# ─────────────────────────────────────────────────────────────────────
def test_escada_teorica_com_base_um():
    assert stake_do_gale(1.0, 0) == 1.00
    assert stake_do_gale(1.0, 1) == 2.20
    assert stake_do_gale(1.0, 2) == 4.84


def test_escada_teorica_com_base_dois():
    assert [stake_do_gale(2.0, g) for g in range(3)] == [2.00, 4.40, 9.68]


def test_cada_gale_e_dois_virgula_dois_vezes_o_anterior():
    anterior = stake_do_gale(5.0, 0)
    for g in (1, 2):
        atual = stake_do_gale(5.0, g)
        assert atual == pytest.approx(anterior * MULTIPLICADOR_GALE, abs=0.01)
        anterior = atual


def test_arredondamento_nunca_cai_para_o_dobro():
    """2,20 arredondado para baixo viraria 2 — justamente o que foi rejeitado."""
    assert stake_inteiro(1.0, 1) == 3, "2,2 tem que virar 3, não 2"
    assert stake_inteiro(1.0, 2) == 5


def test_stake_inteiro_por_base():
    assert [stake_inteiro(1.0, g) for g in range(3)] == [1, 3, 5]
    assert [stake_inteiro(2.0, g) for g in range(3)] == [2, 5, 10]
    assert [stake_inteiro(5.0, g) for g in range(3)] == [5, 11, 25]


def test_stake_inteiro_nunca_e_menor_que_o_teorico():
    for base in (1.0, 2.0, 3.0, 7.0, 12.5):
        for g in range(GALES_FIXO + 1):
            assert stake_inteiro(base, g) >= stake_do_gale(base, g)


def test_stake_inteiro_respeita_o_minimo():
    assert stake_inteiro(1.0, 0) >= 1


def test_exposicao_da_escada():
    assert exposicao_da_escada(1.0, GALES_FIXO) == pytest.approx(9.0)
    assert exposicao_da_escada(2.0, GALES_FIXO) == pytest.approx(17.0)


def test_margem_minima_positiva_no_payout_tipico():
    for payout in (0.86, 0.87, 0.90, 0.92):
        assert margem_minima(2.0, GALES_FIXO, payout) > 0, f"escada nao fecha @{payout}"


def test_margem_minima_detecta_escada_quebrada():
    """Payout baixo demais: um gale vencedor ainda fecharia no vermelho."""
    assert margem_minima(1.0, GALES_FIXO, 0.50) <= 0


def test_variante_valida():
    assert variante_valida("MHI1") and variante_valida("mhi2")
    assert not variante_valida("MHI0")
    assert not variante_valida("")
