# Instalação e uso no Termux

Guia testado com **Termux do F-Droid** e Python 3.12+.

> ⚠️ **Instale o Termux pela F-Droid ou pelo GitHub, nunca pela Play Store.**
> A versão da Play Store está abandonada desde 2020, usa uma API do Android
> descontinuada e falha em `pkg upgrade`. Link:
> <https://f-droid.org/packages/com.termux/>

---

## 1. Preparar o Termux

```bash
pkg update && pkg upgrade -y
pkg install python git -y
```

Confirme que o Python entrou:

```bash
python3 --version      # precisa ser 3.10 ou maior
```

## 2. Baixar o robô

```bash
pkg install git -y
git clone https://github.com/melven-codezx/IQ-Option-Trading-Termux.git
cd IQ-Option-Trading-Termux
```

## 3. Instalar a biblioteca da IQ Option

**Não use `pip install iqoptionapi`.** A versão do PyPI é a 0.5, de 2016, não
tem `stable_api` e quebra no primeiro import.

Instale pelo ZIP do repositório oficial, **sem as dependências declaradas**:

```bash
pip install --no-deps https://github.com/Lu-Yi-Hsun/iqoptionapi/archive/refs/heads/master.zip
pip install requests "websocket-client==0.56"
```

São só dois pacotes porque o `setup.py` da biblioteca declara `pylint` como
dependência, e `pylint` não é usado em execução nenhuma — só pesa. Instalar com
`--no-deps` evita puxar ele e mais uma dúzia de pacotes para o celular.

Verifique:

```bash
python3 -c "from iqoptionapi.stable_api import IQ_Option; print('ok')"
```

Se aparecer `ok`, está pronto.

## 4. Rodar

```bash
python3 main.py
```

O que ele vai pedir, na ordem:

| Pergunta | O que digitar |
|---|---|
| `e-mail` | seu e-mail da IQ Option |
| `senha` | sua senha (não aparece na tela) |
| `opção` | `1` para Demo, `2` para Real |
| `escolha o par` | o número do par na lista (1 a 10) |
| `valor da entrada` | a aposta base, ex. `1` |
| `meta de lucro (TP)` | ex. `2` — ou `0` para não ter meta |
| `meta de perda (SL)` | ex. `2` — ou `0` para não ter meta |
| `variante` | `1` = MHI1, `2` = MHI2, `3` = MHI3 |
| `iniciar operação autônoma?` | digite `INICIAR` |

**Comece pela opção `1` (Demo).** A conta real exige digitar `CONFIRMO` numa
tela de risco antes de liberar.

Para encerrar a qualquer momento: **Ctrl+C**. Ele mostra o resultado parcial.

---

## 5. Manter rodando sem o Android matar

O Android suspende processos em segundo plano. Três coisas resolvem:

### 5.1 Travar o processador acordado

```bash
termux-wake-lock
```

Rode isso antes de iniciar o robô. Para liberar depois: `termux-wake-unlock`.
Vai aparecer uma notificação fixa do Termux enquanto estiver ativo — é normal.

### 5.2 Desligar a otimização de bateria

Ajustes do Android → Apps → **Termux** → Bateria → **Sem restrições**
(ou "Não otimizar"). Sem isso o sistema mata o processo depois de alguns
minutos com a tela apagada.

### 5.3 Usar tmux para sobreviver à tela fechada

```bash
pkg install tmux -y
tmux new -s robo
python3 main.py
```

Para sair sem parar o robô: **Ctrl+B**, depois **D** (desanexar).
Para voltar: `tmux attach -t robo`.

---

## 6. Onde ficam os arquivos

| Caminho | O que é |
|---|---|
| `~/.iq_option_termux/robot.log` | log da execução (rotativo, 1 MB) |
| `~/.iq_option_termux/dia.json` | saldo de abertura do dia, para o "PnL hoje" |

Nada disso vai para o git, e **senha nunca é gravada** — nem no log, que tem
filtro para mascarar.

---

## 7. Problemas comuns

**`ModuleNotFoundError: iqoptionapi`**
Instalou pelo PyPI em vez do ZIP. Refaça o passo 3.

**`ImportError: cannot import name 'stable_api'`**
Mesma causa: é a versão 0.5 do PyPI. Desinstale com
`pip uninstall iqoptionapi -y` e reinstale pelo ZIP.

**Login falha com `2FA`**
A conta exige código por SMS, que a biblioteca não suporta. Desative a
verificação em duas etapas na IQ Option ou use outra conta.

**`sem sinal` repetidamente**
Normal. Acontece quando as 3 velas do quadrante anterior têm doji — a regra
manda ficar de fora. O robô espera o próximo quadrante sozinho.

**`a corretora suspendeu o ativo`**
O par escolhido saiu do ar no meio da sessão. O robô encerra em vez de insistir.
Rode de novo e escolha outro par.

**`conexão instável · retomando em Xs`**
É o robô fazendo o que deve: backoff exponencial até reconectar. Se repetir 10
vezes seguidas sem sucesso, ele encerra por segurança.

**A tela do robô não atualiza**
O relógio da corretora só redesenha quando a saída é um terminal de verdade.
Dentro do tmux funciona normalmente.

---

## 8. Aviso

A estratégia MHI foi medida em 41.602 sinais e acerta **50,75%**, enquanto o
ponto de equilíbrio com payout de 87% é **53,48%**. O expectancy é **−5,10%**
por operação. O robô executa corretamente — a estratégia é que não tem
vantagem. Use a conta demo.
