"""
Catalogação — descobre qual variante MHI está funcionando em cada par.

"Cataloguear" é o termo da comunidade: em vez de escolher o par pelo payout,
você pega o histórico recente de velas, roda o padrão sobre ele e conta quantos
ciclos deram certo. O par que serve é o que tem o padrão com maior
assertividade no momento — o payout é só o segundo critério.

O que este módulo faz
─────────────────────
Para cada quadrante do histórico:

  1. pega as 3 últimas velas do quadrante ANTERIOR;
  2. aplica a regra MHI (minoria define a direção, doji invalida);
  3. para cada variante (MHI1, MHI2, MHI3), simula o ciclo inteiro —
     entrada na vela da variante e, se perder, os 2 gales nas velas
     seguintes, sempre na mesma direção;
  4. anota se o ciclo venceu de primeira, no gale 1, 2, 3, ou se perdeu.

O resultado é a taxa de ciclos vencedores de cada variante naquele par.
Simulação é feita apenas sobre velas JÁ FECHADAS, então não há vazamento de
futuro: cada decisão só usa informação que existia no instante da entrada.

Limite honesto: isto é backtest. Uma taxa alta em 12 quadrantes descreve o que
aconteceu na última hora e não obriga o mercado a repetir.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from src.mhi import ANALISE, ENTRADA_POR_VARIANTE, GALES_FIXO, QUADRANTE, cor

# quantos quadrantes avaliar por padrão (12 × 5 velas = 1 hora de M1)
JANELA_PADRAO = 12

QUADRANTE_SEG = QUADRANTE * 60          # 300 s
_JANELA_M1 = 60


@dataclass
class Desempenho:
    """Resultado de uma variante num par, na janela avaliada."""

    variante: str
    ciclos: int = 0
    vitorias: int = 0
    diretas: int = 0        # venceu na própria entrada
    gale1: int = 0
    gale2: int = 0
    gale3: int = 0
    empates: int = 0        # stake devolvido — não é vitória nem derrota

    @property
    def derrotas(self) -> int:
        return self.ciclos - self.vitorias

    @property
    def taxa(self) -> float:
        """Fração de ciclos que não perderam dinheiro."""
        return self.vitorias / self.ciclos if self.ciclos else 0.0

    @property
    def taxa_direta(self) -> float:
        """Fração de ciclos vencidos já na entrada, sem gale.

        É a única métrica que ainda tem espaço para variar: com 2 gales o
        teto satura em ~88% e quase todo par parece bom.
        """
        return self.diretas / self.ciclos if self.ciclos else 0.0

    @property
    def pct(self) -> str:
        return f"{self.taxa * 100:.0f}%" if self.ciclos else "—"

    @property
    def pct_direto(self) -> str:
        return f"{self.taxa_direta * 100:.0f}%" if self.ciclos else "—"

    @property
    def z(self) -> float:
        """Desvios-padrão acima do cara-ou-coroa (50%) nas vitórias diretas."""
        if self.ciclos < 2:
            return 0.0
        erro = math.sqrt(0.25 / self.ciclos)
        return (self.taxa_direta - 0.5) / erro

    @property
    def significativo(self) -> bool:
        """A taxa direta está acima do acaso com 95% de confiança?"""
        return self.z >= 1.96

    def registrar(self, gale: int, ganhou: bool, empate: bool = False) -> None:
        """Anota o desfecho de um ciclo simulado."""
        self.ciclos += 1
        if not ganhou:
            return                      # derrota: só conta o ciclo, não a vitória
        self.vitorias += 1
        if empate:
            self.empates += 1           # devolveu o stake: não houve perda
            return
        if gale == 0:
            self.diretas += 1
        elif gale == 1:
            self.gale1 += 1
        elif gale == 2:
            self.gale2 += 1
        else:
            self.gale3 += 1


@dataclass
class Catalogacao:
    """Todos os desempenhos de um par."""

    ativo: str
    payout: float
    quadrantes: int
    desempenhos: dict[str, Desempenho] = field(default_factory=dict)

    @property
    def melhor(self) -> Desempenho | None:
        """Variante com maior taxa; empate desempata pela que vence mais direto."""
        if not self.desempenhos:
            return None
        return max(
            self.desempenhos.values(),
            key=lambda d: (round(d.taxa, 4), d.diretas, -len(d.variante)),
        )

    @property
    def variante(self) -> str:
        m = self.melhor
        return m.variante if m else "MHI1"

    @property
    def confiavel(self) -> bool:
        """Amostra mínima para a taxa significar alguma coisa."""
        m = self.melhor
        return bool(m and m.ciclos >= max(4, self.quadrantes // 2))

    @property
    def significativa(self) -> bool:
        """O melhor MHI bate o acaso, ou a amostra não permite afirmar nada?

        Medido em mercado aleatório: numa janela de 12 quadrantes, a sorte
        sozinha já produz ~97% dos ciclos vencedores e ~58% de vitórias
        diretas na melhor das três variantes. Por isso o ciclo vencedor não
        serve para ranquear pares — só a taxa direta tem folga para variar.
        """
        m = self.melhor
        return bool(m and m.significativo)


# ─────────────────────────────────────────────────────────────────────
#  Simulação
# ─────────────────────────────────────────────────────────────────────
def _indexar(velas: list[dict]) -> dict[tuple[int, int], dict]:
    """Mapa (início do quadrante, posição 0..4) → vela."""
    mapa: dict[tuple[int, int], dict] = {}
    for v in velas or []:
        try:
            f = int(v["from"])
        except (KeyError, TypeError, ValueError):
            continue
        inicio = f - (f % QUADRANTE_SEG)
        pos = (f - inicio) // _JANELA_M1
        if 0 <= pos < QUADRANTE:
            mapa[(inicio, pos)] = v
    return mapa


def _direcao_do_quadrante(mapa: dict, inicio: int) -> str | None:
    """Minoria das 3 últimas velas do quadrante indicado. None se inválido."""
    ultimas = [mapa.get((inicio, pos)) for pos in range(QUADRANTE - ANALISE, QUADRANTE)]
    if any(c is None for c in ultimas):
        return None

    cores = [cor(c) for c in ultimas]
    if any(c < 0 for c in cores):        # doji invalida
        return None

    verdes = sum(1 for c in cores if c == 1)
    vermelhas = len(cores) - verdes
    if verdes == vermelhas:
        return None
    return "call" if verdes < vermelhas else "put"


def _simular_ciclo(mapa: dict, inicio: int, variante: str, direcao: str):
    """Roda um ciclo inteiro.

    Devolve (gale, ganhou, empate) ou None se faltar vela no histórico — nesse
    caso o quadrante não pode ser avaliado e é descartado.
    """
    entrada = ENTRADA_POR_VARIANTE[variante]

    for gale in range(GALES_FIXO + 1):
        deslocamento = entrada + gale                     # vela dentro do ciclo
        quadrante = inicio + (deslocamento // QUADRANTE) * QUADRANTE_SEG
        pos = deslocamento % QUADRANTE

        vela = mapa.get((quadrante, pos))
        if vela is None:
            return None                                   # histórico insuficiente

        c = cor(vela)
        if c < 0:
            return gale, True, True                       # doji: stake devolvido
        ganhou = (c == 1) if direcao == "call" else (c == 0)
        if ganhou:
            return gale, True, False

    return GALES_FIXO, False, False                       # perdeu até o último gale


def avaliar(velas: list[dict], quadrantes: int = JANELA_PADRAO) -> dict[str, Desempenho]:
    """Avalia as três variantes sobre as velas fornecidas (todas fechadas)."""
    mapa = _indexar(velas)
    if not mapa:
        return {v: Desempenho(v) for v in ENTRADA_POR_VARIANTE}

    desempenhos = {v: Desempenho(v) for v in ENTRADA_POR_VARIANTE}

    inicios = sorted({q for q, _ in mapa})
    # precisamos de um quadrante ANTERIOR completo para a análise
    completos = [q for q in inicios
                 if all((q, p) in mapa for p in range(QUADRANTE))]
    if len(completos) < 2:
        return desempenhos

    # avalia os últimos N quadrantes que têm análise válida
    avaliados = 0
    for i in range(len(completos) - 1, 0, -1):
        if avaliados >= quadrantes:
            break
        atual, anterior = completos[i], completos[i - 1]
        if atual - anterior != QUADRANTE_SEG:
            continue                                     # buraco no histórico

        direcao = _direcao_do_quadrante(mapa, anterior)
        if direcao is None:
            continue                                     # doji ou empate: não cataloga

        algum = False
        for variante in ENTRADA_POR_VARIANTE:
            r = _simular_ciclo(mapa, atual, variante, direcao)
            if r is None:
                continue
            gale, ganhou, empate = r
            desempenhos[variante].registrar(gale, ganhou, empate)
            algum = True
        if algum:
            avaliados += 1

    return desempenhos


def catalogar(broker, ativo: str, payout: float,
              quadrantes: int = JANELA_PADRAO) -> Catalogacao:
    """Baixa o histórico do par e devolve a catalogação das três variantes."""
    # 5 velas por quadrante, +3 de folga: um para a análise (quadrante
    # anterior) e dois para garantir quadrantes completos nas bordas.
    necessario = QUADRANTE * (quadrantes + 3) + 10
    velas = broker.candles(ativo, _JANELA_M1, necessario)

    fechadas = _apenas_fechadas(velas, broker.server_time(), _JANELA_M1)
    return Catalogacao(
        ativo=ativo,
        payout=payout,
        quadrantes=quadrantes,
        desempenhos=avaliar(fechadas, quadrantes),
    )


def _apenas_fechadas(velas: list[dict], agora: float, intervalo: int) -> list[dict]:
    saida = []
    for v in velas or []:
        try:
            f = float(v["from"])
            t = float(v["to"]) if v.get("to") else f + intervalo
        except (KeyError, TypeError, ValueError):
            continue
        if t <= agora:
            saida.append(v)
    return saida


# ─────────────────────────────────────────────────────────────────────
def catalogar_varios(broker, pares, quadrantes: int = JANELA_PADRAO,
                     ao_progredir=None) -> list[Catalogacao]:
    """Catalogação de vários pares, tolerante a falha individual."""
    saida: list[Catalogacao] = []
    for i, ativo in enumerate(pares, 1):
        if ao_progredir is not None:
            ao_progredir(i, len(pares), ativo.nome)
        try:
            cat = catalogar(broker, ativo.nome, ativo.payout, quadrantes)
        except Exception:
            continue
        if cat.melhor and cat.melhor.ciclos:
            saida.append(cat)
    return saida
