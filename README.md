# ⚜ IQ Option Trading Termux

Robô de opções binárias com a estratégia **MHI (MHI1 · MHI2 · MHI3)**, escrito
em Python puro para rodar no **Termux** (Android), com interface clássica de
cores quentes no terminal.

> ⚠️ **Leia antes de usar.** A estratégia implementada foi medida em 41.602
> sinais e acerta **50,75%**. Com o payout máximo praticado (87–92%), seria
> preciso acertar **mais de 53%** só para empatar. O robô executa a estratégia
> corretamente; a estratégia é que não tem vantagem estatística. Ver
> [a conta que importa](#-a-conta-que-importa).

---

## 📦 O que ele faz

| Etapa | Comportamento |
|---|---|
| 1 | Pede **e-mail** e **senha** (nunca gravados em disco) |
| 2 | Pergunta a conta: **1 · Demo** ou **2 · Real** (com barreira de confirmação) |
| 3 | Mostra **nome do robô**, **saldo** e **PnL de hoje** |
| 4 | **Cataloga** os pares e lista os **10 melhores**, com o **MHI que está funcionando** em cada um |
| 5 | Pergunta **Meta de lucro (TP)** e **Meta de perda (SL)**; sugere a variante e você confirma |
| 6 | Opera **automaticamente**, mostrando o **relógio da corretora** em tempo real |
| 7 | **Reconecta sozinho** quando a internet cai |

Os **gales são fixos em 2**, cada um valendo **2,2× o anterior** — e não
o dobro. Não são configuráveis.

---

## 🎯 A estratégia MHI

O gráfico de 1 minuto é dividido em **quadrantes de 5 velas**, alinhados à hora:

```
:00 :01 :02 :03 :04  │  :05 :06 :07 :08 :09  │  :10 :11 ...
└──── quadrante ────┘  └──── quadrante ────┘
```

1. Olha as **3 últimas velas do quadrante anterior**.
2. Conta verdes e vermelhas.
3. A cor em **minoria** define a direção (2 verdes + 1 vermelha → **PUT**).
4. **Doji invalida** o sinal; o quadrante é ignorado.

A entrada é o que diferencia as variantes:

| Variante | Entrada | Gales |
|---|---|---|
| **MHI1** | 1ª vela do quadrante atual | velas 2 e 3 |
| **MHI2** | 2ª vela do quadrante atual | velas 3 e 4 |
| **MHI3** | 3ª vela do quadrante atual | velas 4 e 5 |

Com 2 gales o ciclo inteiro cabe dentro do quadrante, em todas as variantes.
Detalhes em [`docs/estrategia-mhi.md`](docs/estrategia-mhi.md).

---

## 📲 Instalação no Termux

```bash
pkg update && pkg upgrade -y
pkg install python git -y

git clone https://github.com/melven-codezx/IQ-Option-Trading-Termux.git
cd IQ-Option-Trading-Termux

# a iqoptionapi do PyPI está quebrada (v0.5, de 2016). Instale pelo ZIP,
# sem dependências, para não puxar o pylint que o setup.py declara à toa:
pip install --no-deps https://github.com/Lu-Yi-Hsun/iqoptionapi/archive/refs/heads/master.zip
pip install requests "websocket-client==0.56"
```

> Não use `pip install iqoptionapi`. A versão do PyPI não tem `stable_api` e o
> robô não inicia.

Guia completo — wakelock, tmux, otimização de bateria e solução de problemas:
**[`docs/termux.md`](docs/termux.md)**.

## ▶️ Uso

```bash
termux-wake-lock         # evita que o Android mate o processo
python main.py           # conecta à IQ Option
python main.py --sim     # emulação offline, sem credenciais (só estudo)
```

O que o robô pergunta: **e-mail**, **senha**, conta (**1** Demo / **2** Real),
par (**1** a **10**), **valor da entrada**, **TP**, **SL**, variante
(**1** MHI1 / **2** MHI2 / **3** MHI3) e `INICIAR`. Ctrl+C encerra.

---

## 🃏 O cartão por entrada

Cada entrada ganha um retângulo próprio, com o título **acima** da caixa. O
gale não repete o cartão do ciclo: ganha o seu, com título `GALE n · CICLO m`.

```
  ◆ CICLO 2
  ┌──────────────────────────────────────────────────────────┐
  │                                                          │
  │  ◷  ENTRADA 20:55:00   EXPIRA 20:56:00          VELA 1/5 │
  │  ◈  PAR        EURUSD-OTC     PAYOUT 87%                 │
  │  ▸  DIREÇÃO    CALL ▲                                    │
  │  ✦  ANÁLISE    minoria VERDE  (1v × 2r)                  │
  │                quadrante 20:50–20:54  ·  MHI 1           │
  ├──────────────────────────────────────────────────────────┤
  │  ●  STAKE      1,00           GALE   —                   │
  │  ●  PnL ACTUAL +0,87          SALDO  91,66               │
  ├──────────────────────────────────────────────────────────┤
  │  ✕  RESULTADO  LOSS   -1,00                              │
  │     próxima: GALE 1 · stake 3,00                         │
  └──────────────────────────────────────────────────────────┘
```

**Como o resultado entra sem reimprimir o cartão.** No instante da entrada o
resultado ainda não existe, então a caixa nasce **aberta** — sem a borda de
baixo. A última linha do retângulo conta os segundos que faltam para expirar e
é reescrita no mesmo lugar. Quando a corretora fecha a ordem, essa linha é
trocada pela divisória e o resultado é escrito dentro da caixa. O cartão inteiro
ocupa 13 linhas, a mesma coisa que ocupava antes sem o resultado.

| Campo | De onde vem |
|---|---|
| `ENTRADA` / `EXPIRA` | relógio do **servidor** · entrada + tempo de expiração |
| `VELA n/5` | posição da vela dentro do quadrante |
| `PAR` / `PAYOUT` | catalogação do par escolhido |
| `DIREÇÃO` | cor em minoria nas 3 últimas velas (CALL verde / PUT laranja) |
| `ANÁLISE` | contagem de velas verdes × vermelhas e o quadrante analisado |
| `RECUPERAR` | no gale: quanto foi perdido e o multiplicador ×2,2 |
| `STAKE` | escada `1 → 3 → 5` (base × 2,2ⁿ, arredondado para cima) |
| `PnL ACTUAL` / `SALDO` | resultado do dia e saldo, já com as entradas do ciclo |

Se o terminal tiver menos de 62 colunas a caixa quebra de linha — o robô avisa
na inicialização. Em celular na vertical, reduza a fonte do Termux.

---

## 🔎 Catalogação — qual MHI está funcionando

O catálogo não lista pares por payout. Para cada par, ele roda o padrão sobre
o histórico recente e conta quantos ciclos cada variante venceu:

```
 1  ·  XAGUSD-OTC   MHI3   PAYOUT 87%   11/12 ciclos · direto 58%  · dentro do acaso
 2  ·  IOTAUSD-OTC  MHI2   PAYOUT 86%   12/12 ciclos · direto 67%  · dentro do acaso
```

### ⚠️ Aviso que os catalogadores comerciais não dão

Rodei a catalogação sobre **400 pares de mercado aleatório** — sem vantagem
nenhuma. O resultado:

| Métrica | Sorte pura produz |
|---|---|
| Ciclos vencedores (2 gales) | média **93%** · mediana **92%** |
| Vitórias diretas | média **57%** |
| Pares exibindo "100% dos ciclos" | **43%** |

Numa janela de 12 quadrantes, **100% de acerto é o resultado mais comum mesmo
em mercado aleatório**: com 2 gales o teto satura em ~88%, e escolher a melhor
de 3 variantes correlacionadas é overfitting.

O robô marca cada par como `dentro do acaso` justamente para você não operar
em cima de ruído. Detalhes, e o que fazer para ter um sinal mais confiável, em
[`docs/catalogacao.md`](docs/catalogacao.md).

---

## 🧮 A conta que importa

Cada gale é **2,2× o anterior**. Com base 1,00 e payout de 87%:

| Entrada | Teórico | Enviado | Acumulado |
|---|---|---|---|
| base | 1,00 | **1** | 1 |
| gale 1 | 2,20 | **3** | 4 |
| gale 2 | 4,84 | **5** | **9** |

Um ciclo completo expõe **9× a aposta inicial**. Com acerto de 50,75%, a
chance de **3 perdas seguidas** é **11,95%** — cerca de **1 ciclo em 8 perde a
escada inteira**.

> **Ordem importa.** O stake é arredondado **para cima**: transformar 2,20 em 2
> seria justamente a multiplicação por 2 que foi descartada. O efeito colateral
> é que com base 1,00 o gale 1 vira 3 (50% acima do teórico) e a margem do
> ciclo cai para **+0,35**. Com base 2,00 a escada é 2 → 5 → 10 e a margem sobe
> para **+1,70**. O robô mostra essa margem antes de começar.

A expectativa por operação é **−5,10%**:

```
50,75% × 0,87 − 49,25% × 1,00 = −5,10%
```

Martingale **não muda esse número** — só redistribui as perdas no tempo.

---

## 🔐 Segurança

- **Nenhuma credencial é gravada.** E-mail e senha existem apenas em memória,
  durante a execução.
- **Nenhum dado de sessão vai para o git.** `.gitignore` bloqueia `.env`,
  `logs/`, `data/`, extratos e relatórios.
- O único arquivo local gerado é `~/.iq_option_termux/`, com o **saldo de
  abertura do dia** (para o cálculo do *PnL hoje*) e o log rotativo. Fica fora
  do repositório.
- O log **mascara senhas** por filtro.
- **Conta real** só é acessível mediante digitação da palavra `CONFIRMO`, após
  a tela de risco.

---

## 🗂 Estrutura

```
main.py              fluxo: login → conta → catálogo → configuração → operação
src/ui.py            interface: paleta quente, caixas, status dinâmico
src/mhi.py           regra MHI: quadrantes, sinal, escada de gales
src/engine.py        laço autônomo, relógio da corretora, resiliência
src/broker.py        IQ Option: login, reconexão, velas, ordens, resultado
src/catalog.py       catálogo de pares e filtro de mercado aberto
src/catalogacao.py   backtest do padrão por par: qual MHI está funcionando
src/risk.py          TP, SL, limite de ciclos, drawdown
src/dia.py           saldo de abertura do dia (PnL de hoje)
src/logger.py        log rotativo com mascaramento de credenciais
src/simulator.py     emulação offline (estudo, não é validação)
tests/               70 testes: regra MHI, motor, risco, escada
docs/                estratégia, catalogação, guia do Termux, teste ao vivo
```

---

## 🧪 Testes

```bash
python -m pytest tests/ -q
```

Cobrem a regra MHI (minoria, doji, entrada por variante, gales atravessando o
quadrante), a escada de recuperação com stakes inteiros, a catalogação
(simulação de ciclo, empates, ausência de vazamento de futuro), as travas de
risco e a reconexão do broker.

---

## ⚖️ Aviso

Opções binárias são um produto de **risco elevado** e expectativa matemática
negativa na maioria das configurações. Este projeto é um exercício de
engenharia de software — não é recomendação de investimento. Use a conta demo.
