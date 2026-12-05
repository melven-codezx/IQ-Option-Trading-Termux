"""
Motor de metas e limites: TP (meta de lucro), SL (meta de perda) e gales.

Regras que o usuário configura antes de começar. O motor decide, a cada
operação, se continua, se para no lucro, se para na perda ou se está proibido.

Nota honesta sobre o TP/SL assimétrico: parar no lucro e só parar na perda
mais adiante NÃO melhora o resultado esperado — ele trunca os bons dias e
deixa os ruins correrem. O motor implementa o que foi pedido, e a tela de
configuração mostra isso.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class StopReason(str, Enum):
    CONTINUA = "continua"
    META_LUCRO = "meta_de_lucro_atingida"
    META_PERDA = "meta_de_perda_atingida"
    SEM_SALDO = "saldo_insuficiente"
    LIMITE_CICLOS = "limite_de_ciclos"


@dataclass
class Params:
    tp: float = 0.0            # meta de lucro em moeda
    sl: float = 0.0            # meta de perda em moeda
    stake: float = 1.0         # aposta inicial
    max_ciclos: int = 0        # 0 = sem limite

    # gales não é configurável: a estratégia usa GALES_FIXO (3) em mhi.py.


@dataclass
class Estado:
    inicio: float = 0.0
    saldo: float = 0.0
    pnl: float = 0.0
    ciclos: int = 0
    vitorias: int = 0
    derrotas: int = 0
    gales_usados: int = 0
    ciclos_perdidos: int = 0
    pico: float = 0.0
    vale: float = 0.0
    historico: list[dict] = field(default_factory=list)

    @property
    def drawdown(self) -> float:
        if self.pico <= 0:
            return 0.0
        return (self.pico - self.saldo) / self.pico


class RiskEngine:
    def __init__(self, params: Params, saldo_inicial: float) -> None:
        self.p = params
        self.e = Estado(inicio=saldo_inicial, saldo=saldo_inicial, pico=saldo_inicial)

    # ─────────────────────────────────────────────────────────────
    def pode_operar(self) -> tuple[StopReason, float]:
        """Devolve (motivo, stake_inicial). Se motivo != CONTINUA, stake é 0."""
        e, p = self.e, self.p

        if p.tp > 0 and e.pnl >= p.tp:
            return StopReason.META_LUCRO, 0.0
        if p.sl > 0 and e.pnl <= -p.sl:
            return StopReason.META_PERDA, 0.0
        if p.max_ciclos > 0 and e.ciclos >= p.max_ciclos:
            return StopReason.LIMITE_CICLOS, 0.0
        if e.saldo < p.stake:
            return StopReason.SEM_SALDO, 0.0
        return StopReason.CONTINUA, p.stake

    def registrar_ciclo(self, resultados: list[tuple[float, float]], lucro_ciclo: float) -> None:
        """resultados: lista de (stake, pl) das operações do ciclo."""
        e = self.e
        e.ciclos += 1
        e.pnl += lucro_ciclo
        e.saldo += lucro_ciclo
        e.pico = max(e.pico, e.saldo)

        venceu = lucro_ciclo > 0
        if venceu:
            e.vitorias += 1
        else:
            e.derrotas += 1
            e.ciclos_perdidos += 1
        e.gales_usados += max(0, len(resultados) - 1)

        e.historico.append({
            "ciclo": e.ciclos,
            "entradas": len(resultados),
            "lucro": round(lucro_ciclo, 2),
            "saldo": round(e.saldo, 2),
            "venceu": venceu,
        })

    # ─────────────────────────────────────────────────────────────
    @property
    def taxa_ciclos(self) -> float:
        total = self.e.vitorias + self.e.derrotas
        return self.e.vitorias / total if total else 0.0

    def resumo(self) -> dict:
        e = self.e
        return {
            "saldo_inicial": round(e.inicio, 2),
            "saldo_final": round(e.saldo, 2),
            "pnl": round(e.pnl, 2),
            "pnl_pct": round(e.pnl / e.inicio * 100, 2) if e.inicio else 0.0,
            "ciclos": e.ciclos,
            "vitorias": e.vitorias,
            "derrotas": e.derrotas,
            "taxa_ciclos": round(self.taxa_ciclos * 100, 2),
            "gales_usados": e.gales_usados,
            "drawdown_max": round(e.drawdown * 100, 2),
        }
