---
type: concept
title: Evidência, desfecho e trilha de auditoria
description: Como a Software Factory registra evidência tipada, trata a evidência de rodadas anteriores, calcula o desfecho de um card, valida relatórios de agentes e mantém uma trilha encadeada por hash.
tags: [factory, evidencia, trilha, auditoria, ingest]
sources:
  - resource: repo://factory/factory.py
verified:
  - by: openwiki/0.9.0
    at: 2026-12-21T22:51:58.628Z
generated: { by: "claude-code", at: "2026-12-21T22:51:58.628Z" }
---

# Evidência, desfecho e trilha

## Evidência tipada

Cada evidência tem um `kind`: `read` (lido no código), `ci`, `observed` (execução observada) ou `operator`. Só `ci` e `observed` contam como execução (`EXECUTED_KINDS`). `make_evidence` valida uma evidência sem efeitos colaterais: `PASS` exige `ref`; um `PASS` de `ci`/`observed` exige uma URL válida (`FAIL` e `NOT_RUN` não precisam); um papel só pode declarar `PASS` com os `kind` que lhe cabem (`ROLE_PASS_KINDS`); e um `PASS` de `product-tests` por leitura ou operador é rebaixado para `NOT_RUN`.

## Evidência vigente

`effective` fica com a última evidência de cada checagem, com duas ressalvas:

- um `FAIL` só é substituído por quem o registrou (ou pelo chief-of-staff), para que um papel não apague a falha de outro;
- depois de um `rework` ou `replan`, o `PASS` de uma rodada anterior vale `NOT_RUN` até ser refeito, porque o código vai mudar. O `FAIL` continua vigente. A exceção é o `PASS` registrado pelo `integrations` (issue ou PR abertos), que não depende do código.

## Desfecho calculado

`outcome` nunca é digitado; sai da evidência vigente:

- `reprovado` se houver algum `FAIL`;
- `aceito` somente se o teste do produto (`product-tests`) estiver em `PASS` com execução observada (`ci` ou `observed`) e nenhuma checagem estiver em `NOT_RUN`;
- `aceito-com-ressalvas` em todos os outros casos. Um PR aberto ou um lint que passou no CI não provam o produto.

## Relatórios de agentes

`validate_report` e `ingest` registram o relatório estruturado de um agente: **tudo é validado antes de gravar qualquer coisa** (um relatório inválido não deixa rastro). Depois grava o card e, em seguida, as linhas da trilha; se a escrita da trilha falhar depois do `save`, card e trilha podem divergir.

O builder deve declarar `files_changed`, e o agente de docs pode declarar. A lista é conferida contra as fatias do card: as de código para o builder, a de `docs` para o agente de docs. Caminho fora delas não derruba o relatório, mas vira um `FAIL` `escopo-do-builder` ou `escopo-do-docs`. Quando o mesmo papel reenvia uma lista dentro das fatias, a própria Factory registra o `PASS` que substitui aquela falha. Com `docs_after_qa` ligado, o relatório do agente de docs só é aceito com o card em `qa`.

## Trilha

`trail` acrescenta uma linha por evento, encadeada por hash (HMAC se `FACTORY_TRAIL_KEY` existir), e recusa escrever se a última linha estiver corrompida. `verify_trail` detecta linha alterada, removida ou reordenada, trilha ausente com cards existentes e, com uma âncora externa, truncamento do histórico.
