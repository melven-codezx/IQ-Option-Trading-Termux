"""
Estratégia MHI — implementação conforme a definição documentada da comunidade.

═══════════════════════════════════════════════════════════════════════
  ANÁLISE (igual nas três variantes)
═══════════════════════════════════════════════════════════════════════

  O gráfico M1 é dividido em QUADRANTES de 5 velas, alinhados à hora:

      :00 :01 :02 :03 :04  |  :05 :06 :07 :08 :09  |  :10 ...
      └──── quadrante ────┘  └──── quadrante ────┘

  1. Olha as 3 ÚLTIMAS velas do quadrante ANTERIOR  (posições 3, 4 e 5).
  2. Conta verdes (close > open) e vermelhas (close < open).
  3. A cor em MINORIA define a direção da aposta.
  4. Doji ou empate (3v x 0r não é empate; 2x1 não é empate) invalida:
     - doji em qualquer das 3 velas  → não opera
     - empate de contagem           → não opera (só ocorre com nº par de velas)

═══════════════════════════════════════════════════════════════════════
  ENTRADA — é AQUI que MHI 1, 2 e 3 se diferenciam
═══════════════════════════════════════════════════════════════════════

  A direção é sempre a mesma (minoria do quadrante anterior).
  O que muda é em QUAL vela do quadrante ATUAL se entra:

      MHI 1  →  entrada na 1ª vela do quadrante atual
      MHI 2  →  entrada na 2ª vela do quadrante atual
      MHI 3  →  entrada na 3ª vela do quadrante atual

  E os gales seguem nas velas imediatamente seguintes, na MESMA direção:

      MHI 1:  entrada v1 · gale1 v2 · gale2 v3 · gale3 v4
      MHI 2:  entrada v2 · gale1 v3 · gale2 v4 · gale3 v5
      MHI 3:  entrada v3 · gale1 v4 · gale2 v5 · gale3 v6*

      *v6 já é a 1ª vela do quadrante seguinte — ver observação abaixo.

  Fonte: material de catalogação "MHI 1, 2 e 3", catalogadores da comunidade
  e o script Catalogador Binarias Padron MHI (TradingView).

═══════════════════════════════════════════════════════════════════════
  GALES — 2 fixos, multiplicador 2,2
═══════════════════════════════════════════════════════════════════════

  Dois gales em todas as variantes. Cada gale vale 2,2× o anterior:

      base 1,00  →  gale 1 = 2,20  →  gale 2 = 4,84
      enviado    →  1 · 3 · 5   (a corretora só aceita inteiro)

  O arredondamento é SEMPRE PARA CIMA: arredondar 2,20 para 2 seria
  justamente a multiplicação por 2 que foi descartada, e deixaria o
  gale menor do que a regra manda.

  Com 2 gales o ciclo inteiro cabe dentro do quadrante, em todas as
  variantes — inclusive a MHI 3, que antes precisava de uma 4ª entrada
  já no quadrante seguinte. isso deixou de acontecer:

      MHI 1:  entrada v1 · gale1 v2 · gale2 v3
      MHI 2:  entrada v2 · gale1 v3 · gale2 v4
      MHI 3:  entrada v3 · gale1 v4 · gale2 v5

  Direção dos gales: sempre a mesma da entrada. Gale é recuperação,
  não nova leitura de mercado.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

QUADRANTE = 5
ANALISE = 3
GALES_FIXO = 2          # fixo em todas as variantes (decisão do operador)

# Cada gale é o anterior multiplicado por 2,2 — e não por 2.
# Com base 1,00 a escada teórica é 1 · 2,20 · 4,84.
MULTIPLICADOR_GALE = 2.2

# variante -> índice (0-based) da vela de entrada dentro do quadrante atual
ENTRADA_POR_VARIANTE = {"MHI1": 0, "MHI2": 1, "MHI3": 2}


@dataclass
class Sinal:
    direcao: str        # "call" | "put"
    verdes: int
    vermelhas: int
    variante: str
    vela_entrada: int   # 0-based dentro do quadrante atual

    @property
    def rotulo(self) -> str:
        seta = "CALL ▲" if self.direcao == "call" else "PUT ▼"
        return f"{seta}  {self.variante}"

    @property
    def motivo(self) -> str:
        return (f"minoria {'VERDE' if self.direcao == 'call' else 'VERMELHA'} "
                f"({self.verdes}v x {self.vermelhas}r) · entrada na vela "
                f"{self.vela_entrada + 1}")


# ─────────────────────────────────────────────────────────────────────
def cor(candle: dict) -> int:
    """1 = verde, 0 = vermelha, -1 = doji."""
    o = float(candle["open"])
    c = float(candle["close"])
    if c > o:
        return 1
    if c < o:
        return 0
    return -1


def posicao_no_quadrante(ts) -> int:
    """Posição (0..4) da vela dentro do quadrante de 5, alinhado à hora."""
    return (int(ts) % 3600) // 60 % QUADRANTE


def inicio_do_quadrante(ts) -> int:
    """Timestamp do início do quadrante que contém `ts`."""
    seg = int(ts) - (int(ts) % 60)
    return seg - posicao_no_quadrante(seg) * 60


def variante_valida(v: str) -> bool:
    return (v or "").upper() in ENTRADA_POR_VARIANTE


def gales_da_variante(v: str) -> int:
    """Gales por ciclo. Fixo em 3 para todas as variantes."""
    if not variante_valida(v):
        raise ValueError(f"variante inválida: {v}")
    return GALES_FIXO


def entrada_da_variante(v: str) -> int:
    """Índice (0-based) da vela de entrada dentro do quadrante atual."""
    return ENTRADA_POR_VARIANTE[(v or "").upper()]


def velas_do_ciclo(v: str) -> int:
    """Quantas velas o ciclo inteiro ocupa, da entrada até o último gale.

        MHI1 → 4 velas (v1..v4)
        MHI2 → 4 velas (v2..v5)
        MHI3 → 4 velas (v3..v6) — a 4ª já pertence ao quadrante seguinte
    """
    return GALES_FIXO + 1


def vela_do_gale(variante: str, indice_gale: int) -> int:
    """Número da vela (1-based, contada dentro do ciclo) usada pelo n-ésimo gale."""
    return entrada_da_variante(variante) + indice_gale + 1


# ─────────────────────────────────────────────────────────────────────
def analisar(velas_anteriores: list[dict], variante: str = "MHI2") -> Sinal | None:
    """Analisa as 3 últimas velas do quadrante ANTERIOR.

    `velas_anteriores` deve conter as velas já fechadas do quadrante anterior,
    em ordem cronológica (mínimo 3).
    """
    v = (variante or "").upper()
    if v not in ENTRADA_POR_VARIANTE:
        raise ValueError(f"variante inválida: {variante}")
    if len(velas_anteriores) < ANALISE:
        return None

    janela = velas_anteriores[-ANALISE:]
    cores = [cor(c) for c in janela]

    if any(c < 0 for c in cores):
        return None          # doji invalida a análise

    verdes = sum(1 for c in cores if c == 1)
    vermelhas = sum(1 for c in cores if c == 0)

    if verdes == vermelhas:
        return None          # sem minoria definida

    direcao = "call" if verdes < vermelhas else "put"
    return Sinal(direcao, verdes, vermelhas, v, ENTRADA_POR_VARIANTE[v])


# ─────────────────────────────────────────────────────────────────────
def stake_do_gale(base: float, indice_gale: int) -> float:
    """Stake teórico do n-ésimo gale: 2,2× o anterior.

        stake = base × 2,2^n

    Com base 1,00:  gale0 = 1,00 · gale1 = 2,20 · gale2 = 4,84
    """
    return round(base * (MULTIPLICADOR_GALE ** indice_gale), 2)


def stake_inteiro(base: float, indice_gale: int) -> int:
    """Stake realmente enviado à corretora: inteiro e arredondado PARA CIMA.

    A IQ Option recusa frações. Arredondar 2,20 para 2 desfaria a regra dos
    2,2×, então o arredondamento é sempre para cima.

        base 1,00:  1 · 3 · 5
        base 2,00:  2 · 5 · 10
    """
    alvo = base * (MULTIPLICADOR_GALE ** indice_gale)
    return max(1, int(math.ceil(alvo - 1e-9)))


def exposicao_da_escada(base: float, gales: int) -> float:
    """Soma de todas as entradas de um ciclo completo (pior caso).

    Usa os stakes inteiros de verdade, não os valores teóricos: é o número
    que sai do saldo se a escada inteira perder.
    """
    return float(sum(stake_inteiro(base, g) for g in range(gales + 1)))


def margem_minima(base: float, gales: int, payout: float) -> float:
    """Pior resultado de um ciclo que NÃO perdeu tudo.

    Para cada gale, calcula o lucro caso ele vença (stake × payout menos o que
    já foi perdido) e devolve o menor. Se der negativo, a escada não fecha no
    payout atual: um gale vencedor ainda deixaria o ciclo no vermelho.
    """
    pior = None
    perdido = 0.0
    for g in range(gales + 1):
        stake = stake_inteiro(base, g)
        margem = stake * payout - perdido
        pior = margem if pior is None else min(pior, margem)
        perdido += stake
    return round(pior if pior is not None else 0.0, 2)
