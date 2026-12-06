# Teste ao vivo — registro

> **Nota de contexto.** Este teste foi executado quando o robô ainda usava
> **3 gales** com escada de recuperação. Depois disso a configuração mudou para
> **2 gales com multiplicador 2,2**. O registro abaixo é o que de fato
> aconteceu na conta naquele momento — não foi reescrito.
>
> O que continua válido: login, catálogo, entrada na vela certa, execução de
> ordem real, leitura de resultado, TP automático, reconexão e a correção dos
> seis defeitos da seção 6. O que mudou foi só a escada.

Execução real contra a API da IQ Option, conta **PRACTICE**, em **05/12/2026**
(sábado, portanto apenas ativos OTC disponíveis). Todos os números abaixo
saíram da sessão, não de simulação.

---

## 1. Validação da leitura de resultado

Antes de confiar no robô, uma ordem isolada para confirmar como a corretora
devolve o desfecho.

| Item | Valor |
|---|---|
| Ativo | `EURUSD-OTC` |
| Direção / stake | CALL · 1,00 |
| ID da ordem | `#A1` |
| Tempo até o resultado | 64 s |
| Resultado lido | `loose` |
| Lucro reportado | −1,00 |
| Saldo | caiu exatamente **1,00** |

O saldo caiu exatamente o valor apostado, então a interpretação de
`option-closed` (`creditado − stake`) está correta.

---

## 2. Primeiro ciclo completo com gale

Ativo `XAGUSD-OTC`, MHI1, base 1,00, payout 87%.

| Vela | Ação | ID | Resultado |
|---|---|---|---|
| 1 | entrada PUT · 1 | `#B1` | **LOSS** −1,00 |
| 2 | gale 1 PUT · 2 | `#B2` | **WIN** +1,66 |

Ciclo fechado em **+0,66**. A escada funcionou: o gale de 2 cobriu a perda de
1 e ainda sobrou lucro. O sinal veio de minoria vermelha (2 verdes × 1
vermelha → PUT), conforme a regra.

---

## 3. Defeito encontrado: ativo suspenso

Primeira tentativa com `ONYXCOINUSD-OTC`. Ele aparecia no catálogo com payout
de 87%, o `schedule` dizia **aberto**, e o pedido de velas respondia
normalmente. Mesmo assim a corretora recusou três ordens seguidas:

```
✕  ordem recusada pela corretora: Cannot purchase an option (active is suspended)
```

**Causa.** O `schedule` não é suficiente. Os dados de `get_all_init()` trazem
duas flags independentes que o robô passou a considerar:

| Flag | Ativos no momento |
|---|---|
| `enabled = False` | 78 |
| `is_suspended = True` | 26 |
| aberto pelo `schedule` | 180 |
| **aberto e realmente operável** | **170** |

**Correção.** `Catalog.abertos_agora()` passou a exigir as três condições
(schedule + enabled + não suspenso), e o motor trata a recusa `suspended`
encerrando a sessão com mensagem clara em vez de insistir num par bloqueado.

---

## 4. Sessão autônoma completa

Ativo `MU-OTC`, MHI1, base 1,00, TP 2,00, SL 2,00, gales 3 (configuração da época).

| Ciclo | Sinal | Entrada | Resultado |
|---|---|---|---|
| 1 | PUT · minoria vermelha (2v × 1r) | 1 · `#C1` | **WIN** +0,83 |
| 2 | PUT · minoria vermelha (2v × 1r) | 1 · `#C2` | **WIN** +0,83 |
| 3 | CALL · minoria verde (1v × 2r) | 1 · `#C3` | **WIN** +0,83 |

```
🎯  meta de lucro atingida

resultado         +2,49  (+2,74%)
ciclos            3   ✓ 3   ✕ 0
taxa de ciclos    100,0%
gales usados      0
drawdown máximo   0,0%
```

O robô parou sozinho ao bater a meta. Nenhum gale foi necessário.

> **Nota sobre o saldo.** O saldo da conta demo variou entre as sessões de
> teste, por fatores fora do robô. Cada sessão reporta corretamente o seu
> próprio saldo inicial e final. Uma sessão de 3 ciclos com 100% de acerto é **amostra pequena demais
> para dizer qualquer coisa sobre a estratégia** — serve para provar que a
> execução funciona, não que a MHI seja lucrativa.

---

## 5. Teste de queda de conexão

Três abordagens foram tentadas, e vale registrar o que cada uma mostrou.

### 5.1 Fechar o socket TCP

O socket para `45.88.36.129:443` foi fechado com `shutdown()` + `close()`.
A chamada seguinte **continuou funcionando**: a própria `iqoptionapi` tem um
`while True` interno que engole a exceção, chama `connect()` e devolve os
dados. O contador de reconexões do robô ficou em 0 porque a biblioteca se
virou sozinha.

Lição: metade das "quedas de rede" nunca chegam ao nosso código.

### 5.2 Falha que só o robô resolve

Injetado `ConnectionResetError` no método de velas. Saída real:

```
!  conexão caiu · reconectando
!  reconectando · tentativa 1/6
✓  reconectado · 10:36:35 UTC

velas após a queda: 3 em 0,2s
reconexões registradas: 1
objeto trocado? True
saldo após reconectar: leitura OK
```

A reconexão criou uma sessão nova, revalidou a conta e retomou a leitura.
Tempo total: ~1 s.

### 5.3 Laço do motor

Coberto por teste automatizado
(`test_sobrevive_a_quedas_de_rede_e_opera_depois`): o motor sofre duas falhas
consecutivas de rede, faz backoff, reconecta e opera normalmente.

Também coberto o caso oposto
(`test_encerra_apos_dez_falhas_consecutivas`): sem conexão nenhuma, o robô
**para após 10 falhas seguidas** em vez de insistir indefinidamente.

---

## 6. Defeitos corrigidos durante o teste

Todos foram encontrados rodando de verdade — nenhum apareceria em simulação.

| Defeito | Sintoma | Correção |
|---|---|---|
| `endtime=None` em `get_candles` | travava para sempre em alguns ativos | passar `time.time()` |
| `@contextmanager` com dois `yield` | `generator didn't stop after throw()` | helper de retry explícito |
| `get_betinfo` como fallback | reconectava sozinho no meio da espera | removido |
| `schedule` ignorando flags | `active is suspended` | exigir `enabled` + `is_suspended` |
| Duas instâncias simultâneas | duas sessões na mesma conta | encerradas manualmente |
| Relógio redesenhando a 20 Hz | poluía log e gastava CPU | limitado a 5 Hz, desligado fora de TTY |

---

## 7. O que este teste prova — e o que não prova

**Prova:** login, seleção de conta, catálogo filtrado, entrada na vela correta,
execução de ordem real, cadeia de gales, leitura de resultado, TP automático,
reconexão após queda.

**Não prova:** que a estratégia dê lucro. Três ciclos vitoriosos são
estatisticamente irrelevantes — com 50,75% de acerto medido em 41.602 sinais,
três acertos seguidos acontecem em 13% das vezes por pura sorte.
