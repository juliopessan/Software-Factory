---
type: concept
title: Estados, gates e retentativas da Factory
description: As colunas do quadro, as transições permitidas, os três gates (só o de merge exige um humano), o que o card precisa para ir a review, quando a verificação vence, a regra de docs depois do QA e o worktree do card.
tags: [factory, gates, estado, transicoes, rework, docs, worktree]
sources:
  - resource: repo://factory/factory.py
  - id: openwiki-source-1fe463fcf07912e5cdbb5a91
    resource: repo://.claude/settings.json
  - id: openwiki-source-44bf4523262a46fe886d83c6
    resource: repo://.cursor/hooks/adapt.py
  - id: openwiki-source-1b82c0f101fa113faf1a9049
    resource: repo://factory/config.json
  - id: openwiki-source-18b95adb85a2a4d9ee345dc5
    resource: repo://factory/wt.sh
verified:
  - by: openwiki/0.9.0
    at: 2026-12-21T23:41:27.862Z
generated: { by: "claude-code", at: "2026-12-21T23:41:27.862Z" }
---

# Estados, gates e retentativas

Todo o estado vive em `factory/factory.py` e só muda por ele. Um card percorre as colunas `backlog, ready, build, qa, review, blocked, done`. Um card em `done` não muda mais de coluna, não recebe evidência nem issue ligada e não admite decisão de gate. A exceção é o `followup` (`cmd_followup`): ele continua aceitando abrir e fechar pendências, de propósito, para acompanhar o que só pode ser verificado depois.

## Transições

A triagem leva o card de `backlog` para `ready`, ou o bloqueia (segredo, pedido de force-push ou falta de critério observável). Daí em diante, `cmd_move` só aceita `ready→build`, `build→qa`, `qa→review` e `review→done`; qualquer outra (inclusive pular colunas) é recusada.

- Ir para `build` exige o gate `implementation` aprovado e um plano com fatias.
- Ir para `qa` marca o ponto a partir do qual a verificação vale (`qa_since`).
- Ir para `review` exige relatório de QA **e** de Security registrado na rodada atual (um `NOT_RUN` explícito vale; a omissão não) e nenhuma evidência `FAIL` vigente. Com `docs_after_qa`, exige também a regra de docs descrita abaixo.
- Ir para `done` exige os gates `merge` e `release` aprovados, uma entrega registrada e nenhuma evidência `FAIL` vigente.

## Gates

Há três gates: `implementation`, `merge` (libera o acompanhamento e a entrega, não um merge) e `release`. Cada um só se aplica a uma coluna (`GATE_COLUMNS`): `implementation` em `ready`; `merge` e `release` em `review`. Só se suspende um gate pendente, e só se aprova ou recusa um gate suspenso. Um gate recusado bloqueia o card.

**Só o gate `merge` é humano.** Para aprová-lo ou recusá-lo, `--by` precisa ser um humano identificado: `is_human` normaliza o nome (unicode, caixa, invisíveis) e recusa o que se parece com um papel de agente; se `FACTORY_HUMANS` estiver definida, só os nomes dessa lista passam. É uma heurística sobre o nome, não autenticação: `factory.py` não verifica quem digitou o comando. No Claude Code, o `.claude/settings.json` também pede confirmação (`ask`) para os comandos `gate merge approve` e `gate merge refuse`; o adaptador do Cursor não reproduz esse `ask`. Nos gates `implementation` e `release` o orquestrador registra a decisão: sem `--by`, vale o ator do comando.

## Retentativas e rodada nova

`cmd_rework` devolve um card de `qa` ou `review` para `build` com o motivo, no máximo `MAX_ATTEMPTS` (2) vezes; a terceira bloqueia o card.

`cmd_replan` serve para quando falta uma fatia no plano: leva o card de `build` ou `qa` de volta a `ready`, exige `--reason`, devolve o gate `implementation` a pendente, guarda o plano antigo em `replans` e limpa as fatias. É preciso aprovar o gate de novo e rodar `plan` com as fatias completas.

Os dois abrem uma **rodada nova**, porque o código vai mudar: os gates `merge` e `release` voltam a pendente e o `PASS` já registrado passa a valer `NOT_RUN` até ser refeito. A exceção é o `PASS` do `integrations` que não seja teste do produto; o `product-tests` dele vence no `rework` e no `replan`. O `FAIL` continua vigente.

## Verificação que vence

Além da rodada nova, a entrada na coluna `qa` faz vencer o que foi verificado antes dela: o `PASS` de `qa`, `security`, `client-agent`, `pr-review` e o de teste do produto passam a valer `NOT_RUN`, porque não viram o código entregue.

O `review_gate` só procura os relatórios de QA e Security na evidência registrada depois do início da rodada, que é o mais recente entre o último `rework`/`replan` e a última entrada em `qa`.

Limites:

- um card que já estava em `qa` quando essa regra passou a existir não tem `qa_since` (vale 0), então nada vence por esse motivo até uma nova entrada na coluna;
- um `PASS` vencido, registrado depois de um `FAIL` do mesmo papel, ainda substitui esse `FAIL`. A checagem vira `NOT_RUN` e deixa de barrar o `review`.

## Docs depois do QA

Com `docs_after_qa` ligado, o plano precisa incluir a fatia `docs:openwiki/`, e `docs_gate` exige a evidência `openwiki-update` registrada pelo papel `docs`, que **não pode ser mais antiga** que a última evidência de QA, Security ou `client-agent`. Os carimbos são em segundos; no mesmo segundo, desempata a ordem de registro. Se um desses papéis rodar de novo depois do docs, o docs precisa rodar de novo.

O `docs_gate` confere a existência do check, não o status. Um `FAIL`, porém, já barra o card na exigência de não haver `FAIL` vigente, e um `NOT_RUN` passa e vira ressalva no cálculo de `outcome`.

## Worktree do card

`factory/wt.sh add FF-NNN` cria o worktree `../wt/<repositório>-FF-NNN` na branch `factory/FF-NNN`, para um card que já existe. Antes de criar, recusa se o destino existir ou se a branch já existir no clone ou no `origin`. Havendo `origin`, o script aborta sem criar nada se não conseguir consultá-lo.

Sem base informada, ele usa o `base_branch` do config. Quando a base é `origin/...`, o script a atualiza antes, e aborta se a atualização falhar. Com a base passada na linha de comando, não há atualização. Se a base padrão não existir, ele avisa e usa `main`. Sem remoto `origin`, não há o que consultar.
