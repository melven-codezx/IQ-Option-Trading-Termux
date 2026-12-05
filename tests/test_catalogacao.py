"""Testes da catalogação: qual MHI está funcionando em cada par."""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.catalogacao import (  # noqa: E402
    Desempenho,
    _direcao_do_quadrante,
    _indexar,
    _simular_ciclo,
    avaliar,
)

BASE = 1796400000          # múltiplo de 300 → início de quadrante

VERDE = (1.0, 1.1)
VERMELHO = (1.1, 1.0)
DOJI = (1.0, 1.0)


def quadrante(indice_q: int, cores: list[str]) -> list[dict]:
    """Monta as 5 velas de um quadrante a partir de uma lista de cores."""
    mapa = {"v": VERDE, "r": VERMELHO, "d": DOJI}
    inicio = BASE + indice_q * 300
    velas = []
    for pos, cor in enumerate(cores):
        o, c = mapa[cor]
        f = inicio + pos * 60
        velas.append({"from": f, "to": f + 60, "open": o, "close": c})
    return velas


# ─────────────────────────────────────────────────────────────────────
#  Índice e direção
# ─────────────────────────────────────────────────────────────────────
def test_indexa_por_quadrante_e_posicao():
    velas = quadrante(0, ["v", "r", "v", "r", "v"])
    mapa = _indexar(velas)
    assert len(mapa) == 5
    assert all(q == BASE for q, _ in mapa)
    assert sorted(p for _, p in mapa) == [0, 1, 2, 3, 4]


def test_direcao_pela_minoria():
    mapa = _indexar(quadrante(0, ["v", "v", "v", "v", "r"]))
    # últimas 3 = posições 2,3,4 = v, v, r → minoria vermelha → put
    assert _direcao_do_quadrante(mapa, BASE) == "put"


def test_direcao_minoria_verde():
    mapa = _indexar(quadrante(0, ["v", "v", "r", "r", "r"]))
    # últimas 3 = r, r, r → minoria verde ausente → 0v x 3r → call
    assert _direcao_do_quadrante(mapa, BASE) == "call"


def test_doji_invalida_a_direcao():
    mapa = _indexar(quadrante(0, ["v", "v", "v", "v", "d"]))
    assert _direcao_do_quadrante(mapa, BASE) is None


def test_quadrante_incompleto_nao_tem_direcao():
    mapa = _indexar(quadrante(0, ["v", "v", "v"])[:-1])
    assert _direcao_do_quadrante(mapa, BASE) is None


# ─────────────────────────────────────────────────────────────────────
#  Simulação do ciclo
# ─────────────────────────────────────────────────────────────────────
def cenario(q0: list[str], q1: list[str], q2: list[str] | None = None):
    velas = quadrante(0, q0) + quadrante(1, q1)
    if q2:
        velas += quadrante(2, q2)
    return _indexar(velas)


def test_mhi1_vence_na_entrada():
    mapa = cenario(["v", "v", "v", "v", "r"], ["r", "v", "v", "v", "v"])
    gale, ganhou, empate = _simular_ciclo(mapa, BASE + 300, "MHI1", "put")
    assert (gale, ganhou, empate) == (0, True, False)


def test_mhi1_vence_no_gale_1():
    mapa = cenario(["v", "v", "v", "v", "r"], ["v", "r", "v", "v", "v"])
    gale, ganhou, empate = _simular_ciclo(mapa, BASE + 300, "MHI1", "put")
    assert (gale, ganhou) == (1, True)


def test_mhi1_perde_tudo_quando_as_quatro_velas_sao_verdes():
    mapa = cenario(["v", "v", "v", "v", "r"], ["v", "v", "v", "v", "v"])
    gale, ganhou, empate = _simular_ciclo(mapa, BASE + 300, "MHI1", "put")
    assert (gale, ganhou, empate) == (3, False, False)


def test_mhi1_empata_em_doji():
    mapa = cenario(["v", "v", "v", "v", "r"], ["d", "v", "v", "v", "v"])
    gale, ganhou, empate = _simular_ciclo(mapa, BASE + 300, "MHI1", "put")
    assert (gale, ganhou, empate) == (0, True, True)


def test_mhi3_atravessa_para_o_quadrante_seguinte():
    """MHI3 entra na vela 3 e o 3º gale cai na vela 6 = 1ª do quadrante seguinte."""
    # q0 análise → put. q1: pos2,3,4 verdes (perde), q2 pos0 verde (perde gale 3)
    mapa = cenario(
        ["v", "v", "v", "v", "r"],
        ["v", "v", "v", "v", "v"],
        ["v", "v", "v", "v", "v"],
    )
    gale, ganhou, empate = _simular_ciclo(mapa, BASE + 300, "MHI3", "put")
    assert (gale, ganhou) == (3, False)

    # agora q2 começa vermelho → o gale 3 da MHI3 vence lá
    mapa2 = cenario(
        ["v", "v", "v", "v", "r"],
        ["v", "v", "v", "v", "v"],
        ["r", "v", "v", "v", "v"],
    )
    gale2, ganhou2, _ = _simular_ciclo(mapa2, BASE + 300, "MHI3", "put")
    assert (gale2, ganhou2) == (3, True)


def test_sem_historico_suficiente_devolve_none():
    mapa = cenario(["v", "v", "v", "v", "r"], ["v", "v", "v", "v", "v"])
    # MHI3 gale 3 precisa da 1ª vela do quadrante seguinte, que não existe
    assert _simular_ciclo(mapa, BASE + 300, "MHI3", "put") is None


# ─────────────────────────────────────────────────────────────────────
#  Avaliação completa
# ─────────────────────────────────────────────────────────────────────
def test_avaliar_conta_um_ciclo_por_quadrante():
    velas = (quadrante(0, ["v", "v", "v", "v", "r"])
             + quadrante(1, ["r", "v", "v", "v", "v"])
             + quadrante(2, ["v", "v", "v", "v", "v"]))
    d = avaliar(velas, quadrantes=5)
    # quadrante 1 é avaliável; quadrante 2 precisa do 3 para a MHI3 fechar
    assert d["MHI1"].ciclos >= 1
    assert d["MHI1"].diretas == 1          # venceu de primeira no q1


def test_ciclo_nao_depende_de_velas_posteriores():
    """Sem vazamento de futuro: o ciclo do quadrante 1 não pode mudar por
    existirem velas depois dele. (A MHI3 é a exceção intencional: o 3º gale
    dela cai na 1ª vela do quadrante seguinte.)"""
    q0 = ["v", "v", "v", "v", "r"]      # análise → put
    q1 = ["v", "r", "v", "v", "v"]
    q2 = ["r", "v", "v", "v", "v"]

    sem_futuro = cenario(q0, q1)
    com_futuro = cenario(q0, q1, q2)

    for variante in ("MHI1", "MHI2"):
        assert (_simular_ciclo(sem_futuro, BASE + 300, variante, "put")
                == _simular_ciclo(com_futuro, BASE + 300, variante, "put")), \
            f"{variante} mudou de resultado por causa de velas futuras"

    # MHI1: entrada verde (perde) → gale 1 vermelho (vence)
    assert _simular_ciclo(sem_futuro, BASE + 300, "MHI1", "put") == (1, True, False)
    # MHI3 só fecha o ciclo com a vela que vem depois — comportamento esperado
    assert _simular_ciclo(sem_futuro, BASE + 300, "MHI3", "put") is None
    assert _simular_ciclo(com_futuro, BASE + 300, "MHI3", "put") == (3, True, False)


def test_sem_velas_devolve_zero():
    d = avaliar([], quadrantes=5)
    assert all(x.ciclos == 0 for x in d.values())
    assert all(x.taxa == 0.0 for x in d.values())


# ─────────────────────────────────────────────────────────────────────
#  Desempenho e significância
# ─────────────────────────────────────────────────────────────────────
def test_registrar_derrota_nao_conta_como_vitoria():
    d = Desempenho("MHI1")
    d.registrar(3, ganhou=False)
    assert d.ciclos == 1
    assert d.vitorias == 0
    assert d.derrotas == 1


def test_registrar_vitoria_por_gale():
    d = Desempenho("MHI1")
    d.registrar(0, True)
    d.registrar(2, True)
    assert (d.ciclos, d.vitorias, d.diretas, d.gale2) == (2, 2, 1, 1)


def test_empate_conta_como_ciclo_sem_perda():
    d = Desempenho("MHI1")
    d.registrar(0, True, empate=True)
    assert (d.ciclos, d.vitorias, d.empates) == (1, 1, 1)


def test_significancia_exige_amostra():
    d = Desempenho("MHI1")
    d.ciclos, d.vitorias, d.diretas = 12, 12, 12
    assert d.z > 1.96 and d.significativo

    fraca = Desempenho("MHI1")
    fraca.ciclos, fraca.vitorias, fraca.diretas = 12, 12, 7
    assert not fraca.significativo          # 7/12 está dentro do acaso
