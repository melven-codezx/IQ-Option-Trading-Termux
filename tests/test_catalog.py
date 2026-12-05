"""Testes do filtro de mercado — a parte que descobrimos errando ao vivo."""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.catalog import Ativo, Catalog  # noqa: E402

AGORA = 1796462400
ABERTO = [(AGORA - 3600, AGORA + 3600)]
FECHADO = [(AGORA + 7200, AGORA + 10800)]


def ativo(nome="EURUSD-OTC", janelas=None, habilitado=True, suspenso=False, payout=0.87):
    return Ativo(
        nome=nome, payout=payout, tipo="turbo", ativo_id=1,
        eh_real=nome.endswith("-op"),
        janelas=ABERTO if janelas is None else janelas,
        habilitado=habilitado, suspenso=suspenso,
    )


# ─────────────────────────────────────────────────────────────────────
#  Schedule
# ─────────────────────────────────────────────────────────────────────
def test_aberto_em_dentro_da_janela():
    assert ativo().aberto_em(AGORA) is True


def test_fechado_fora_da_janela():
    assert ativo(janelas=FECHADO).aberto_em(AGORA) is False


def test_sem_janelas_esta_fechado():
    assert ativo(janelas=[]).aberto_em(AGORA) is False


def test_limites_da_janela_contam_como_aberto():
    a = ativo(janelas=[(AGORA, AGORA + 60)])
    assert a.aberto_em(AGORA) is True
    assert a.aberto_em(AGORA + 60) is True
    assert a.aberto_em(AGORA + 61) is False


# ─────────────────────────────────────────────────────────────────────
#  Operabilidade — as três condições juntas
# ─────────────────────────────────────────────────────────────────────
def test_operavel_quando_aberto_habilitado_e_nao_suspenso():
    assert ativo().operavel_em(AGORA) is True


def test_suspenso_nao_e_operavel_mesmo_aberto():
    """O caso ONYXCOINUSD-OTC: schedule aberto, velas respondem, ordem recusada."""
    a = ativo(suspenso=True)
    assert a.aberto_em(AGORA) is True, "o schedule dizia aberto"
    assert a.operavel_em(AGORA) is False, "mas não dava para operar"


def test_desabilitado_nao_e_operavel():
    assert ativo(habilitado=False).operavel_em(AGORA) is False


# ─────────────────────────────────────────────────────────────────────
#  Catálogo
# ─────────────────────────────────────────────────────────────────────
def test_abertos_agora_filtra_suspensos_e_fechados():
    cat = Catalog()
    cat.ativos = [
        ativo("A-OTC"),
        ativo("B-OTC", suspenso=True),
        ativo("C-OTC", habilitado=False),
        ativo("D-OTC", janelas=FECHADO),
    ]
    abertos = cat.abertos_agora(AGORA)
    assert [a.nome for a in abertos] == ["A-OTC"]


def test_top_respeita_ordem_do_catalogo():
    cat = Catalog()
    cat.ativos = [ativo(f"X{i}-OTC", payout=0.9 - i * 0.01) for i in range(5)]
    top = cat.top(3)
    assert [a.nome for a in top] == ["X0-OTC", "X1-OTC", "X2-OTC"]
