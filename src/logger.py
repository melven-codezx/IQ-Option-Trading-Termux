"""Logging local em arquivo. Nunca registra credenciais."""

from __future__ import annotations

import logging
import logging.handlers
import os
import re
from pathlib import Path

PASTA = Path(os.getenv("IQ_LOG_DIR", Path.home() / ".iq_option_termux"))
ARQUIVO = PASTA / "robot.log"

_MASCARA = [
    re.compile(r"(?i)(password|senha|passwd|pwd)\s*[=:]\s*\S+"),
    re.compile(r"(?i)('password'\s*:\s*')[^']+(')"),
    re.compile(r'(?i)("password"\s*:\s*")[^"]+(")'),
    re.compile(r'(?i)("ssid"\s*:\s*")[^"]+(")'),
    re.compile(r"(?i)(authorization:\s*bearer\s+)\S+"),
]


class _FiltroSecreto(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
            for padrao in _MASCARA:
                msg = padrao.sub("***", msg)
            record.msg = msg
            record.args = ()
        except Exception:
            pass
        return True


def get_logger(nome: str = "robot") -> logging.Logger:
    log = logging.getLogger(nome)
    if log.handlers:
        return log
    PASTA.mkdir(parents=True, exist_ok=True)
    h = logging.handlers.RotatingFileHandler(
        ARQUIVO, maxBytes=1_000_000, backupCount=2, encoding="utf-8"
    )
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(name)s %(message)s"))
    h.addFilter(_FiltroSecreto())
    log.addHandler(h)
    log.setLevel(logging.INFO)
    log.propagate = False
    return log
