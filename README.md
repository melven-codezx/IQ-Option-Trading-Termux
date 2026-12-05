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
| 4 | **Cataloga** os pares abertos e lista os **10 melhores por payout** |
| 5 | Pergunta **Meta de lucro (TP)**, **Meta de perda (SL)** e a **variante MHI** |
| 6 | Opera **automaticamente**, mostrando o **relógio da corretora** em tempo real |
| 7 | **Reconecta sozinho** quando a internet cai |

Os **gales são fixos em 3** e não são configuráveis — é a definição da
estratégia usada aqui.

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
| **MHI1** | 1ª vela do quadrante atual | velas 2, 3 e 4 |
| **MHI2** | 2ª vela do quadrante atual | velas 3, 4 e 5 |
| **MHI3** | 3ª vela do quadrante atual | velas 4, 5 e **6** |

Na MHI3 o 3º gale cai na 1ª vela do quadrante seguinte: o ciclo **atravessa a
fronteira** e mantém a direção original. Detalhes em
[`docs/estrategia-mhi.md`](docs/estrategia-mhi.md).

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

## 🧮 A conta que importa

Com base 1,00 e payout de 87%, a escada de recuperação é:

| Entrada | Stake | Acumulado |
|---|---|---|
| base | 1 | 1 |
| gale 1 | 2 | 3 |
| gale 2 | 5 | 8 |
| **gale 3** | **11** | **19** |

Um ciclo completo expõe **19× a aposta inicial**. Com acerto de 50,75%, a
chance de **4 perdas seguidas** é **5,88%** — cerca de **1 ciclo em 17 perde a
escada inteira**.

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
src/risk.py          TP, SL, limite de ciclos, drawdown
src/dia.py           saldo de abertura do dia (PnL de hoje)
src/logger.py        log rotativo com mascaramento de credenciais
src/simulator.py     emulação offline (estudo, não é validação)
tests/               70 testes: regra MHI, motor, risco, escada
docs/                estratégia, guia do Termux, notas de teste ao vivo
```

---

## 🧪 Testes

```bash
python -m pytest tests/ -q
```

Cobrem a regra MHI (minoria, doji, entrada por variante, gales atravessando o
quadrante), a escada de recuperação com stakes inteiros e as travas de risco.

---

## ⚖️ Aviso

Opções binárias são um produto de **risco elevado** e expectativa matemática
negativa na maioria das configurações. Este projeto é um exercício de
engenharia de software — não é recomendação de investimento. Use a conta demo.
