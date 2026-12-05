# A estratégia MHI

Documento de referência da regra implementada em [`src/mhi.py`](../src/mhi.py).
Tudo aqui é verificável pelos testes em
[`tests/test_mhi.py`](../tests/test_mhi.py).

---

## 1. Quadrantes

O gráfico de 1 minuto é cortado em **quadrantes de 5 velas**, alinhados à hora
cheia — não a partir do momento em que o robô liga:

```
minuto   00  01  02  03  04 │ 05  06  07  08  09 │ 10 ...
posição   1   2   3   4   5 │  1   2   3   4   5 │  1 ...
         └── quadrante ────┘ └── quadrante ────┘
```

O cálculo:

```python
posicao = (timestamp % 3600) // 60 % 5      # 0..4
inicio  = timestamp - (timestamp % 300)     # começo do quadrante
```

Isso garante que todos os robôs e todos os gráficos concordem sobre onde começa
cada bloco, independentemente de quando o programa foi iniciado.

---

## 2. Análise — igual nas três variantes

Ao chegar na vela de entrada, o robô olha **as 3 últimas velas do quadrante
anterior** (posições 3, 4 e 5) e conta as cores:

- **verde** — `close > open`
- **vermelha** — `close < open`
- **doji** — `close == open`

A direção é a **cor em minoria**:

| Verdes | Vermelhas | Direção |
|---|---|---|
| 2 | 1 | **PUT** (minoria vermelha) |
| 1 | 2 | **CALL** (minoria verde) |
| 0 | 3 | **CALL** |
| 3 | 0 | **PUT** |
| qualquer | doji presente | **sem sinal** |

Doji em qualquer das três velas invalida a análise — não é "empate", é
indefinição, e a regra manda ficar de fora.

---

## 3. Entrada — é aqui que MHI1, MHI2 e MHI3 se diferenciam

A direção é a mesma. O que muda é **em qual vela do quadrante atual** se entra:

| Variante | Entrada | Gale 1 | Gale 2 | Gale 3 |
|---|---|---|---|---|
| **MHI1** | vela 1 | vela 2 | vela 3 | vela 4 |
| **MHI2** | vela 2 | vela 3 | vela 4 | vela 5 |
| **MHI3** | vela 3 | vela 4 | vela 5 | **vela 6** |

> **Correção importante.** Uma versão anterior deste projeto tratava MHI1/2/3
> como *profundidade de martingale*. Estava errado. MHI1 significa **entrar na
> primeira vela**, MHI2 na segunda, MHI3 na terceira. A documentação da
> comunidade é explícita nesse ponto.

### O caso da MHI3

Com 3 gales, a MHI3 ocupa as velas 3, 4, 5 e **6**. A vela 6 é a primeira do
quadrante seguinte.

**Decisão registrada do operador: o ciclo atravessa a fronteira e mantém a
direção original.** O quadrante seguinte não é reanalisado no meio do ciclo —
gale é recuperação, não nova leitura de mercado.

Consequência prática: o robô nunca perde um ciclo por causa disso. Na MHI1 o
ciclo termina na vela 4; na MHI2 na 5; na MHI3 na 6 (posição 1 do quadrante
seguinte). Em nenhum caso a próxima entrada é perdida.

---

## 4. Execução

- A ordem é enviada **no primeiro segundo da vela** (tolerância de 3 s).
  Entrar atrasado desloca o instante de expiração e contamina o resultado.
- Expiração de **1 minuto**.
- O relógio usado é o **do servidor da corretora**, nunca o do celular. No
  Termux o relógio do aparelho costuma estar alguns segundos fora, e a MHI
  depende de acertar a virada da vela.

---

## 5. Gales — 3, fixos

A documentação da comunidade recomenda "até 2 martingales". Este robô usa
**3 gales em todas as variantes**, por decisão do operador.

O stake de cada gale é o que **recupera tudo o que já foi perdido no ciclo e
ainda lucra a aposta base**:

```
stake_do_gale = (perdido_acumulado + base) / payout
```

Com base 1,00 e payout 87%:

| Passo | Teórico | Enviado* | Acumulado |
|---|---|---|---|
| base | 1,00 | **1** | 1 |
| gale 1 | 2,30 | **2** | 3 |
| gale 2 | 4,95 | **5** | 8 |
| gale 3 | 10,63 | **11** | **19** |

\* A IQ Option só aceita stake inteiro. O robô arredonda para o inteiro mais
próximo e, se isso deixasse o gale sem cobrir a perda, sobe um. Os stakes
enviados são sempre os menores que mantêm a escada solvente.

---

## 6. O que isso custa

Um ciclo completo expõe **19× a aposta inicial**. Com acerto de 50,75%:

| Evento | Probabilidade |
|---|---|
| perder 1 seguida | 49,25% |
| perder 2 seguidas | 24,26% |
| perder 3 seguidas | 11,95% |
| **perder as 4 (zera a escada)** | **5,88%** |

Ou seja: **aproximadamente 1 ciclo em cada 17 perde a escada inteira**, e cada
escada perdida custa 19 apostas base.

Com saldo de 74,23 e base 1,00, um ciclo expõe 25,6% da conta. Duas escadas
perdidas seguidas cortam a conta pela metade.

---

## 7. A conta que não fecha

A MHI foi medida em **41.602 sinais** e acertou **50,75%**.

Com payout de 87%, o ponto de equilíbrio é:

```
breakeven = 1 / (1 + 0,87) = 53,48%
```

Expectativa por operação:

```
0,5075 × 0,87 − 0,4925 × 1,00 = −5,10%
```

**Martingale não corrige isso.** Ele transforma muitas perdas pequenas em
poucas perdas enormes — a expectativa continua negativa, e a variância explode.

O robô executa a estratégia com fidelidade e mostra esse número ao operador em
toda sessão. A decisão de operar é de quem opera.

---

## 8. Fontes

- Material de catalogação "MHI 1, 2 e 3" (catalogadores da comunidade)
- Script *Catalogador Binarias Padron MHI* (TradingView)
- `iago-silva/bot-iqoption-mhi` — implementação comunitária
- Medição própria: 41.602 sinais, 8 pares, projeto `iqoption-demo-bot`
