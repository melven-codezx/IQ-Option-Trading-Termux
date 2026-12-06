"""
Sistema visual — clássico e minimalista, paleta quente.

Sem dependências externas: usa apenas códigos ANSI de 256 cores, que o Termux
renderiza nativamente. Nada de colorama, rich ou termcolor.
"""

from __future__ import annotations

import os
import shutil
import sys

# ─────────────────────────────────────────────────────────────────────
#  Paleta quente clássica
# ─────────────────────────────────────────────────────────────────────
GOLD      = "\033[38;5;214m"   # âmbar dourado — cor principal
AMBER     = "\033[38;5;208m"   # laranja-âmbar
COPPER    = "\033[38;5;173m"   # cobre suave
CREAM     = "\033[38;5;223m"   # creme quente — texto
SAND      = "\033[38;5;180m"   # areia — texto secundário
EMBER     = "\033[38;5;202m"   # brasa — alerta
RUST      = "\033[38;5;131m"   # ferrugem — erro
OLIVE     = "\033[38;5;107m"   # verde-oliva — positivo
SMOKE     = "\033[38;5;240m"   # fumaça — discreto
_WIDE = set("⏸⏱⚜🎯🛑💸⏹")         # caracteres de largura dupla
BOLD      = "\033[1m"
DIM       = "\033[2m"
RESET     = "\033[0m"

BOX_H  = "─"
BOX_V  = "│"
BOX_TL = "╭"
BOX_TR = "╮"
BOX_BL = "╰"
BOX_BR = "╯"

NAME  = "IQ OPTION TRADING TERMUX"
SIGIL = "⚜"

_ANSI_OK = True


def init() -> None:
    """Prepara o terminal. Chamado uma vez na inicialização."""
    global _ANSI_OK
    if os.name == "nt":
        try:
            import colorama  # type: ignore
            colorama.just_fix_windows_console()
        except Exception:
            pass
    if not sys.stdout.isatty():
        # saída redirecionada (log, pipe): mantém cores mas não quebra
        pass
    _ANSI_OK = True


def width() -> int:
    try:
        w = shutil.get_terminal_size((78, 24)).columns
    except Exception:
        w = 78
    return max(56, min(w, 84))


# ─────────────────────────────────────────────────────────────────────
#  Primitivas
# ─────────────────────────────────────────────────────────────────────
def c(text: str, color: str) -> str:
    return f"{color}{text}{RESET}"


def rule(char: str = BOX_H, color: str = SMOKE) -> str:
    return c(char * (width() - 2), color)


def center(text: str, color: str = CREAM, total: int | None = None) -> str:
    """Centraliza e completa a linha até a largura toda."""
    if total is None:
        total = width() - 2
    clean = _visible_len(text)
    esq = max(0, (total - clean) // 2)
    dir_ = max(0, total - clean - esq)
    return " " * esq + c(text, color) + " " * dir_


def _visible_len(s: str) -> int:
    """Largura em colunas do terminal, já sem os códigos ANSI."""
    import re
    limpo = re.sub(r"\033\[[0-9;]*m", "", s)
    return sum(2 if ch in _WIDE else 1 for ch in limpo)


def _painel(segs: list[tuple[str, str]], w: int) -> str:
    """Monta uma linha do painel fechando exatamente na coluna w."""
    usado = sum(_visible_len(t) for t, _ in segs)
    return (c(BOX_V, GOLD) + "".join(c(t, cor) for t, cor in segs)
            + " " * max(0, w - usado) + c(BOX_V, GOLD))


def banner() -> None:
    """Cabeçalho do robô."""
    w = width() - 2
    print()
    print(c(BOX_TL + BOX_H * w + BOX_TR, GOLD))
    print(c(BOX_V, GOLD) + center(f"{SIGIL}  {NAME}  {SIGIL}", GOLD + BOLD, w) + c(BOX_V, GOLD))
    print(c(BOX_V, GOLD) + center("automação de opções binárias · ambiente demo", SAND, w) + c(BOX_V, GOLD))
    print(c(BOX_BL + BOX_H * w + BOX_BR, GOLD))
    print()


def section(title: str) -> None:
    """Título de seção discreto."""
    print()
    print(c(f"  {BOX_TL}{BOX_H} ", COPPER) + c(title.upper(), GOLD + BOLD))
    print(c("  " + BOX_V, COPPER))


def kv(label: str, value: str, value_color: str = CREAM, indent: int = 4) -> None:
    pad = " " * indent
    print(f"{pad}{c(label, SAND)}  {c(value, value_color)}")


def item(idx: int, text: str, hint: str = "", color: str = CREAM) -> None:
    num = c(f"{idx:>2}", GOLD + BOLD)
    # se o texto já traz cores próprias, não envelopar de novo (o reset
    # interno do ANSI apagaria a cor do resto da linha)
    corpo = text if "\033[" in text else c(text, color)
    print(f"    {num}  {c('·', SMOKE)}  {corpo}" + (f"  {c(hint, SMOKE)}" if hint else ""))


def success(msg: str) -> None:
    print(f"    {c('✓', OLIVE)}  {c(msg, CREAM)}")


def warn(msg: str) -> None:
    print(f"    {c('!', EMBER)}  {c(msg, EMBER)}")


def error(msg: str) -> None:
    print(f"    {c('✕', RUST)}  {c(msg, RUST)}")


def info(msg: str) -> None:
    print(f"    {c('·', SMOKE)}  {c(msg, SAND)}")


def blank() -> None:
    print()


# ─────────────────────────────────────────────────────────────────────
#  Componentes
# ─────────────────────────────────────────────────────────────────────
def header_account(name: str, balance: float, currency: str, pnl_today: float,
                   mode: str, clock: str) -> None:
    """Painel de conta: saldo, PnL do dia, modo e relógio da corretora."""
    w = width() - 2
    pnl_color = OLIVE if pnl_today >= 0 else RUST
    sign = "+" if pnl_today >= 0 else ""
    mode_color = OLIVE if mode.upper() == "PRACTICE" else EMBER
    mode_label = "DEMO" if mode.upper() == "PRACTICE" else "REAL"

    print()
    print(c(BOX_TL + BOX_H * w + BOX_TR, GOLD))

    esq = f" {SIGIL} {NAME}"
    dir_ = f"[ {mode_label} ]"
    meio = " " * max(1, w - _visible_len(esq) - _visible_len(dir_) - 2)
    print(_painel([(esq, GOLD + BOLD), (meio, CREAM), (dir_ + " ", mode_color + BOLD)], w))

    print(c(BOX_V, GOLD) + " " * w + c(BOX_V, GOLD))

    col = 21
    saldo = f"{balance:,.2f} {currency}"
    pnl = f"{sign}{pnl_today:,.2f} {currency}"
    for rotulo, valor, cor in (("SALDO", saldo, CREAM + BOLD),
                               ("PnL HOJE", pnl, pnl_color + BOLD),
                               ("CORRETORA", clock, COPPER)):
        print(_painel([(f"  {rotulo:<{col - 2}}", SAND), (valor, cor)], w))

    print(c(BOX_BL + BOX_H * w + BOX_BR, GOLD))


def ask(label: str, secret: bool = False) -> str:
    """Input estilizado."""
    import getpass
    prompt = f"    {c('›', GOLD)}  {c(label, SAND)}  "
    try:
        if secret:
            return getpass.getpass(prompt)
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        error("entrada interrompida")
        raise SystemExit(1)


def ask_int(label: str, default: int | None = None, minimum: int = 1,
            maximum: int = 10**9) -> int:
    while True:
        raw = ask(label + (f" {c(f'[{default}]', SMOKE)}" if default is not None else ""))
        if not raw and default is not None:
            return default
        try:
            v = int(raw)
        except ValueError:
            warn("digite um número inteiro")
            continue
        if v < minimum or v > maximum:
            warn(f"valor deve estar entre {minimum} e {maximum}")
            continue
        return v


def ask_float(label: str, default: float | None = None, minimum: float = 0.0) -> float:
    while True:
        raw = ask(label + (f" {c(f'[{default}]', SMOKE)}" if default is not None else ""))
        if not raw and default is not None:
            return default
        try:
            v = float(raw.replace(",", "."))
        except ValueError:
            warn("digite um número")
            continue
        if v < minimum:
            warn(f"valor deve ser >= {minimum}")
            continue
        return v


def confirm(question: str, phrase: str) -> bool:
    """Confirmação por frase exata. Usado em ações de risco."""
    print()
    warn(question)
    raw = ask(f'digite {c(phrase, GOLD + BOLD)} para confirmar')
    return raw.strip().upper() == phrase.upper()


# ─────────────────────────────────────────────────────────────────────
#  Linha de status dinâmica (relógio da corretora)
# ─────────────────────────────────────────────────────────────────────
def is_tty() -> bool:
    """A saída é um terminal interativo?"""
    try:
        return bool(sys.stdout.isatty())
    except Exception:
        return False


def status(line: str) -> None:
    """Redesenha uma linha no lugar, sem poluir o histórico.

    Fora de um terminal (log, pipe, nohup) não redesenha: cada quadro viraria
    uma linha nova e o arquivo de log ficaria ilegível.
    """
    if not is_tty():
        return
    try:
        largura = shutil.get_terminal_size((78, 24)).columns
    except Exception:
        largura = 78
    limpa = line
    visivel = _visible_len(limpa)
    if visivel > largura - 1:
        limpa = limpa[: largura - 1]
    sys.stdout.write("\r" + limpa + " " * max(0, largura - _visible_len(limpa) - 1))
    sys.stdout.flush()


def newline_status() -> None:
    """Fecha a linha de status para poder escrever embaixo."""
    if not is_tty():
        return
    sys.stdout.write("\n")
    sys.stdout.flush()


# ─────────────────────────────────────────────────────────────────────
#  Cartão por entrada
# ─────────────────────────────────────────────────────────────────────
#  Um retângulo por entrada. O título fica ACIMA da caixa, desenhada com
#  ┌ ┐ └ ┘. O cartão nasce ABERTO (sem a borda de baixo) porque o resultado
#  ainda não existe; a linha de espera ocupa o lugar da divisória e é
#  reescrita no mesmo lugar até a corretora fechar a ordem. Quando fecha,
#  a divisória substitui a espera e o resultado entra DENTRO do retângulo.
#  Nada é reimpresso.

CARTAO_W = 58                      # largura interna da caixa
_ROT = 11                          # largura da coluna de rótulo
_C1 = 2 + 1 + 2 + _ROT             # coluna do primeiro valor (=16)
_C2 = 31                           # coluna do segundo rótulo
_C2W = 7

import re as _re
from dataclasses import dataclass as _dataclass


def _clarg(s: str) -> int:
    """Largura em colunas, considerando os caracteres de largura dupla."""
    return sum(2 if ch in _WIDE else 1 for ch in s)


def _corta(segs: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Encolhe do fim até o conteúdo caber na caixa — nunca estoura a borda."""
    segs = list(segs)
    while segs and sum(_clarg(t) for t, _ in segs) > CARTAO_W:
        texto, cor = segs[-1]
        if len(texto) <= 1:
            segs.pop()
        else:
            segs[-1] = (texto[:-1], cor)
    return segs


def _linha(segs: list[tuple[str, str]]) -> str:
    segs = _corta(segs)
    usado = sum(_clarg(t) for t, _ in segs)
    return ("  " + c(BOX_V, GOLD) + "".join(c(t, cor) for t, cor in segs)
            + " " * max(0, CARTAO_W - usado) + c(BOX_V, GOLD))


def _vazio() -> str:
    return "  " + c(BOX_V + " " * CARTAO_W + BOX_V, GOLD)


def _borda(esq: str = "┌", dir_: str = "┐") -> str:
    return "  " + c(esq + BOX_H * CARTAO_W + dir_, GOLD)


def _campo(icone, rot, val, cval=CREAM, rot2=None, val2=None, c2=SAND, cico=SAND) -> str:
    segs = [(f"  {icone}  ", cico), (f"{rot:<{_ROT}}", SAND), (val, cval)]
    if rot2:
        segs.append((" " * max(2, _C2 - _C1 - _clarg(val)), CREAM))
        segs.append((f"{rot2:<{_C2W}}", SAND))
        segs.append((val2, c2))
    return _linha(segs)


def _continua(texto: str, cor: str = SMOKE) -> str:
    espaco = CARTAO_W - _C1 - 1
    if _clarg(texto) > espaco:
        texto = texto[:espaco - 1] + "…"
    return _linha([(" " * _C1, CREAM), (texto, cor)])


def moeda(v: float) -> str:
    return f"{v:.2f}".replace(".", ",")


def moeda_sinal(v: float) -> str:
    return ("+" if v >= 0 else "") + moeda(v)


@_dataclass
class EntradaCartao:
    """Tudo que o cartão precisa saber sobre UMA entrada."""
    titulo: str
    cor_titulo: str
    entrada: str
    expira: str
    vela: str
    ativo: str
    payout: float
    direcao: str                      # "call" | "put"
    analise_rotulo: str = "ANÁLISE"
    analise: str = ""
    nota: str = ""
    stake: float = 1.0
    gale: str = "—"
    pnl: float = 0.0
    saldo: float = 0.0
    cor_stake: str = CREAM
    cor_gale: str = SAND


def cartao_aberto(e: EntradaCartao) -> list[str]:
    """Desenha o cartão SEM a borda de baixo — o resultado entra depois."""
    call = e.direcao.lower() == "call"
    cor_dir = OLIVE if call else EMBER
    seta = "▲" if call else "▼"

    esq = f"  ◷  ENTRADA {e.entrada}   EXPIRA {e.expira}"
    dir_ = f"VELA {e.vela}"
    sobre = CARTAO_W - _clarg(esq) - _clarg(dir_) - 1
    linha_h = _linha([
        ("  ◷  ", SAND), ("ENTRADA ", SAND), (e.entrada, CREAM),
        ("   EXPIRA ", SAND), (e.expira, CREAM),
        (" " * max(1, sobre), CREAM), (dir_, SAND),
    ])

    linhas = [
        f"  {c('◆', e.cor_titulo)} {c(e.titulo, e.cor_titulo + BOLD)}",
        _borda("┌", "┐"),
        _vazio(),
        linha_h,
        _campo("◈", "PAR", e.ativo, CREAM, "PAYOUT", f"{e.payout * 100:.0f}%"),
        _campo("▸", "DIREÇÃO", f"{e.direcao.upper()} {seta}", cor_dir),
        _campo("✦", e.analise_rotulo, e.analise),
    ]
    if e.nota:
        linhas.append(_continua(e.nota))
    linhas += [
        _borda("├", "┤"),
        _campo("●", "STAKE", moeda(e.stake), e.cor_stake, "GALE", e.gale, e.cor_gale),
        _campo("●", "PnL ACTUAL", moeda_sinal(e.pnl),
               OLIVE if e.pnl >= 0 else RUST, "SALDO", moeda(e.saldo)),
    ]
    return linhas


def cartao_espera(segundos: float) -> str:
    """Linha que ocupa o lugar da divisória enquanto a ordem está aberta."""
    return _linha([("  ⋯  ", SMOKE),
                   (f"aguardando resultado · {max(0, int(round(segundos)))}s", SMOKE)])


def cartao_fechar(estado: str, valor: float, extra: str = "",
                  cor_extra: str = SMOKE) -> list[str]:
    """Fecha a caixa com o resultado dentro. estado: win | loss | equal."""
    if estado == "win":
        ico, nome, cor = "✓", "WIN ", OLIVE
    elif estado == "equal":
        ico, nome, cor = "=", "EMPATE", SAND
    else:
        ico, nome, cor = "✕", "LOSS", RUST

    linhas = [
        _borda("├", "┤"),
        _linha([(f"  {ico}  ", cor), ("RESULTADO  ", SAND),
                (f"{nome:<7}", cor), (moeda_sinal(valor), cor)]),
    ]
    if extra:
        linhas.append(_linha([(" " * 5, CREAM), (extra, cor_extra)]))
    linhas.append(_borda("└", "┘"))
    return linhas


# ── escrita ao vivo da linha de espera ───────────────────────────────
_espera_largura = [0]


def espera_escrever(linha: str) -> None:
    """Escreve a linha de espera sem quebrar linha (fica reescrevível)."""
    if not is_tty():
        return
    sys.stdout.write(linha)
    sys.stdout.flush()
    _espera_largura[0] = _visible_len(linha)


def espera_atualizar(linha: str) -> None:
    """Reescreve a linha de espera no mesmo lugar."""
    if not is_tty():
        return
    # folga fixa: todos os quadros têm a mesma largura, e a sobra cobre o
    # caso de algum glifo ser renderizado como largura dupla
    sys.stdout.write("\r" + linha + " " * 8)
    sys.stdout.flush()
    _espera_largura[0] = _visible_len(linha)


def espera_fechar(linha: str) -> None:
    """Troca a linha de espera pela divisória e desce para o resultado."""
    if not is_tty():
        return
    sys.stdout.write("\r" + linha + " " * 8 + "\n")
    sys.stdout.flush()
    _espera_largura[0] = 0
