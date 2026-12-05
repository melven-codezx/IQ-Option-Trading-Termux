"""
Motor de operação autônoma — estratégia MHI.

Fala com qualquer "mercado" que implemente a interface Market. O mesmo motor
roda contra a IQ Option (conta demo ou real) e contra o simulador offline.

Ciclo de operação
─────────────────
    1. O relógio usado é o do SERVIDOR da corretora, nunca o do aparelho.
    2. A cada quadrante de 5 velas M1, a análise lê as 3 últimas velas do
       quadrante anterior e define a direção pela cor em minoria.
    3. A entrada acontece na vela da variante:
           MHI1 → 1ª vela · MHI2 → 2ª vela · MHI3 → 3ª vela
    4. Se perder, os gales seguem nas velas imediatamente seguintes, na
       mesma direção. São 3 gales fixos.
    5. Na MHI3 o 3º gale cai na vela 6, já no quadrante seguinte — o ciclo
       atravessa a fronteira e mantém a direção. Isso é intencional.

Resiliência
───────────
    Todo o corpo do laço está protegido. Queda de rede em qualquer ponto
    (relógio, velas, ordem, resultado) não derruba o robô: ele registra,
    espera com backoff e retoma. Após 10 falhas consecutivas encerra por
    segurança, para não operar às cegas.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol

from src import ui
from src.mhi import (
    GALES_FIXO,
    analisar,
    entrada_da_variante,
    inicio_do_quadrante,
    posicao_no_quadrante,
    stake_inteiro,
)
from src.risk import RiskEngine, StopReason

# segundos após a abertura da vela em que ainda aceitamos entrar.
# entrar atrasado muda o instante de expiração e suja a estatística.
TOLERANCIA_ABERTURA = 3.0

MAX_FALHAS_SEGUIDAS = 10


class Market(Protocol):
    def server_time(self) -> float: ...
    def candles(self, asset: str, timeframe: int, count: int) -> list[dict]: ...
    def buy(self, stake: float, asset: str, direction: str, expiry: int): ...
    def result(self, order_id, on_tick=None) -> tuple[str, float]: ...
    def payout(self, asset: str) -> float: ...
    def balance(self) -> float: ...


@dataclass
class Config:
    asset: str
    payout: float
    variant: str = "MHI1"
    stake: float = 1.0
    timeframe: int = 60
    expiry_min: int = 1
    poll: float = 0.35


class Engine:
    def __init__(self, market: Market, risk: RiskEngine, cfg: Config, log) -> None:
        self.m = market
        self.risk = risk
        self.cfg = cfg
        self.log = log
        self._quadrante_tratado: int | None = None
        self._offset = 0.0          # servidor − local, atualizado a cada laço
        self._ultimo_desenho = 0.0

    # ─────────────────────────────────────────────────────────────
    #  Relógio
    # ─────────────────────────────────────────────────────────────
    def _sincronizar(self) -> float:
        """Lê o relógio do servidor e guarda o desvio. Devolve o instante atual."""
        agora = self.m.server_time()
        self._offset = agora - time.time()
        return agora

    def _relogio(self) -> float:
        """Hora estimada do servidor, sem tocar na rede.

        Usada para animar o relógio e para decidir a abertura da vela entre
        duas sincronizações. Evita dezenas de chamadas por minuto.
        """
        return time.time() + self._offset

    # ─────────────────────────────────────────────────────────────
    #  Cabeçalho e linha de status
    # ─────────────────────────────────────────────────────────────
    def status_line(self, clock: str, extra: str = "") -> str:
        e = self.risk.e
        cor = ui.OLIVE if e.pnl >= 0 else ui.RUST
        sinal = "+" if e.pnl >= 0 else ""
        partes = [
            ui.c(clock, ui.COPPER),
            ui.c(f"saldo {e.saldo:,.2f}", ui.CREAM),
            ui.c(f"PnL {sinal}{e.pnl:,.2f}", cor),
            ui.c(f"ciclos {e.ciclos}", ui.SAND),
            ui.c(f"W{e.vitorias}/L{e.derrotas}", ui.SMOKE),
        ]
        if extra:
            partes.append(ui.c(extra, ui.GOLD))
        return "  " + ui.c("│", ui.SMOKE) + "".join(f" {p} " for p in partes)

    def _mostrar_relogio(self, agora: float | None = None) -> None:
        """Relógio da corretora, redesenhado no lugar (uma linha só).

        Limitado a ~5 quadros por segundo: redesenhar a cada tick de 0,05 s
        só consome CPU do celular sem o olho perceber diferença.
        """
        instante = time.time()
        if instante - self._ultimo_desenho < 0.2 and agora is None:
            return
        self._ultimo_desenho = instante

        if agora is None:
            agora = self._relogio()
        dt = datetime.fromtimestamp(agora, tz=timezone.utc)
        alvo = self._proximo_instante_de_entrada(agora)
        faltam = max(0, int(round(alvo - agora)))
        vela = posicao_no_quadrante(agora) + 1
        ui.status(self.status_line(
            dt.strftime("%H:%M:%S"),
            f"vela {vela}/5 · entrada em {faltam:>3d}s",
        ))

    def _proximo_instante_de_entrada(self, agora: float) -> float:
        alvo = inicio_do_quadrante(agora) + entrada_da_variante(self.cfg.variant) * 60
        if alvo <= agora:
            alvo += 300
        return alvo

    # ─────────────────────────────────────────────────────────────
    #  Laço principal
    # ─────────────────────────────────────────────────────────────
    def run(self) -> dict:
        cfg = self.cfg
        ui.section("operação autônoma")
        ui.kv("ativo", f"{cfg.asset}  ·  payout {cfg.payout * 100:.1f}%")
        ui.kv("estratégia", f"{cfg.variant}  ·  entrada na vela {entrada_da_variante(cfg.variant) + 1}"
                            " do quadrante · minoria")
        ui.kv("stake base", f"{cfg.stake:.2f}")
        ui.kv("gales", f"{GALES_FIXO}  (fixo)")
        ui.kv("meta lucro / perda",
              f"{self.risk.p.tp:.2f} / {self.risk.p.sl:.2f}"
              if self.risk.p.tp or self.risk.p.sl else "sem meta")
        ui.blank()
        ui.info("pressione Ctrl+C para encerrar a qualquer momento")
        ui.blank()

        falhas_seguidas = 0

        while True:
            motivo, _ = self.risk.pode_operar()
            if motivo is not StopReason.CONTINUA:
                self._mostrar_parada(motivo)
                break

            # Todo o corpo do laço é protegido: uma queda de rede em qualquer
            # ponto (relógio, velas, ordem, resultado) não derruba o robô.
            try:
                agora = self._sincronizar()
                # uma leitura bem-sucedida zera o contador: "falhas seguidas"
                # significa tentativas seguidas, não ciclos seguidos.
                falhas_seguidas = 0
                self._mostrar_relogio(agora)

                if not self._janela_de_entrada(agora):
                    time.sleep(cfg.poll)
                    continue

                chave = inicio_do_quadrante(agora)
                if self._quadrante_tratado == chave:
                    time.sleep(cfg.poll)
                    continue
                self._quadrante_tratado = chave

                self._executar_ciclo(agora)

            except KeyboardInterrupt:
                raise
            except Exception as exc:
                from src.broker import AtivoSuspenso
                if isinstance(exc, AtivoSuspenso):
                    ui.newline_status()
                    ui.blank()
                    ui.error("a corretora suspendeu o ativo no meio da sessão")
                    ui.info(f"{self.cfg.asset} não aceita mais ordens neste momento.")
                    ui.info("encerrando para não insistir num par bloqueado — escolha outro.")
                    self.log.error("ativo suspenso: %s", exc)
                    break
                falhas_seguidas += 1
                self.log.warning("falha #%d no ciclo: %s", falhas_seguidas, exc)
                espera = min(2.0 * (1.6 ** min(falhas_seguidas, 6)), 30.0)
                ui.newline_status()
                ui.warn(f"conexão instável ({str(exc)[:60]}) · retomando em {espera:.0f}s")
                time.sleep(espera)

                if falhas_seguidas >= MAX_FALHAS_SEGUIDAS:
                    ui.error(f"{MAX_FALHAS_SEGUIDAS} falhas consecutivas — encerrando por segurança")
                    self.log.error("encerrado após %d falhas seguidas", falhas_seguidas)
                    break

        return self.risk.resumo()

    # ─────────────────────────────────────────────────────────────
    #  Janela de entrada
    # ─────────────────────────────────────────────────────────────
    def _janela_de_entrada(self, agora: float) -> bool:
        """Estamos na vela certa E no começo dela?"""
        if posicao_no_quadrante(agora) != entrada_da_variante(self.cfg.variant):
            return False
        return (agora % 60) < TOLERANCIA_ABERTURA

    # ─────────────────────────────────────────────────────────────
    #  Ciclo
    # ─────────────────────────────────────────────────────────────
    def _executar_ciclo(self, agora: float) -> None:
        try:
            velas = self.m.candles(self.cfg.asset, self.cfg.timeframe, 30)
        except Exception as exc:
            self.log.warning("falha ao ler velas: %s", exc)
            raise

        fechadas = self._apenas_fechadas(velas, agora, self.cfg.timeframe)
        anteriores = self._ultimas_do_quadrante_anterior(fechadas, agora)
        sinal = analisar(anteriores, self.cfg.variant)

        if sinal is None:
            motivo = "doji" if not anteriores or len(anteriores) < 3 else "doji ou empate"
            ui.newline_status()
            ui.info(f"sem sinal ({motivo}) — quadrante {datetime.fromtimestamp(agora, tz=timezone.utc):%H:%M} ignorado")
            self.log.info("sem sinal no quadrante %d", inicio_do_quadrante(agora))
            return

        ui.newline_status()
        ui.info(f"{sinal.rotulo}  ·  {sinal.motivo}")
        self.log.info("sinal %s %s v=%d r=%d", sinal.direcao, sinal.variante,
                      sinal.verdes, sinal.vermelhas)
        self._rodar_gales(sinal.direcao)

    @staticmethod
    def _ultimas_do_quadrante_anterior(fechadas: list[dict], agora: float) -> list[dict]:
        """As 3 últimas velas do quadrante imediatamente anterior."""
        inicio_atual = inicio_do_quadrante(agora)
        inicio_anterior = inicio_atual - 300

        selecionadas: list[tuple[int, dict]] = []
        for v in fechadas:
            try:
                f = int(v["from"])
            except (KeyError, TypeError, ValueError):
                continue
            if inicio_anterior <= f < inicio_atual:
                selecionadas.append((f, v))

        selecionadas.sort(key=lambda par: par[0])
        return [v for _, v in selecionadas][-3:]

    # ─────────────────────────────────────────────────────────────
    #  Gales
    # ─────────────────────────────────────────────────────────────
    def _rodar_gales(self, direcao: str) -> None:
        base = self.cfg.stake
        entradas: list[tuple[float, float]] = []
        total_ciclo = 0.0

        for gale in range(GALES_FIXO + 1):
            valor = float(stake_inteiro(base, gale, self.cfg.payout))

            if valor > self.risk.e.saldo:
                ui.warn(f"saldo insuficiente para o {'gale ' + str(gale) if gale else 'entrada'} "
                        f"({valor:.0f} > {self.risk.e.saldo:.2f}) — ciclo encerrado")
                break

            if gale > 0:
                self._aguardar_abertura_da_vela()

            rotulo = "entrada" if gale == 0 else f"gale {gale}"
            try:
                ok, order_id = self.m.buy(valor, self.cfg.asset, direcao, self.cfg.expiry_min)
            except Exception as exc:
                self.log.error("ordem falhou: %s", exc)
                ui.error(f"ordem recusada: {exc}")
                raise

            if not ok:
                mensagem = str(order_id or "")
                self.log.error("ordem recusada: %s", mensagem)
                if "suspend" in mensagem.lower():
                    from src.broker import AtivoSuspenso
                    raise AtivoSuspenso(mensagem)
                ui.error(f"ordem recusada pela corretora: {mensagem}")
                break

            ui.newline_status()
            ui.info(f"{rotulo} · {direcao.upper()} · {valor:.0f} · id {order_id}")
            self.log.info("ordem %s stake=%.0f id=%s", direcao.upper(), valor, order_id)

            # relógio animado enquanto espera o resultado, sem tocar na rede
            t0_servidor = self._relogio()
            t0_local = time.time()

            def _tick() -> None:
                self._mostrar_relogio(t0_servidor + (time.time() - t0_local))

            try:
                resultado, pl = self.m.result(order_id, on_tick=_tick)
            except Exception as exc:
                self.log.error("resultado desconhecido id=%s: %s", order_id, exc)
                ui.error(f"resultado não obtido ({exc}) — encerrando o ciclo")
                raise

            ui.newline_status()
            entradas.append((valor, pl))
            total_ciclo += pl

            if resultado == "win":
                ui.success(f"WIN   {pl:+.2f}   (ciclo {total_ciclo:+.2f})")
                break
            if resultado == "equal":
                ui.warn("EMPATE — stake devolvido")
                break

            ui.error(f"LOSS  {pl:+.2f}")
            if gale < GALES_FIXO:
                ui.warn(f"abrindo gale {gale + 1} na próxima vela...")

        if entradas:
            self.risk.registrar_ciclo(entradas, total_ciclo)
            self.log.info("ciclo %d: %d entradas, P&L %.2f",
                          self.risk.e.ciclos, len(entradas), total_ciclo)

    def _aguardar_abertura_da_vela(self, limite: float = 10.0) -> float:
        """Espera o começo da próxima vela M1, pelo relógio do servidor.

        Aqui consultamos o servidor de verdade (e não o relógio estimado):
        errar a abertura da vela num gale significa entrar no meio do candle,
        com expiração deslocada e resultado contaminado.
        """
        t0 = time.time()
        while time.time() - t0 < limite:
            agora = self.m.server_time()
            self._offset = agora - time.time()
            if (agora % 60) < TOLERANCIA_ABERTURA:
                return agora
            time.sleep(0.2)
        self.log.warning("não peguei a abertura da vela em %.0fs", limite)
        return self._relogio()

    # ─────────────────────────────────────────────────────────────
    #  Utilitários
    # ─────────────────────────────────────────────────────────────
    @staticmethod
    def _apenas_fechadas(velas: list[dict], agora: float, intervalo: int = 60) -> list[dict]:
        """Remove o candle em formação, comparando com o relógio do SERVIDOR."""
        saida: list[dict] = []
        for v in velas or []:
            try:
                f = float(v["from"])
                t = float(v["to"]) if v.get("to") else f + intervalo
            except (KeyError, TypeError, ValueError):
                continue
            if t <= agora:
                saida.append(v)
        return saida

    def _mostrar_parada(self, motivo: StopReason) -> None:
        ui.blank()
        ui.newline_status()
        rotulos = {
            StopReason.META_LUCRO: ("🎯", "meta de lucro atingida", ui.OLIVE),
            StopReason.META_PERDA: ("🛑", "meta de perda atingida", ui.RUST),
            StopReason.SEM_SALDO: ("💸", "saldo insuficiente", ui.RUST),
            StopReason.LIMITE_CICLOS: ("⏹", "limite de ciclos atingido", ui.SAND),
        }
        icone, texto, cor = rotulos.get(motivo, ("⏹", motivo.value, ui.SAND))
        print()
        print("  " + ui.c(f"{icone}  {texto}", cor + ui.BOLD))


# ─────────────────────────────────────────────────────────────────────
def resumo_final(resumo: dict) -> None:
    ui.blank()
    ui.section("resultado da sessão")
    cor = ui.OLIVE if resumo["pnl"] >= 0 else ui.RUST
    sinal = "+" if resumo["pnl"] >= 0 else ""

    ui.kv("saldo inicial", f"{resumo['saldo_inicial']:,.2f}")
    ui.kv("saldo final", f"{resumo['saldo_final']:,.2f}")
    ui.kv("resultado", f"{sinal}{resumo['pnl']:,.2f}  ({sinal}{resumo['pnl_pct']}%)", cor)
    ui.kv("ciclos", f"{resumo['ciclos']}   ✓ {resumo['vitorias']}   ✕ {resumo['derrotas']}")
    ui.kv("taxa de ciclos", f"{resumo['taxa_ciclos']}%")
    ui.kv("gales usados", str(resumo["gales_usados"]))
    ui.kv("drawdown máximo", f"{resumo['drawdown_max']}%",
          ui.RUST if resumo["drawdown_max"] > 30 else ui.SAND)
    ui.blank()


def aviso_matematico(payout: float, taxa_ciclos: float = 0.0) -> None:
    """Mostra a conta do expectancy. Fica visível após cada sessão."""
    p = 0.5075   # acurácia medida da MHI em 41.602 sinais
    be = 1 / (1 + payout) if payout > 0 else 1.0
    exp = p * payout - (1 - p)

    ui.section("a conta que importa")
    ui.kv("acurácia medida da MHI", f"{p * 100:.2f}%", ui.SAND)
    ui.kv("breakeven neste payout", f"{be * 100:.2f}%", ui.SAND)
    ui.kv("expectancy por operação", f"{exp * 100:+.2f}%", ui.OLIVE if exp > 0 else ui.RUST)
    if taxa_ciclos:
        ui.kv("taxa de ciclos nesta sessão", f"{taxa_ciclos}%", ui.SMOKE)
    if exp <= 0:
        ui.blank()
        ui.warn("o expectancy é negativo: no longo prazo esta configuração perde dinheiro")
        ui.info("martingale não muda esse número — só redistribui as perdas")
    ui.blank()
