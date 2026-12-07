#!/usr/bin/env python3
"""
IQ OPTION TRADING TERMUX
========================
Robô de opções binárias com a estratégia MHI, feito para rodar no Termux.

    python main.py            conexão real com a IQ Option
    python main.py --sim      emulação offline, sem credenciais

Nenhuma credencial é gravada em disco. Nenhum dado de sessão vai para o git.
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src import dia, ui
from src.catalog import Catalog
from src.catalogacao import Catalogacao, JANELA_PADRAO, catalogar_varios
from src.engine import Config, Engine, aviso_matematico, resumo_final
from src.logger import get_logger
from src.mhi import (GALES_FIXO, MULTIPLICADOR_GALE, ENTRADA_POR_VARIANTE,
                     exposicao_da_escada, margem_minima, stake_inteiro)
from src.risk import Params, RiskEngine

log = get_logger()


# ─────────────────────────────────────────────────────────────────────
#  Explicação da estratégia — mostrada antes de operar
# ─────────────────────────────────────────────────────────────────────
def explicar_mhi(variant: str) -> None:
    entrada = ENTRADA_POR_VARIANTE.get(variant.upper(), 0) + 1

    ui.section("estratégia · MHI")
    print("  " + ui.c("quadrantes de 5 velas M1, alinhados à hora", ui.SAND))
    print("  " + ui.c(":00 :01 :02 :03 :04  │  :05 :06 :07 :08 :09", ui.SMOKE))
    ui.blank()
    ui.kv("1", "olha as 3 últimas velas do quadrante anterior")
    ui.kv("2", "conta verdes e vermelhas")
    ui.kv("3", "a cor em MINORIA define a direção")
    ui.kv("4", f"entra na vela {entrada} do quadrante atual  →  {variant}")
    ui.kv("5", f"se perder, {GALES_FIXO} gales nas velas seguintes, mesma direção")
    ui.kv("6", "doji invalida o sinal e o quadrante é ignorado")
    ui.blank()
    if variant.upper() == "MHI3":
        ui.info("na MHI3 o 3º gale cai na 1ª vela do quadrante seguinte — o ciclo atravessa")
        ui.blank()


def aviso_estrategia() -> None:
    ui.section("o que os dados dizem")
    ui.kv("acurácia medida", "50,75%  (41.602 sinais, 8 pares)", ui.SAND)
    ui.kv("breakeven @87%", "53,48%", ui.SAND)
    ui.kv("resultado esperado", "negativo", ui.RUST)
    ui.blank()
    ui.warn("esta estratégia perde dinheiro no longo prazo, com ou sem gales")
    ui.info("o robô funciona. a estratégia é que não tem vantagem.")
    ui.blank()


# ─────────────────────────────────────────────────────────────────────
#  Catálogo
# ─────────────────────────────────────────────────────────────────────
def escolher_par(broker) -> tuple[str, float, Catalogacao]:
    """Cataloga os pares: para cada um, qual MHI está funcionando agora."""
    ui.section("catalogação automática")
    ui.info("lendo o catálogo da corretora...")

    cat = Catalog()
    total = cat.sync(broker)
    abertos = cat.abertos_agora(broker.server_time())

    if not abertos:
        ui.error("nenhum par aberto neste momento")
        raise SystemExit(1)

    # catalogação é uma operação mais lenta: mostra o andamento
    ui.blank()
    ui.info(f"catalogando {JANELA_PADRAO} quadrantes (~1h) em cada par...")

    def progresso(i: int, n: int, nome: str) -> None:
        ui.status("  " + ui.c("│", ui.SMOKE) + " "
                  + ui.c(f"[{i}/{n}]", ui.COPPER) + " "
                  + ui.c(nome, ui.CREAM))

    # uma folga de candidatos porque algum pode falhar ou não ter histórico
    resultados = catalogar_varios(broker, abertos[:14], JANELA_PADRAO, progresso)
    ui.newline_status()

    if not resultados:
        ui.error("não foi possível catalogar nenhum par agora")
        raise SystemExit(1)

    top = resultados[:10]

    ui.blank()
    ui.kv("pares no catálogo", str(total), ui.SAND)
    ui.kv("abertos agora", str(len(abertos)), ui.SAND)
    ui.kv("janela analisada", f"{JANELA_PADRAO} quadrantes (~1 hora)", ui.SAND)
    ui.blank()

    for i, c in enumerate(top, 1):
        m = c.melhor
        cor = ui.OLIVE if c.significativa else ui.SAND
        texto = (ui.c(f"{c.ativo:<16}", cor)
                 + ui.c(m.variante, ui.GOLD + ui.BOLD)
                 + ui.c(f"   PAYOUT {c.payout * 100:.0f}%", cor))
        dica = f"{m.vitorias}/{m.ciclos} ciclos · direto {m.pct_direto}"
        if not c.significativa:
            dica += "  · dentro do acaso"
        ui.item(i, texto, dica)

    ui.blank()
    aprovados = [c for c in top if c.significativa]
    if not aprovados:
        ui.warn("nenhum par bate o acaso nesta janela")
        ui.info("com 12 quadrantes, a sorte sozinha já rende ~97% dos ciclos e ~58% direto")
        ui.info("a lista está aqui porque você pediu — mas ela não separa par bom de par ruim")
    else:
        ui.success(f"{len(aprovados)} par(es) acima do acaso: "
                   + ", ".join(f"{c.ativo} ({c.melhor.pct_direto} direto)" for c in aprovados))
    ui.blank()

    while True:
        n = ui.ask_int("escolha o par", minimum=1, maximum=len(top))
        escolhido = top[n - 1]

        try:
            velas = broker.candles(escolhido.ativo, 60, 3)
        except Exception as exc:
            ui.error(f"{escolhido.ativo} não respondeu ({exc}) — escolha outro")
            continue
        if not velas:
            ui.error(f"{escolhido.ativo} não devolveu velas — escolha outro")
            continue

        ui.success(f"selecionado · {escolhido.ativo}  ({escolhido.payout * 100:.0f}%)")
        return escolhido.ativo, escolhido.payout, escolhido


# ─────────────────────────────────────────────────────────────────────
#  Login e escolha de conta
# ─────────────────────────────────────────────────────────────────────
def escolher_conta() -> str:
    print()
    print("  " + ui.c("┌" + "─" * 46 + "┐", ui.COPPER))
    print("  " + ui.c("│", ui.COPPER) + "  " + ui.c("Em qual conta deseja operar?", ui.GOLD + ui.BOLD).ljust(51) + ui.c("│", ui.COPPER))
    print("  " + ui.c("└" + "─" * 46 + "┘", ui.COPPER))
    ui.blank()
    ui.item(1, "Demo", "capital fictício · sem risco", ui.OLIVE)
    ui.item(2, "Real", "capital próprio · risco total", ui.EMBER)
    ui.blank()

    while True:
        n = ui.ask_int("opção", minimum=1, maximum=2)
        if n == 1:
            return "PRACTICE"
        return "REAL"


def barreira_conta_real() -> bool:
    """Portão de consentimento informado para a conta real."""
    ui.blank()
    ui.section("conta real · pare e leia")
    ui.kv("acurácia da MHI", "50,75%", ui.SAND)
    ui.kv("necessário para empatar", "53,48%", ui.EMBER)
    ui.kv(f"com {GALES_FIXO} gales", "1 ciclo em 8 perde a escada inteira", ui.RUST)
    ui.blank()
    ui.warn("este robô foi medido e perde dinheiro. em conta real, isso é prejuízo real.")
    ui.blank()
    return ui.confirm(
        "Para prosseguir em conta real, confirme que leu e entendeu:",
        "CONFIRMO",
    )


# ─────────────────────────────────────────────────────────────────────
#  Configuração da sessão
# ─────────────────────────────────────────────────────────────────────
def configurar(payout: float, saldo: float,
               catalogacao: Catalogacao) -> tuple[Params, str]:
    ui.section("configuração da sessão")

    stake_padrao = max(1.0, round(saldo * 0.01, 2))
    stake = ui.ask_float(
        f"valor da entrada {ui.c(f'[1% do saldo ≈ {stake_padrao:.2f}]', ui.SMOKE)}",
        default=stake_padrao, minimum=1.0,
    )
    tp = ui.ask_float("meta de lucro (TP)   · 0 = sem meta", default=0.0, minimum=0.0)
    sl = ui.ask_float("meta de perda (SL)   · 0 = sem meta", default=0.0, minimum=0.0)

    ui.blank()
    ui.kv("gales (GALES)", f"{GALES_FIXO}  ·  fixo por definição da estratégia", ui.GOLD)
    ui.kv("multiplicador", f"× {MULTIPLICADOR_GALE} sobre a entrada anterior", ui.GOLD)
    ui.blank()

    # ── variante: a catalogação sugere, o operador confirma ──
    ui.section("variante sugerida pela catalogação")
    for nome, d in catalogacao.desempenhos.items():
        escolhida = nome == catalogacao.variante
        marca = ui.c("→", ui.GOLD + ui.BOLD) if escolhida else " "
        cor_nome = ui.GOLD + ui.BOLD if escolhida else ui.SMOKE

        if not d.ciclos:
            print(f"    {marca}  {ui.c(f'{nome:<6}', cor_nome)}"
                  f"{ui.c('sem sinal na janela', ui.SMOKE)}")
            continue

        print(f"    {marca}  {ui.c(f'{nome:<6}', cor_nome)}"
              f"{ui.c(f'{d.pct:>5}', ui.CREAM)}"
              f"{ui.c(f'   {d.vitorias}/{d.ciclos} ciclos', ui.SMOKE)}"
              f"{ui.c(f'   {d.diretas} diretas, {d.gale1 + d.gale2 + d.gale3} em gale', ui.SMOKE)}")
    ui.blank()

    variant = catalogacao.variante
    entrada = ENTRADA_POR_VARIANTE[variant] + 1
    ui.success(f"sugestão · {variant} · entrada na vela {entrada} do quadrante")

    if not catalogacao.confiavel:
        ui.warn("amostra pequena: a catalogação pode estar refletindo sorte, não padrão")
        ui.blank()

    if not ui.confirm(f"operar {catalogacao.ativo} com {variant}?", "SIM"):
        n = ui.ask_int("variante · 1=MHI1  2=MHI2  3=MHI3", minimum=1, maximum=3)
        variant = {1: "MHI1", 2: "MHI2", 3: "MHI3"}[n]
        entrada = ENTRADA_POR_VARIANTE[variant] + 1
        ui.blank()
        ui.success(f"{variant} · entrada na vela {entrada} do quadrante")

    # exposição total da escada
    total = exposicao_da_escada(stake, GALES_FIXO)
    margem = margem_minima(stake, GALES_FIXO, payout)
    ui.blank()
    ui.kv("escada de gales", "  →  ".join(
        f"{stake_inteiro(stake, g):.0f}" for g in range(GALES_FIXO + 1)
    ), ui.SMOKE)
    ui.kv("exposição máxima do ciclo",
          f"{total:.2f}  ({total / saldo * 100:.1f}% do saldo)",
          ui.EMBER if total > saldo * 0.3 else ui.SAND)
    ui.kv("margem se o último gale vencer", f"{margem:+.2f}",
          ui.OLIVE if margem > 0 else ui.RUST)
    if margem <= 0:
        ui.error(f"com payout de {payout * 100:.1f}%, esta escada não fecha: "
                 "um gale vencedor ainda deixaria o ciclo no vermelho")
    if total > saldo:
        ui.error("a escada de gales excede o saldo — o ciclo vai quebrar no meio")
        if not ui.confirm("continuar mesmo assim?", "SIM"):
            raise SystemExit(0)
    ui.blank()

    return Params(tp=tp, sl=sl, stake=stake), variant


# ─────────────────────────────────────────────────────────────────────
#  Operação
# ─────────────────────────────────────────────────────────────────────
def modo_operacao() -> None:
    from src.broker import AccountBlocked, Broker, ConnectionLost

    ui.banner()

    ui.section("acesso")
    email = ui.ask("e-mail")
    senha = ui.ask("senha", secret=True)
    ui.blank()

    modo = escolher_conta()

    if modo == "REAL":
        if not barreira_conta_real():
            ui.blank()
            ui.info("operação em conta real cancelada")
            raise SystemExit(0)
    else:
        ui.blank()
        ui.success("conta demo selecionada · nenhum capital real envolvido")

    broker = Broker(log)
    try:
        snap = broker.login(email, senha, modo)
    except AccountBlocked as exc:
        ui.blank()
        ui.error(str(exc))
        raise SystemExit(2)
    except ConnectionLost as exc:
        ui.blank()
        ui.error(f"não foi possível conectar: {exc}")
        raise SystemExit(3)

    pnl_hoje = dia.pnl_do_dia(snap.account_type, snap.balance)
    ui.header_account("trader", snap.balance, snap.currency, pnl_hoje, snap.mode, snap.clock)

    saldo_inicial = snap.balance

    try:
        ativo, payout, catalogacao = escolher_par(broker)
        params, variant = configurar(payout, broker.balance(), catalogacao)
        explicar_mhi(variant)
        aviso_estrategia()

        if not ui.confirm("iniciar operação autônoma?", "INICIAR"):
            ui.info("cancelado")
            raise SystemExit(0)

        risk = RiskEngine(params, broker.balance())
        cfg = Config(asset=ativo, payout=payout, stake=params.stake, variant=variant)
        eng = Engine(broker, risk, cfg, log)
        resumo = eng.run()

        resumo_final(resumo)
        # usa o payout MEDIDO nas ordens, não o anunciado no catálogo
        aviso_matematico(resumo.get("payout_real", payout), resumo["taxa_ciclos"])

        snap = broker.refresh()
        ui.header_account("trader", snap.balance, snap.currency,
                          dia.pnl_do_dia(snap.account_type, snap.balance),
                          snap.mode, snap.clock)
        if snap.reconnects:
            ui.kv("reconexões nesta sessão", str(snap.reconnects), ui.OLIVE)
        ui.blank()

    except KeyboardInterrupt:
        ui.blank()
        ui.info("interrompido pelo usuário")
        try:
            snap = broker.refresh()
            pnl = snap.balance - saldo_inicial
            ui.kv("resultado parcial", f"{pnl:+.2f}", ui.OLIVE if pnl >= 0 else ui.RUST)
        except Exception:
            pass
    finally:
        broker.disconnect()


# ─────────────────────────────────────────────────────────────────────
#  Emulação offline (estudo, não é validação)
# ─────────────────────────────────────────────────────────────────────
def modo_sim(instavel: bool = False, speed: float = 20.0, ciclos: int = 6) -> None:
    from src.simulator import SimMarket

    ui.banner()
    ui.section("modo emulação")
    ui.info("sem credenciais · mercado sintético · nenhum capital real")
    if instavel:
        ui.warn("falhas de rede serão injetadas de propósito para testar a resiliência")
    ui.blank()

    market = SimMarket(payout=0.87, speed=speed, instavel=instavel)
    ui.header_account("trader", market.balance(), "USD", 0.0, "PRACTICE", _fmt_clock(market.server_time()))

    ui.section("catalogação automática")
    pares = [
        ("EURUSD-OTC", 0.87), ("GBPUSD-OTC", 0.86), ("USDJPY-OTC", 0.85),
        ("AUDUSD-OTC", 0.84), ("USDCAD-OTC", 0.83), ("EURGBP-OTC", 0.82),
    ]
    ui.blank()
    for i, (nome, pay) in enumerate(pares, 1):
        ui.item(i, f"{nome:<18}", f"payout {pay * 100:.0f}%   OTC", ui.CREAM)
    ui.blank()
    ativo, payout = pares[0]
    ui.success(f"selecionado · {ativo}  ({payout * 100:.0f}%)")

    params = Params(tp=0.0, sl=0.0, stake=1.0, max_ciclos=ciclos)
    variant = "MHI1"
    explicar_mhi(variant)
    aviso_estrategia()

    risk = RiskEngine(params, market.balance())
    cfg = Config(asset=ativo, payout=payout, stake=params.stake, variant=variant, poll=0.05)
    eng = Engine(market, risk, cfg, log)
    resumo = eng.run()

    resumo_final(resumo)
    aviso_matematico(payout, resumo["taxa_ciclos"])
    ui.kv("resiliência", market.resumo_rede(), ui.SAND)
    ui.blank()


def _fmt_clock(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%H:%M:%S") + " UTC"


# ─────────────────────────────────────────────────────────────────────
def main() -> int:
    ui.init()
    try:
        if "--sim" in sys.argv:
            ciclos = 6
            for i, a in enumerate(sys.argv):
                if a == "--ciclos" and i + 1 < len(sys.argv):
                    ciclos = int(sys.argv[i + 1])
            modo_sim(instavel="--instavel" in sys.argv, ciclos=ciclos)
        else:
            modo_operacao()
    except KeyboardInterrupt:
        print()
        ui.info("encerrado")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
