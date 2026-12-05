"""
Simulador de mercado — emulação completa, sem credenciais.

Serve para três coisas:
  1. Provar que o robô inteiro funciona (menu, catálogo, MHI, gales, TP/SL).
  2. Permitir estudo offline, sem risco e sem conta.
  3. Testar resiliência: injeta falhas de rede de propósito e verifica se o
     motor sobrevive e continua.

O preço é um passeio aleatório determinístico (semente fixa). Isso significa
que a MHI acerta ~50% aqui — o que é honesto: a estratégia não tem vantagem
sobre ruído. O simulador não foi feito para "dar certo", foi feito para
exercitar o código.
"""

from __future__ import annotations

import math
import random
import time
from datetime import datetime, timezone


class RedeInstavel(RuntimeError):
    """Erro de rede simulado."""


class SimMarket:
    def __init__(self, payout: float = 0.87, speed: float = 20.0,
                 seed: int = 7, instavel: bool = False,
                 prob_falha: float = 0.06) -> None:
        self.payout_alvo = payout
        self.speed = speed
        self.rng = random.Random(seed)
        self.instavel = instavel
        self.prob_falha = prob_falha

        # relógio simulado alinhado ao minuto cheio
        agora = int(time.time())
        self.t0_sim = float(agora - (agora % 60))
        self.t0_real = time.time()

        # Caminho de preços indexado por MINUTO RELATIVO ao início da sessão.
        # A primeira versão usava minuto absoluto de época (~29 milhões) como
        # índice, o que alocava 29 milhões de entradas e estourava a memória.
        # Pré-geramos uma janela fixa e suficiente: -3000 .. +3000 minutos.
        self._precos: dict[int, float] = {}
        self._preco_atual = 1.0850
        self._janela = 3000
        self._gerar_janela()

        self.saldo = 1000.0
        self.saldo_inicial = self.saldo
        self.ordens: dict[str, dict] = {}
        self._seq = 0
        self.ciclos_rede = 0

    # ─────────────────────────────────────────────────────────────
    def _talvez_falhar(self, operacao: str) -> None:
        if not self.instavel:
            return
        if self.rng.random() < self.prob_falha:
            self.ciclos_rede += 1
            raise RedeInstavel(f"conexão caiu durante {operacao} (simulado)")

    # ─────────────────────────────────────────────────────────────
    def _gerar_janela(self) -> None:
        """Pré-gera o caminho de preços numa janela fixa de minutos relativos."""
        preco = 1.0850
        for m in range(-self._janela, self._janela + 1):
            preco *= math.exp(self.rng.gauss(0, 0.00007))   # ~0,7 pip/min
            self._precos[m] = preco

    def _rel(self, ts: float) -> int:
        """Converte timestamp absoluto em minuto relativo à sessão."""
        return int((float(ts) - self.t0_sim) // 60)

    def _preco(self, minuto_rel: int) -> float:
        m = max(-self._janela, min(self._janela, int(minuto_rel)))
        return self._precos[m]

    # ─────────────────────────────────────────────────────────────
    def server_time(self) -> float:
        self._talvez_falhar("leitura do relógio")
        return self.t0_sim + (time.time() - self.t0_real) * self.speed

    def minuto_simulado(self) -> int:
        return self._rel(self.server_time())

    def balance(self) -> float:
        self._talvez_falhar("leitura do saldo")
        return round(self.saldo, 2)

    def payout(self, asset: str) -> float:
        return self.payout_alvo

    # ─────────────────────────────────────────────────────────────
    def candles(self, asset: str, timeframe: int, count: int) -> list[dict]:
        self._talvez_falhar("leitura de velas")
        rel_agora = self._rel(self.server_time())
        saida = []
        for m in range(rel_agora - count, rel_agora + 1):
            o = self._preco(m)
            c = self._preco(m + 1) if m < rel_agora else o
            h = max(o, c) * (1 + abs(self.rng.gauss(0, 0.00004)))
            l = min(o, c) * (1 - abs(self.rng.gauss(0, 0.00004)))
            absoluto = int(self.t0_sim) + m * 60
            saida.append({
                "from": absoluto,
                "to": absoluto + 60,
                "open": round(o, 5),
                "close": round(c, 5),
                "max": round(h, 5),
                "min": round(l, 5),
                "volume": self.rng.randint(10, 900),
            })
        return saida

    # ─────────────────────────────────────────────────────────────
    def buy(self, stake: float, asset: str, direction: str, expiry: int = 1):
        self._talvez_falhar("envio de ordem")
        inteiro = int(round(stake))
        if inteiro < 1:
            raise ValueError(f"stake {stake:.2f} abaixo do mínimo")
        if inteiro > self.saldo:
            return False, "saldo insuficiente"

        entrada = self.server_time()
        self.saldo -= inteiro
        self._seq += 1
        oid = f"SIM{self._seq:06d}"
        self.ordens[oid] = {
            "stake": inteiro,
            "direcao": direction,
            "entrada_ts": entrada,
            "preco_entrada": self._preco(self._rel(entrada)),
            "expira_ts": entrada + expiry * 60,
        }
        return True, oid

    def result(self, order_id: str, on_tick=None) -> tuple[str, float]:
        """Aguarda a expiração em tempo simulado e resolve a ordem."""
        info = self.ordens.get(order_id)
        if not info:
            raise ValueError(f"ordem desconhecida: {order_id}")

        while self.server_time() < info["expira_ts"]:
            if on_tick is not None:
                on_tick()
            time.sleep(0.05)

        self._talvez_falhar("leitura do resultado")

        saida = self._preco(self._rel(info["expira_ts"]))
        ent = info["preco_entrada"]
        stake = info["stake"]

        if abs(saida - ent) < 1e-9:
            self.saldo += stake
            return "equal", 0.0

        ganhou = (saida > ent) if info["direcao"] == "call" else (saida < ent)
        if ganhou:
            lucro = round(stake * self.payout_alvo, 2)
            self.saldo += stake + lucro
            return "win", lucro

        return "loose", -float(stake)

    # ─────────────────────────────────────────────────────────────
    def resumo_rede(self) -> str:
        return f"{self.ciclos_rede} falhas de rede simuladas"
