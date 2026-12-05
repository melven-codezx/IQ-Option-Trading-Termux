"""
Memória local do saldo de abertura do dia.

O painel mostra "PnL hoje", e para isso precisamos saber com quanto a conta
abriu o dia. A API da IQ Option não expõe esse número, então ele é gravado
localmente na primeira vez que o robô conecta no dia.

O arquivo fica em ~/.iq_option_termux/dia.json — fora do repositório.
Ele guarda apenas data e valor de saldo, nunca credenciais.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

DIR = Path.home() / ".iq_option_termux"
ARQUIVO = DIR / "dia.json"


def _hoje() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _ler() -> dict:
    try:
        with open(ARQUIVO, "r", encoding="utf-8") as f:
            dados = json.load(f)
        return dados if isinstance(dados, dict) else {}
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {}


def _gravar(dados: dict) -> None:
    try:
        DIR.mkdir(parents=True, exist_ok=True)
        tmp = ARQUIVO.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dados, f)
        os.replace(tmp, ARQUIVO)
        os.chmod(ARQUIVO, 0o600)
    except OSError:
        pass          # sem permissão de escrita: o robô segue sem a memória


def saldo_de_abertura(conta: str, saldo_atual: float) -> float:
    """Devolve o saldo com que a conta abriu o dia; grava se for a 1ª vez.

    A chave inclui a conta (PRACTICE/REAL) porque as duas têm saldos
    independentes.
    """
    hoje = _hoje()
    dados = _ler()
    registro = dados.get(conta) or {}

    if registro.get("data") == hoje and isinstance(registro.get("saldo"), (int, float)):
        return float(registro["saldo"])

    dados[conta] = {"data": hoje, "saldo": round(float(saldo_atual), 2)}
    _gravar(dados)
    return float(saldo_atual)


def pnl_do_dia(conta: str, saldo_atual: float) -> float:
    abertura = saldo_de_abertura(conta, saldo_atual)
    return round(saldo_atual - abertura, 2)
