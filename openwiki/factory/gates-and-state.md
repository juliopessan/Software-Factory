---
type: concept
title: Estados, gates e retentativas da Factory
description: As colunas do quadro, as transições permitidas, os três gates (só o de merge exige um humano), o que o card precisa para ir a review, a rodada nova aberta por rework e replan e a regra de docs depois do QA.
tags: [factory, gates, estado, transicoes, rework, docs]
sources:
  - resource: repo://factory/factory.py
  - id: openwiki-source-1fe463fcf07912e5cdbb5a91
    resource: repo://.claude/settings.json
  - id: openwiki-source-44bf4523262a46fe886d83c6
    resource: repo://.cursor/hooks/adapt.py
  - id: openwiki-source-1b82c0f101fa113faf1a9049
    resource: repo://factory/config.json
verified:
  - by: openwiki/0.9.0
    at: 2026-12-21T23:00:23.840Z
generated: { by: "claude-code", at: "2026-12-21T23:00:23.840Z" }
---

# Estados, gates e retentativas

Todo o estado vive em `factory/factory.py` e só muda por ele. Um card percorre as colunas `backlog, ready, build, qa, review, blocked, done`. Um card em `done` não muda mais de coluna, não recebe evidência nem issue ligada e não admite decisão de gate. A exceção é o `followup` (`cmd_followup`): ele continua aceitando abrir e fechar pendências, de propósito, para acompanhar o que só pode ser verificado depois.

## Transições

A triagem leva o card de `backlog` para `ready`, ou o bloqueia (segredo, pedido de force-push ou falta de critério observável). Daí em diante, `cmd_move` só aceita `ready→build`, `build→qa`, `qa→review` e `review→done`; qualquer outra (inclusive pular colunas) é recusada.

- Ir para `build` exige o gate `implementation` aprovado e um plano com fatias.
- Ir para `review` exige relatório de QA **e** de Security registrado na rodada atual (um `NOT_RUN` explícito vale; a omissão não) e nenhuma evidência `FAIL` vigente. Com `docs_after_qa`, exige também a regra de docs descrita abaixo.
- Ir para `done` exige os gates `merge` e `release` aprovados, uma entrega registrada e nenhuma evidência `FAIL` vigente.

## Gates

Há três gates: `implementation`, `merge` (libera o acompanhamento e a entrega, não um merge) e `release`. Cada um só se aplica a uma coluna (`GATE_COLUMNS`): `implementation` em `ready`; `merge` e `release` em `review`. Só se suspende um gate pendente, e só se aprova ou recusa um gate suspenso. Um gate recusado bloqueia o card.

**Só o gate `merge` é humano.** Para aprová-lo ou recusá-lo, `--by` precisa ser um humano identificado: `is_human` normaliza o nome (unicode, caixa, invisíveis) e recusa o que se parece com um papel de agente; se `FACTORY_HUMANS` estiver definida, só os nomes dessa lista passam. É uma heurística sobre o nome, não autenticação: `factory.py` não verifica quem digitou o comando. No Claude Code, o `.claude/settings.json` também pede confirmação (`ask`) para os comandos `gate merge approve` e `gate merge refuse`; o adaptador do Cursor não reproduz esse `ask`. Nos gates `implementation` e `release` o orquestrador registra a decisão: sem `--by`, vale o ator do comando.

## Retentativas e rodada nova

`cmd_rework` devolve um card de `qa` ou `review` para `build` com o motivo, no máximo `MAX_ATTEMPTS` (2) vezes; a terceira bloqueia o card.

`cmd_replan` serve para quando falta uma fatia no plano: leva o card de `build` ou `qa` de volta a `ready`, exige `--reason`, devolve o gate `implementation` a pendente, guarda o plano antigo em `replans` e limpa as fatias. É preciso aprovar o gate de novo e rodar `plan` com as fatias completas.

Os dois abrem uma **rodada nova**, porque o código vai mudar: os gates `merge` e `release` voltam a pendente e o `PASS` já registrado passa a valer `NOT_RUN` até ser refeito (exceto o do `integrations`, que não depende do código). O `FAIL` continua vigente. O QA e o Security também precisam reportar de novo antes de o card voltar a `review`, porque o `review_gate` só procura os relatórios deles na evidência registrada depois do início da rodada (`evidence_since`).

## Docs depois do QA

Com `docs_after_qa` ligado, o plano precisa incluir a fatia `docs:openwiki/`, e `docs_gate` exige a evidência `openwiki-update` registrada pelo papel `docs`, que **não pode ser mais antiga** que a última evidência de QA, Security ou `client-agent`. Os carimbos são em segundos; no mesmo segundo, desempata a ordem de registro. Se um desses papéis rodar de novo depois do docs, o docs precisa rodar de novo.

O `docs_gate` confere a existência do check, não o status. Um `FAIL`, porém, já barra o card na exigência de não haver `FAIL` vigente, e um `NOT_RUN` passa e vira ressalva no cálculo de `outcome`.
