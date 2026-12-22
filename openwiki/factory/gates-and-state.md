---
type: concept
title: Estados, gates e retentativas da Factory
description: As colunas do quadro, as transições permitidas, os três gates (só o de merge exige um humano), o que o card precisa para ir a review, quando a verificação vence, a regra de docs depois do QA e o worktree do card.
tags: [factory, gates, estado, transicoes, rework, docs, worktree]
sources:
  - resource: repo://factory/factory.py
  - id: openwiki-source-6e4f53f4ea0f06fbb2f98210
    resource: repo://.claude/agents/chief-of-staff.md
  - id: openwiki-source-1fe463fcf07912e5cdbb5a91
    resource: repo://.claude/settings.json
  - id: openwiki-source-1b82c0f101fa113faf1a9049
    resource: repo://factory/config.json
  - id: openwiki-source-18b95adb85a2a4d9ee345dc5
    resource: repo://factory/wt.sh
verified:
  - by: openwiki/0.9.0
    at: 2026-12-22T11:24:11.043Z
generated: { by: "claude-code", at: "2026-12-22T11:24:11.043Z" }
---

# Estados, gates e retentativas

Todo o estado vive em `factory/factory.py` e só muda por ele. Um card percorre as colunas `backlog, ready, build, qa, review, blocked, done`. Um card em `done` não muda mais de coluna, não recebe evidência nem issue ligada e não admite decisão de gate. A exceção é o `followup` (`cmd_followup`): ele continua aceitando abrir e fechar pendências, de propósito, para acompanhar o que só pode ser verificado depois.

## Transições

A triagem leva o card de `backlog` para `ready`, ou o bloqueia (segredo, pedido de force-push ou falta de critério observável). Daí em diante, `cmd_move` só aceita `ready→build`, `build→qa`, `qa→review` e `review→done`; qualquer outra (inclusive pular colunas) é recusada.

- Ir para `build` exige o gate `implementation` aprovado e um plano com fatias.
- Ir para `qa` marca o ponto a partir do qual a verificação vale (`qa_since`).
- Ir para `review` exige relatório de QA **e** de Security registrado na rodada atual (um `NOT_RUN` explícito vale; a omissão não) e nenhuma evidência `FAIL` vigente. Com `docs_after_qa`, exige também a regra de docs descrita abaixo.
- Ir para `done` exige os gates `merge` e `release` aprovados, uma entrega registrada nesta rodada, nenhuma evidência `FAIL` vigente e a prova de merge do PR entregue. Se o PR entregue não for o da prova guardada (ou não houver prova), o GitHub é consultado de novo; card sem PR não chega a `done`.

## Gates

Há três gates: `implementation`, `merge` (registra o merge que uma pessoa fez no GitHub; a Factory não mescla) e `release`. Cada um só se aplica a uma coluna (`GATE_COLUMNS`): `implementation` em `ready`; `merge` e `release` em `review`. Só se suspende um gate pendente, e só se aprova ou recusa um gate suspenso. Um gate recusado bloqueia o card.

**Só o gate `merge` é humano.** Para aprová-lo ou recusá-lo, `--by` precisa ser um humano identificado: `is_human` normaliza o nome (unicode, caixa, invisíveis) e recusa o que se parece com um papel de agente; se `FACTORY_HUMANS` estiver definida, só os nomes dessa lista passam. É uma heurística sobre o nome, não autenticação: `factory.py` não verifica quem digitou o comando. A aprovação exige ainda a prova de merge abaixo; a recusa não consulta o GitHub. No `.claude/settings.json` não há `ask` no terminal (`ask: []`): em `review`, `cmd_delivery` registra a entrega antes do merge e o PR sai do rascunho (`gh pr ready`), ficando o merge no GitHub como única ação humana. Nos gates `implementation` e `release` o orquestrador registra a decisão: sem `--by`, vale o ator do comando.

## Entrega e prova de merge

`delivery --kind pr` exige `ci-pr` em `PASS` de kind `ci`, registrado com o card em `review` na rodada atual; `product-tests` sozinho não libera. `draft-pr` não exige. O `ci-pr` prova só que a `ref` é uma URL válida: a Factory não confere o SHA nem a conclusão da execução.

`gate merge approve` (`require_merged`) consulta o GitHub pelo `gh` e só aprova se:

- o PR foi entregue nesta rodada e é do repositório do `origin`, não de um fork;
- está mesclado por uma pessoa (não bot, não nome de agente, dentro de `FACTORY_HUMANS` se definida), e `--by` é o login de quem mesclou;
- a branch do PR tem o id do card como segmento (`factory/FF-009`, `fix/FF-009-r2`; título não conta);
- o commit atual de `factory/<id>` (a branch local ou, sem ela, a de `origin/`) é o head do PR ou está entre os commits dele.

Sem resposta do GitHub, a aprovação é recusada.

## Retentativas e rodada nova

`cmd_rework` devolve um card de `qa` ou `review` para `build` com o motivo, no máximo `MAX_ATTEMPTS` (2) vezes; a terceira bloqueia o card.

`cmd_replan` serve para quando falta uma fatia no plano: leva o card de `build` ou `qa` de volta a `ready`, exige `--reason`, devolve o gate `implementation` a pendente, guarda o plano antigo em `replans` e limpa as fatias. É preciso aprovar o gate de novo e rodar `plan` com as fatias completas.

Os dois abrem uma **rodada nova**, porque o código vai mudar: os gates `merge` e `release` voltam a pendente e o `PASS` já registrado passa a valer `NOT_RUN` até ser refeito. A exceção é o `PASS` do `integrations` que não seja teste do produto; o `product-tests` dele vence no `rework` e no `replan`. O `FAIL` continua vigente.

A rodada nova também descarta a prova de merge, e as entregas anteriores ficam só como histórico. Com o PR ainda aberto, registre `delivery` de novo com ele; com o PR já mesclado e código novo, entregue outro PR.

## Conflito com a base

Sem merge e sem force-push. Abre-se uma rodada nova (`replan` com o card em `qa`, sem gastar tentativa; `rework` em `review`), a branch do card é recriada a partir de `origin/<base>` e as mudanças são reaplicadas com `git apply --3way`. Um PR em rascunho novo, de `fix/<id>-rN`, substitui o anterior, e CI, QA e Security valem para o commit novo. São passos do orquestrador (etapa 7 do `chief-of-staff.md`), não um comando de `factory.py`.

## Verificação que vence

Além da rodada nova, a entrada na coluna `qa` faz vencer o que foi verificado antes dela: o `PASS` de `qa`, `security`, `client-agent`, `pr-review` e o de teste do produto passam a valer `NOT_RUN`, porque não viram o código entregue.

O `review_gate` só procura os relatórios de QA e Security na evidência registrada depois do início da rodada, que é o mais recente entre o último `rework`/`replan` e a última entrada em `qa`.

Limites:

- um card que já estava em `qa` sem `qa_since` precisa registrar de novo os relatórios de QA e Security antes do primeiro `move review`;
- uma verificação registrada fora de `qa`/`review` ou um `NOT_RUN` não apagam um `FAIL` vigente.

## Docs depois do QA

Com `docs_after_qa` ligado, o plano precisa incluir a fatia `docs:openwiki/`, e `docs_gate` exige a evidência `openwiki-update` registrada pelo papel `docs`, que **não pode ser mais antiga** que a última evidência de QA, Security ou `client-agent`. Os carimbos são em segundos; no mesmo segundo, desempata a ordem de registro. Se um desses papéis rodar de novo depois do docs, o docs precisa rodar de novo.

O `docs_gate` confere a existência do check, não o status. Um `FAIL`, porém, já barra o card na exigência de não haver `FAIL` vigente, e um `NOT_RUN` passa e vira ressalva no cálculo de `outcome`.

## Worktree do card

`factory/wt.sh add FF-NNN` cria o worktree `../wt/<repositório>-FF-NNN` na branch `factory/FF-NNN`, para um card que já existe. Antes de criar, recusa se o destino existir ou se a branch já existir no clone ou no `origin`. Havendo `origin`, o script sai com código 3 sem criar nada se não conseguir consultá-lo.

Sem base informada, ele usa o `base_branch` do config. Quando a base é `origin/...`, o script a atualiza antes, e aborta se a atualização falhar. Com a base passada na linha de comando, não há atualização. Base que não resolve num commit, padrão ou explícita, também sai com código 3 sem criar nada: não há queda para `main`. Sem remoto `origin`, não há o que consultar.

## Limpeza do OpenWiki

Ao iniciar, o OpenWiki escreve fora de `openwiki/`. `factory.py wiki-clean <id>`, com o card em `qa` ou `review` e antes do commit das páginas, desfaz no worktree do card:

- o bloco `OPENWIKI` de `CLAUDE.md` e `AGENTS.md`, preservando edição própria (um arquivo em que só o OpenWiki mexeu é revertido);
- o workflow `.github/workflows/openwiki-update.yml`, salvo se uma fatia do card o declarar: aí é conflito, para a pessoa resolver.

Sai com código 1 em conflito, sem worktree, em coluna errada ou em falha do git. O que já foi commitado não é desfeito.
