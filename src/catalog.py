"""
Catalogação automática de pares.

Percorre o catálogo da plataforma, descarta o que não serve e ordena os
melhores ativos por payout. Devolve os 10 primeiros para escolha.

Por que não usar get_all_open_time(): essa chamada é conhecidamente pesada,
bloqueia por mais de 3 minutos e estoura thread nos ativos digitais. Ela
quebraria o robô no Termux. Usamos get_all_profit() + get_all_init(), que
respondem em ~1,5 s no total.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

PREFIXO = re.compile(r"^(front|back)\.", re.IGNORECASE)


def _limpar(nome: str) -> str:
    return PREFIXO.sub("", nome or "").strip()


@dataclass
class Ativo:
    nome: str
    payout: float
    tipo: str          # "turbo" | "binary"
    ativo_id: int
    eh_real: bool      # opera sobre preço real (-op) ou é sintético (-OTC)
    janelas: list[tuple[int, int]] = field(default_factory=list)
    habilitado: bool = True
    suspenso: bool = False

    @property
    def rotulo(self) -> str:
        marca = "OTC" if not self.eh_real else "REAL"
        return f"{self.nome}  {self.payout * 100:.0f}%  ({marca})"

    def aberto_em(self, ts: float) -> bool:
        """O mercado deste ativo está aberto no instante `ts`?

        A plataforma publica um `schedule` com as janelas [início, fim] de
        negociação. Isso é resolvido localmente: nenhuma chamada de rede.
        Importa porque ativo fechado NÃO devolve vela — a chamada fica
        pendurada até estourar o tempo, e o robô parece travado.
        """
        return any(inicio <= ts <= fim for inicio, fim in self.janelas)

    def operavel_em(self, ts: float) -> bool:
        """Dá para abrir ordem neste ativo agora?

        Três condições, e as três importam:
          - `enabled`      → a plataforma liberou o ativo;
          - `is_suspended` → não está suspenso neste instante;
          - `schedule`     → o mercado está aberto.

        Ativo só com o schedule aberto mas suspenso responde a pedido de velas
        e RECUSA a ordem com "active is suspended". Foi assim que descobrimos
        isto, ao vivo.
        """
        return self.habilitado and not self.suspenso and self.aberto_em(ts)


class Catalog:
    def __init__(self) -> None:
        self.ativos: list[Ativo] = []
        self._por_nome: dict[str, Ativo] = {}

    # ─────────────────────────────────────────────────────────────
    def sync(self, broker) -> int:
        """Lê o catálogo da API e injeta os IDs na biblioteca.

        A iqoptionapi resolve get_candles()/buy() por um dicionário ESTÁTICO
        de nomes. Os ativos "-op" (forex real como binária) não existem nele,
        então get_candles devolveria 0 velas. Injetamos os IDs à força.
        """
        from iqoptionapi import constants as OP_code

        init = broker.catalog_raw()
        result = (init or {}).get("result") or {}
        vistos: dict[str, Ativo] = {}

        for tipo in ("turbo", "binary"):
            bloco = (result.get(tipo) or {})
            actives = bloco.get("actives") or {}
            for raw_id, info in actives.items():
                nome = _limpar(info.get("name", ""))
                if not nome:
                    continue
                try:
                    aid = int(info.get("id", raw_id))
                except (TypeError, ValueError):
                    continue

                comissao = ((info.get("option") or {}).get("profit") or {}).get("commission")
                if comissao is None:
                    continue
                payout = round(1 - comissao / 100.0, 4)

                # guarda o melhor payout entre turbo e binary
                janelas = []
                for janela in (info.get("schedule") or []):
                    try:
                        janelas.append((int(janela[0]), int(janela[1])))
                    except (TypeError, ValueError, IndexError):
                        continue

                anterior = vistos.get(nome)
                if anterior is None or payout > anterior.payout:
                    vistos[nome] = Ativo(
                        nome=nome,
                        payout=payout,
                        tipo=tipo,
                        ativo_id=aid,
                        eh_real=not nome.upper().endswith("-OTC"),
                        janelas=janelas,
                        habilitado=bool(info.get("enabled", True)),
                        suspenso=bool(info.get("is_suspended", False)),
                    )
                if nome not in OP_code.ACTIVES:
                    OP_code.ACTIVES[nome] = aid

        self.ativos = sorted(vistos.values(), key=lambda a: -a.payout)
        self._por_nome = vistos
        return len(self.ativos)

    # ─────────────────────────────────────────────────────────────
    def abertos_agora(self, agora: float) -> list[Ativo]:
        """Ativos realmente operáveis no instante `agora`.

        Resolvido pelo `schedule`, `enabled` e `is_suspended` publicados pela
        plataforma — sem nenhuma chamada de rede. Um sábado devolve só OTC;
        numa terça devolve forex real, índices etc.
        """
        return [a for a in self.ativos if a.operavel_em(agora)]

    # ─────────────────────────────────────────────────────────────
    def top(self, n: int = 10, apenas_reais: bool = False,
            payout_minimo: float = 0.0) -> list[Ativo]:
        saida = [a for a in self.ativos if a.payout >= payout_minimo]
        if apenas_reais:
            saida = [a for a in saida if a.eh_real]
        return saida[:n]

    def get(self, nome: str) -> Ativo | None:
        return self._por_nome.get(nome)

    def payout(self, nome: str) -> float:
        a = self._por_nome.get(nome)
        return a.payout if a else 0.0

    @property
    def total(self) -> int:
        return len(self.ativos)
