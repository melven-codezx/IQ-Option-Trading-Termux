"""
Conexão com a IQ Option, com reconexão automática e relógio da corretora.

Três responsabilidades:
  1. Login e-email/senha, seleção de conta (PRACTICE / REAL).
  2. Reconexão automática com backoff exponencial quando a rede cai.
  3. Exposição do relógio do SERVIDOR da corretora (não o do aparelho) —
     essencial, porque a MHI depende de entrar no :00/:05/:10 exato e o
     relógio do celular costuma estar dessincronizado alguns segundos.

Nenhuma credencial é gravada em disco. Nada de .env, nada de cache de login.
"""

from __future__ import annotations

import contextlib
import signal
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from src import ui

MAX_RETRIES = 6
BASE_DELAY = 2.0
MAX_DELAY = 30.0

# tempo máximo que aceitamos esperar por uma chamada de mercado antes de
# considerar a conexão perdida. Sem isso a biblioteca trava o robô para sempre.
TIMEOUT_CHAMADA = 30


@contextlib.contextmanager
def _deadline(segundos: int = TIMEOUT_CHAMADA):
    """Aborta o bloco com TimeoutError após N segundos.

    Usa SIGALRM (disponível no Termux/Linux). Se não houver sinal disponível,
    roda sem limite em vez de quebrar.
    """
    if threading.current_thread() is not threading.main_thread():
        yield
        return

    def _estourou(signum, frame):
        raise TimeoutError(f"chamada excedeu {segundos}s")

    anterior = signal.signal(signal.SIGALRM, _estourou)
    signal.alarm(segundos)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, anterior)


class ConnectionLost(RuntimeError):
    """Rede caiu ou socket morreu."""


class AccountBlocked(RuntimeError):
    """Tentativa de operar fora da conta DEMO sem confirmação explícita."""


class AtivoSuspenso(RuntimeError):
    """A corretora recusou a ordem: o ativo está suspenso neste instante.

    Acontece com ativo que aparece aberto no schedule e devolve velas
    normalmente, mas está com `is_suspended` ligado. Não adianta repetir:
    é preciso escolher outro par.
    """


@dataclass
class AccountSnapshot:
    mode: str = "PRACTICE"
    balance: float = 0.0
    currency: str = "USD"
    account_type: str = "UNKNOWN"
    balance_id: Any = None
    server_ts: float = 0.0
    connected: bool = False
    reconnects: int = 0
    warnings: list[str] = field(default_factory=list)

    @property
    def clock(self) -> str:
        if not self.server_ts:
            return "--:--:--"
        dt = datetime.fromtimestamp(self.server_ts, tz=timezone.utc)
        return dt.strftime("%H:%M:%S") + " UTC"

    @property
    def sync_offset(self) -> float:
        """Diferença entre relógio do servidor e do aparelho, em segundos."""
        if not self.server_ts:
            return 0.0
        return self.server_ts - time.time()


class Broker:
    def __init__(self, log) -> None:
        self.log = log
        self.api: Any = None
        self.snap = AccountSnapshot()
        self._email = ""
        self._password = ""

    # ─────────────────────────────────────────────────────────────
    #  Login
    # ─────────────────────────────────────────────────────────────
    def login(self, email: str, password: str, mode: str) -> AccountSnapshot:
        from iqoptionapi.stable_api import IQ_Option

        self._email, self._password = email, password
        self.snap.mode = mode.upper()

        ui.info("conectando à IQ Option...")
        self.api = IQ_Option(email, password)
        ok, reason = self._connect_with_retry()

        if not ok:
            if reason == "2FA":
                raise ConnectionLost("a conta exige código 2FA por SMS — não suportado")
            raise ConnectionLost(f"falha no login: {reason}")

        # trava: só seleciona a conta pedida, e valida o que a plataforma devolve
        self.api.change_balance(self.snap.mode)
        self._validate_mode()

        self.snap.connected = True
        self.refresh()
        ui.success(f"conectado · conta {self.snap.account_type}")
        return self.snap

    def _connect_with_retry(self) -> tuple[bool, Any]:
        delay = BASE_DELAY
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                ok, reason = self.api.connect()
                if ok:
                    return True, None
                if reason == "2FA":
                    return False, "2FA"
                # credencial errada não melhora com retry
                if isinstance(reason, str) and "invalid" in reason.lower():
                    return False, reason
            except Exception as exc:
                self.log.warning("tentativa %d falhou: %s", attempt, exc)

            if attempt < MAX_RETRIES:
                ui.warn(f"tentativa {attempt}/{MAX_RETRIES} falhou · retomando em {delay:.0f}s")
                time.sleep(delay)
                delay = min(delay * 1.8, MAX_DELAY)
        return False, "sem conexão após várias tentativas"

    def _validate_mode(self) -> None:
        """Confere na plataforma em que conta estamos de fato."""
        bid = self.api.get_balance_id()
        if bid is None:
            raise AccountBlocked(
                "a conta não expôs saldo PRACTICE — a biblioteca teria operado "
                "em modo indefinido. Abortando."
            )
        try:
            tipo = self.api.get_balance_mode()
        except Exception:
            tipo = None
        if tipo is None:
            raise AccountBlocked("tipo de conta indeterminado — falha fechada")
        self.snap.account_type = tipo.upper()
        self.snap.balance_id = bid

        if self.snap.mode == "PRACTICE" and self.snap.account_type != "PRACTICE":
            raise AccountBlocked(
                f"pedi DEMO mas a plataforma está em {self.snap.account_type}. "
                "Abortando por segurança."
            )

    # ─────────────────────────────────────────────────────────────
    #  Dados da conta
    # ─────────────────────────────────────────────────────────────
    def refresh(self) -> AccountSnapshot:
        try:
            self.snap.balance = float(self.api.get_balance() or 0.0)
            try:
                self.snap.currency = self.api.get_currency() or "USD"
            except Exception:
                pass
            self.snap.server_ts = float(self.api.get_server_timestamp())
            self.snap.connected = True
        except Exception as exc:
            self.log.warning("falha ao atualizar conta: %s", exc)
            self.snap.connected = False
        return self.snap

    def server_time(self) -> float:
        """Relógio da corretora.

        Envolvido em deadline como as velas: com o socket morto a biblioteca
        pode ficar esperando para sempre, e o laço do robô dormiria sem nunca
        emitir o aviso de reconexão. Com prazo, a queda vira exceção tratável.
        """
        def _ler():
            with _deadline(TIMEOUT_CHAMADA):
                return self.api.get_server_timestamp()

        return float(self._com_reconexao(_ler))

    def balance(self) -> float:
        def _ler():
            with _deadline(TIMEOUT_CHAMADA):
                return self.api.get_balance() or 0.0

        return float(self._com_reconexao(_ler))

    # ─────────────────────────────────────────────────────────────
    #  Mercado
    # ─────────────────────────────────────────────────────────────
    def candles(self, asset: str, timeframe: int, count: int) -> list[dict]:
        """Velas históricas.

        Duas armadilhas da biblioteca tratadas aqui:
          1. get_candles() engole KeyError e entra em laço infinito chamando
             connect() para sempre quando o ativo não está em OP_code.ACTIVES.
             Conferimos a presença antes de chamar.
          2. get_candles() espera a resposta num while sem prazo. Envolvemos
             num deadline para que a queda de rede vire exceção tratável.
        """
        from iqoptionapi import constants as OP_code

        if asset not in OP_code.ACTIVES:
            raise KeyError(
                f"ativo '{asset}' não está no mapa de instrumentos da biblioteca; "
                "chame Catalog.sync() antes de pedir velas"
            )

        def _ler():
            with _deadline(TIMEOUT_CHAMADA):
                # endtime=None faz a biblioteca esperar para sempre por alguns
                # ativos. Com um instante explícito a resposta chega em ~0,2 s.
                return self.api.get_candles(asset, timeframe, count, time.time()) or []

        return self._com_reconexao(_ler)

    def payouts(self) -> dict:
        return self._com_reconexao(lambda: self.api.get_all_profit() or {})

    def catalog_raw(self) -> dict:
        return self._com_reconexao(lambda: self.api.get_all_init() or {})

    # ─────────────────────────────────────────────────────────────
    #  Execução
    # ─────────────────────────────────────────────────────────────
    def buy(self, stake: float, asset: str, direction: str, expiry_min: int = 1):
        """Envia ordem. A IQ Option trunca frações: arredondamos antes."""
        inteiro = int(round(stake))
        if inteiro < 1:
            raise ValueError(f"stake {stake:.2f} abaixo do mínimo de 1.00")
        self.log.info("ordem %s %s stake=%d exp=%dmin",
                      direction.upper(), asset, inteiro, expiry_min)

        def _enviar():
            return self.api.buy(inteiro, asset, direction, expiry_min)

        return self._com_reconexao(_enviar)

    def result(self, order_id, on_tick=None, limite: float = 150.0) -> tuple[str, float]:
        """Espera e interpreta o resultado de uma ordem.

        Não usamos check_win() nem check_win_v2/v3 da biblioteca porque as três
        bloqueiam num while True sem prazo: se a rede cai no meio, o robô fica
        travado para sempre e não há como animar o relógio da corretora.

        Também não usamos get_betinfo() como alternativa: ela chama connect()
        por dentro quando demora, derrubando a sessão no meio da espera.

        Aqui a espera é nossa: devolve ('win'|'loose'|'equal', lucro_liquido).
        `on_tick` é chamado a cada volta para redesenhar o relógio.
        """
        inicio = time.time()
        tentativas = 0

        while time.time() - inicio < limite:
            if on_tick is not None:
                try:
                    on_tick()
                except Exception:
                    pass

            try:
                pedido = self.api.get_async_order(order_id) or {}
                fechado = pedido.get("option-closed") or {}
            except Exception:
                fechado = {}

            if fechado:
                msg = fechado.get("msg") or {}
                if tentativas == 0:
                    self.log.info("option-closed bruto: %s", msg)
                return self._interpretar(msg, order_id)

            tentativas += 1
            time.sleep(0.5)

        raise ConnectionLost(
            f"resultado da ordem {order_id} não chegou em {limite:.0f}s"
        )

    @staticmethod
    def _interpretar(msg: dict, order_id) -> tuple[str, float]:
        """Traduz a mensagem option-closed em (resultado, lucro líquido).

        A mensagem traz `profit_amount` (total creditado) e `amount` (stake).
        Ganho = creditado − stake. Perda integral = −stake. Empate = 0.
        """
        try:
            stake = float(msg.get("amount") or 0.0)
            creditado = float(msg.get("profit_amount") or 0.0)
        except (TypeError, ValueError):
            stake, creditado = 0.0, 0.0

        if stake > 0:
            return Broker._classificar(creditado - stake, stake)

        # sem valores numéricos, resta confiar no rótulo textual
        bruto = str(msg.get("status") or msg.get("win") or "").lower()
        if bruto in ("win", "loose", "lose", "equal", "tie"):
            resultado = {"lose": "loose", "tie": "equal"}.get(bruto, bruto)
            return resultado, 0.0
        raise ConnectionLost(f"resultado ilegível para a ordem {order_id}: {msg!r}")

    @staticmethod
    def _classificar(liquido: float, stake: float) -> tuple[str, float]:
        if stake <= 0:
            return "equal", 0.0
        relativo = liquido / stake
        if relativo > 0.001:
            return "win", round(liquido, 2)
        if abs(relativo) <= 0.001:
            return "equal", 0.0
        return "loose", round(liquido, 2)

    # ─────────────────────────────────────────────────────────────
    #  Reconexão
    # ─────────────────────────────────────────────────────────────
    def _com_reconexao(self, chamada, *args, **kwargs):
        """Executa `chamada`; se a rede cair, reconecta e repete UMA vez.

        Antes isto era um @contextmanager que dava yield duas vezes. Isso é
        inválido em Python: ao relançar a exceção do corpo, o contextlib
        levanta "generator didn't stop after throw()" e o robô cai. Um helper
        de retry explícito faz o mesmo sem esse problema.
        """
        try:
            return chamada(*args, **kwargs)
        except Exception as exc:
            if not self._looks_like_network(exc):
                raise
            self.log.warning("conexão caiu (%s) — reconectando", exc)
            ui.newline_status()
            ui.warn("conexão caiu · reconectando")
            self._reconnect()
            return chamada(*args, **kwargs)

    @staticmethod
    def _looks_like_network(exc: Exception) -> bool:
        nome = type(exc).__name__.lower()
        msg = str(exc).lower()
        pistas = ("timeout", "connection", "socket", "websocket",
                  "reset", "refused", "unreachable", "broken pipe", "timed out")
        return any(p in nome or p in msg for p in pistas)

    def _reconnect(self) -> None:
        delay = BASE_DELAY
        for tentativa in range(1, MAX_RETRIES + 1):
            ui.warn(f"reconectando · tentativa {tentativa}/{MAX_RETRIES}")
            try:
                self.api = type(self.api)(self._email, self._password)
                ok, reason = self.api.connect()
                if ok:
                    self.api.change_balance(self.snap.mode)
                    self._validate_mode()
                    self.snap.reconnects += 1
                    self.refresh()
                    ui.success(f"reconectado · {self.snap.clock}")
                    return
                self.log.warning("reconexão recusada: %s", reason)
            except Exception as exc:
                self.log.warning("reconexão falhou: %s", exc)
            time.sleep(delay)
            delay = min(delay * 1.8, MAX_DELAY)
        raise ConnectionLost("não foi possível restabelecer a conexão")

    def disconnect(self) -> None:
        try:
            inner = getattr(self.api, "api", None)
            for nome in ("websocket", "ws"):
                sock = getattr(inner, nome, None)
                if sock is not None and hasattr(sock, "close"):
                    sock.close()
        except Exception:
            pass
        self.snap.connected = False
