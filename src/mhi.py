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
  GALES — 3 fixos (decidido pelo operador)
═══════════════════════════════════════════════════════════════════════

  A documentação da comunidade fala em "até 2 martingales". O operador
  determinou 3 gales obrigatórios em todas as variantes. Consequência
  na MHI 3: o 3º gale cai na vela 6, que já é a 1ª vela do quadrante
  seguinte. Decisão registrada: o ciclo ATRAVESSA o quadrante e mantém
  a direção original. A análise do quadrante seguinte, porém, já foi
  feita — o ciclo que atravessa não é reavaliado.

  Direção dos gales: sempre a mesma da entrada. Gale é recuperação,
  não nova leitura de mercado.
"""

from __future__ import annotations

from dataclasses import dataclass

QUADRANTE = 5
ANALISE = 3
GALES_FIXO = 3          # obrigatório em todas as variantes (decisão do operador)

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
def stake_do_gale(base: float, indice_gale: int, payout: float) -> float:
    """Stake do n-ésimo gale, para recuperar o perdido e lucrar `base`.

        stake = (perdido acumulado + base) / payout

    Com base=1,00 e payout=87%:  gale0=1,00 · gale1=2,30 · gale2=4,94 · gale3=10,62
    O crescimento é ~2,3x por passo — é o que a matemática exige, e é por isso
    que uma escada de 3 gales consome 18,9x a aposta inicial.
    """
    p = max(payout, 0.01)
    perdido = 0.0
    stake = base
    for _ in range(indice_gale):
        perdido += stake
        stake = (base + perdido) / p
    return round(stake + 0.005, 2)


def stake_inteiro(base: float, indice_gale: int, payout: float) -> int:
    """Stake realmente enviado à corretora: inteiro, e nunca abaixo do previsto.

    A IQ Option recusa frações. Arredondar para o inteiro mais próximo é o que
    menos capital compromete, mas um arredondamento para baixo poderia fazer o
    gale não cobrir a perda. A guarda final garante que qualquer gale vencedor
    devolva pelo menos o que já foi perdido no ciclo.

        base 1,00 @ 87%:  1 · 2 · 5 · 11
    """
    alvo = stake_do_gale(base, indice_gale, payout)
    n = max(1, int(round(alvo)))

    perdido = 0.0
    for g in range(indice_gale):
        perdido += stake_inteiro(base, g, payout)
    while n * payout <= perdido:
        n += 1
    return n


def exposicao_da_escada(base: float, gales: int, payout: float) -> float:
    """Soma de todas as entradas de um ciclo completo (pior caso).

    Usa os stakes inteiros de verdade, não os valores teóricos: é o número
    que sai do saldo se a escada inteira perder.
    """
    total = 0.0
    for g in range(gales + 1):
        total += stake_inteiro(base, g, payout)
    return round(total, 2)
