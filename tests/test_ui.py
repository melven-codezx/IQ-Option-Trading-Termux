"""Testes do cartão por entrada — a geometria precisa fechar sempre."""

from __future__ import annotations

import re

from src import ui


def _limpo(linha: str) -> str:
    return re.sub(r"\033\[[0-9;]*m", "", linha)


def _larg(s: str) -> int:
    return sum(2 if ch in ui._WIDE else 1 for ch in s)


def _cartao(**kw):
    padrao = dict(
        titulo="CICLO 1", cor_titulo=ui.GOLD,
        entrada="20:55:00", expira="20:56:00", vela="1/5",
        ativo="EURUSD-OTC", payout=0.87, direcao="call",
        analise="minoria VERDE  (1v × 2r)",
        nota="quadrante 20:50–20:54  ·  MHI 1",
        stake=1.0, gale="—", pnl=0.87, saldo=91.66,
    )
    padrao.update(kw)
    return ui.EntradaCartao(**padrao)


def _caixa(linhas):
    """Só as linhas da caixa (o título fica acima, sem borda)."""
    return [l for l in linhas if _limpo(l).strip()[:1] in "┌│├└"]


def test_todas_as_linhas_tem_a_mesma_largura():
    linhas = ui.cartao_aberto(_cartao())
    linhas.append(ui.cartao_espera(43))
    linhas += ui.cartao_fechar("loss", -1.0, "próxima: GALE 1 · stake 3,00", ui.EMBER)
    larguras = {_larg(_limpo(l)) for l in _caixa(linhas)}
    assert larguras == {ui.CARTAO_W + 4}      # 2 de recuo + 2 bordas


def test_cartao_aberto_nao_tem_borda_de_baixo():
    linhas = ui.cartao_aberto(_cartao())
    corpo = [_limpo(l).strip() for l in linhas]
    assert corpo[1].startswith("┌")
    assert not any(l.startswith("└") for l in corpo)


def test_fechar_coloca_o_resultado_dentro():
    fecho = ui.cartao_fechar("win", 2.61, "ciclo 1 fechado · +1,61", ui.OLIVE)
    corpo = [_limpo(l).strip() for l in fecho]
    assert corpo[0].startswith("├")
    assert corpo[-1].startswith("└")
    assert any("RESULTADO" in l and "WIN" in l for l in corpo)
    assert any("+2,61" in l for l in corpo)


def test_espera_e_divisoria_ocupam_a_mesma_linha():
    """A linha de espera é sobrescrita pela divisória: largura idêntica."""
    espera = _limpo(ui.cartao_espera(37))
    divisoria = _limpo(ui.cartao_fechar("win", 1.0)[0])
    assert _larg(espera) == _larg(divisoria)
    assert "aguardando" in espera


def test_empate_tem_rotulo_proprio():
    fecho = [_limpo(l) for l in ui.cartao_fechar("equal", 0.0, "stake devolvido", ui.SAND)]
    assert any("EMPATE" in l for l in fecho)


def test_texto_longo_nao_estoura_a_borda():
    cartao = _cartao(analise="x" * 200, nota="y" * 200, ativo="Z" * 80)
    for linha in _caixa(ui.cartao_aberto(cartao)):
        assert _larg(_limpo(linha)) == ui.CARTAO_W + 4


def test_cor_de_direcao():
    call = ui.cartao_aberto(_cartao(direcao="call"))
    put = ui.cartao_aberto(_cartao(direcao="put"))
    assert any("CALL" in l and "▲" in l for l in call)
    assert any("PUT" in l and "▼" in l for l in put)


def test_horario_de_expiracao_aparece():
    linhas = [_limpo(l) for l in ui.cartao_aberto(_cartao())]
    linha = next(l for l in linhas if "ENTRADA" in l)
    assert "20:55:00" in linha and "EXPIRA" in linha and "20:56:00" in linha


def test_moeda_usa_virgula():
    assert ui.moeda(3.0) == "3,00"
    assert ui.moeda_sinal(2.61) == "+2,61"
    assert ui.moeda_sinal(-1.0) == "-1,00"


def test_gale_troca_analise_por_recuperar():
    gale = ui.cartao_aberto(_cartao(
        titulo="GALE 1   ·   CICLO 2", cor_titulo=ui.EMBER,
        analise_rotulo="RECUPERAR", analise="perdido 1,00  ·  ×2,2",
        nota="mesma direção · sem nova análise", stake=3.0, gale="1 de 2"))
    texto = "\n".join(_limpo(l) for l in gale)
    assert "RECUPERAR" in texto and "GALE 1" in texto and "3,00" in texto
