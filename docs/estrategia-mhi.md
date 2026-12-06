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

| Variante | Entrada | Gale 1 | Gale 2 |
|---|---|---|---|
| **MHI1** | vela 1 | vela 2 | vela 3 |
| **MHI2** | vela 2 | vela 3 | vela 4 |
| **MHI3** | vela 3 | vela 4 | vela 5 |

> **Correção importante.** Uma versão anterior deste projeto tratava MHI1/2/3
> como *profundidade de martingale*. Estava errado. MHI1 significa **entrar na
> primeira vela**, MHI2 na segunda, MHI3 na terceira. A documentação da
> comunidade é explícita nesse ponto.

### O caso da MHI3

Com 2 gales, a MHI3 ocupa as velas 3, 4 e 5 — **cabe inteira dentro do
quadrante**. Nenhuma variante atravessa mais para o quadrante seguinte, então
o ciclo nunca deixa uma entrada pendente nem interfere na análise seguinte.

> **Histórico da decisão.** Com 3 gales a MHI3 precisaria de uma 4ª entrada já
> no quadrante seguinte (vela 6). A decisão na época foi deixar o ciclo
> atravessar, mantendo a direção. Com a redução para 2 gales essa situação
> deixou de existir.

---

## 4. Execução

- A ordem é enviada **no primeiro segundo da vela** (tolerância de 3 s).
  Entrar atrasado desloca o instante de expiração e contamina o resultado.
- Expiração de **1 minuto**.
- O relógio usado é o **do servidor da corretora**, nunca o do celular. No
  Termux o relógio do aparelho costuma estar alguns segundos fora, e a MHI
  depende de acertar a virada da vela.

---

## 5. Gales — 2 fixos, multiplicador 2,2

**Dois gales em todas as variantes**, por decisão do operador. Cada gale vale
**2,2× o anterior** — e não o dobro:

```
stake_do_gale = base × 2,2^n
```

Com base 1,00 e payout 87%:

| Passo | Teórico | Enviado* | Acumulado |
|---|---|---|---|
| base | 1,00 | **1** | 1 |
| gale 1 | 2,20 | **3** | 4 |
| gale 2 | 4,84 | **5** | **9** |

\* A IQ Option só aceita stake inteiro, e o arredondamento é **sempre para
cima**. Arredondar 2,20 para 2 desfaria a regra dos 2,2× — seria exatamente a
multiplicação por 2 que foi descartada.

**Efeito colateral do arredondamento.** Com base 1,00 o gale 1 vira 3 (50%
acima do teórico), o que engorda a perda acumulada e deixa a margem do ciclo em
apenas **+0,35** se o gale 2 vencer. Com base 2,00 a escada é 2 → 5 → 10 e a
margem sobe para **+1,70**. O robô exibe essa margem antes de operar e avisa
quando ela fica negativa — o que acontece com payout abaixo de ~80%.

---

## 6. O que isso custa

Um ciclo completo expõe **9× a aposta inicial**. Com acerto de 50,75%:

| Evento | Probabilidade |
|---|---|
| perder 1 seguida | 49,25% |
| perder 2 seguidas | 24,26% |
| **perder as 3 (zera a escada)** | **11,95%** |

Ou seja: **aproximadamente 1 ciclo em cada 8 perde a escada inteira**, e cada
escada perdida custa 9 apostas base.

Com saldo de 90 e base 1,00, um ciclo expõe 10% da conta.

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
