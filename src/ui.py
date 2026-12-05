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


def center(text: str, color: str = CREAM) -> str:
    clean = _visible_len(text)
    pad = max(0, (width() - 2 - clean) // 2)
    return " " * pad + c(text, color)


def _visible_len(s: str) -> int:
    import re
    return len(re.sub(r"\033\[[0-9;]*m", "", s))


def banner() -> None:
    """Cabeçalho do robô."""
    w = width() - 2
    print()
    print(c(BOX_TL + BOX_H * w + BOX_TR, GOLD))
    print(c(BOX_V, GOLD) + center(f"{SIGIL}  {NAME}  {SIGIL}", GOLD + BOLD) + c(BOX_V, GOLD))
    print(c(BOX_V, GOLD) + center("automação de opções binárias · ambiente demo", SAND) + c(BOX_V, GOLD))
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
    line1 = f" {SIGIL} {NAME}"
    pad1 = " " * max(1, w - _visible_len(line1) - len(mode_label) - 4)
    print(c(BOX_V, GOLD) + c(line1, GOLD + BOLD) + pad1
          + c(f"[ {mode_label} ]", mode_color + BOLD) + " " + c(BOX_V, GOLD))

    print(c(BOX_V, GOLD) + c(" " * w, CREAM) + c(BOX_V, GOLD))

    saldo = f"{balance:,.2f} {currency}"
    pnl = f"{sign}{pnl_today:,.2f} {currency}"
    col = 22
    l1 = "  SALDO"
    l2 = "  PnL HOJE"
    l3 = "  CORRETORA"
    print(c(BOX_V, GOLD) + f" {c(l1, SAND):<{col + 11}}{c(saldo, CREAM + BOLD)}"
          + " " * max(0, w - col - len(saldo) - 13) + c(BOX_V, GOLD))
    print(c(BOX_V, GOLD) + f" {c(l2, SAND):<{col + 11}}{c(pnl, pnl_color + BOLD)}"
          + " " * max(0, w - col - len(pnl) - 13) + c(BOX_V, GOLD))
    print(c(BOX_V, GOLD) + f" {c(l3, SAND):<{col + 11}}{c(clock, COPPER)}"
          + " " * max(0, w - col - len(clock) - 13) + c(BOX_V, GOLD))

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
