# Catalogação — qual MHI está funcionando no par

## O que é "catalogar"

Na comunidade de opções binárias, **catalogar** significa olhar o histórico
recente de um par, rodar o padrão sobre ele e contar quantos ciclos deram
certo. É diferente de escolher o par pelo payout: o payout diz quanto você
ganha se acertar; a catalogação tenta dizer **se o padrão está acertando
naquele par, naquele momento**.

Os catalogadores comerciais (Catalogador.com.br, OBPlus, Conversor de Sinais)
fazem exatamente isso e publicam resultados no formato:

> "MHI 3 Minoria em USDJPY-OTC, M1. Em quase 3 horas de backtest: 58% sem
> gale, 90% com 1 gale, 97% com 2 gales."

---

## Como o robô cataloga

Para cada par, o robô baixa o histórico de velas M1 e percorre os quadrantes
de trás para frente. Em cada quadrante:

1. pega as **3 últimas velas do quadrante anterior**;
2. aplica a regra MHI — minoria define a direção, doji invalida;
3. simula o **ciclo inteiro** de cada variante (MHI1, MHI2, MHI3): entrada na
   vela da variante e, se perder, os 2 gales nas velas seguintes;
4. anota se venceu de primeira, no gale 1, 2, 3, ou se perdeu.

Só velas **fechadas** entram na conta — não há vazamento de futuro.

A janela padrão é de **12 quadrantes** (1 hora de M1), que é o que aparece na
tela de catálogo.

### A tela

```
 1  ·  XAGUSD-OTC   MHI3   PAYOUT 87%   11/12 ciclos · direto 58%  · dentro do acaso
```

- **MHI3** — a variante com melhor desempenho naquele par
- **11/12 ciclos** — ciclos vencedores contando os 2 gales
- **direto 58%** — ciclos vencidos já na entrada, sem gale
- **dentro do acaso** — a taxa não é distinguível de sorte (ver abaixo)

---

## O teste nulo — leia antes de confiar

Esta é a parte que nenhum catalogador comercial coloca na página de vendas.

Rodei a catalogação sobre **400 pares de mercado puramente aleatório** — velas
geradas por sorteio, sem vantagem nenhuma, coin flip de verdade. O resultado:

| Métrica | Sorte pura produz |
|---|---|
| Ciclos vencedores (com 2 gales) — média | **93%** |
| Ciclos vencedores — mediana | **92%** |
| Vitórias diretas — média | **57%** |
| Pares que mostram "100% dos ciclos" | **43%** |

Ou seja: **numa janela de 12 quadrantes, 100% de ciclos vencedores é o
resultado mais comum — mesmo sem vantagem alguma.**

### Por que o número engana

Duas razões somadas:

1. **O teto satura.** Com 2 gales você tem 3 chances de acertar. Se cada uma
   fosse um cara-ou-coroa independente, a chance de perder as três seria
   12,5% — então ~88% dos ciclos venceriam por construção. O indicador tem
   pouca faixa útil, e a maioria dos pares parece boa.

2. **Escolher a melhor de 3 variantes é overfitting.** As três variantes usam
   a mesma direção e velas vizinhas, então são altamente correlacionadas.
   Pegar a de maior taxa numa amostra de 12 é, na prática, pegar a que teve
   mais sorte. Por isso a "melhor" variante chega a 8 vitórias diretas em 12
   num mercado que é literalmente aleatório.

### O que ainda discrimina

Só a **taxa direta** tem folga para variar. A referência de 57% é o que a
sorte entrega na melhor das 3 variantes. Para bater o acaso com 95% de
confiança em 12 quadrantes, seria preciso algo em torno de **78% de vitórias
diretas** — bem longe dos 57% que aparecem naturalmente.

O robô marca cada par como `dentro do acaso` ou não, usando exatamente esse
teste (escore z das vitórias diretas contra 50%).

---

## O que fazer com isso

**A catalogação de 12 quadrantes não serve para escolher par.** Ela mostra o
que aconteceu na última hora, e a última hora de um par aleatório se parece
muito com a última hora de um par bom.

Se quiser um sinal que tenha alguma chance de ser real:

- **Aumente a janela.** 60 quadrantes (5h) reduz o ruído pela metade; ainda é
  backtest, mas pelo menos não é ruído puro.
- **Exija a taxa direta, não a de ciclos.** A de ciclos satura e não ordena
  nada.
- **Valide fora da amostra.** Catalogar e testar na mesma janela não prova
  nada — é decorar a prova e se dar nota. Rode a escolha num dia e verifique
  no dia seguinte.

O robô implementa a catalogação como pedida e mostra o aviso quando nenhum par
bate o acaso. A decisão de operar continua sendo de quem opera.

---

## Nota de honestidade

Isto não é um defeito de implementação. É o que 12 amostras permitem concluir,
e o teste nulo foi rodado para medir exatamente isso. Um catalogador que
mostrasse 92% e não avisasse que a sorte produz 93% estaria enganando o
usuário — mesmo que a conta esteja certa.
