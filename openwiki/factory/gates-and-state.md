---
type: concept
title: Estados, gates e retentativas da Factory
description: As colunas do quadro, as transições permitidas, os três gates (só o de merge exige um humano), a entrega e a prova de merge, o desbloqueio de card, a verificação que vence, a regra de docs depois do QA e o worktree do card.
tags: [factory, gates, estado, transicoes, rework, unblock, docs, worktree]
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
  - id: openwiki-source-97236181b739b84862dac419
    resource: repo://tests/test_conflict_procedure.py
verified:
  - by: openwiki/0.9.0
    at: 2026-12-22T12:43:44.313Z
generated: { by: "claude-code", at: "2026-12-22T12:43:44.313Z" }
---

# Estados, gates e retentativas

Todo o estado vive em `factory/factory.py` e só muda por ele. Um card percorre as colunas `backlog, ready, build, qa, review, blocked, done`. Um card em `done` não muda mais de coluna, não recebe evidência nem issue ligada e não admite decisão de gate. A exceção é o `followup` (`cmd_followup`): ele continua aceitando abrir e fechar pendências, de propósito, para acompanhar o que só pode ser verificado depois.

## Transições

A triagem leva o card de `backlog` para `ready`, ou o bloqueia (segredo, pedido de force-push ou falta de critério observável). `cmd_move` só aceita `ready→build`, `build→qa`, `qa→review` e `review→done`; qualquer outra (inclusive pular colunas) é recusada. As voltas e saídas têm comandos próprios: `rework`, `replan` e [`unblock`](#desbloqueio).

- Ir para `build` exige o gate `implementation` aprovado e um plano com fatias.
- Ir para `qa` marca o ponto a partir do qual a verificação vale (`qa_since`).
- Ir para `review` exige relatório de QA **e** de Security registrado na rodada atual (um `NOT_RUN` explícito vale; a omissão não) e nenhuma evidência `FAIL` vigente. Com `docs_after_qa`, exige também a regra de docs descrita abaixo.
- Ir para `done` exige os gates `merge` e `release` aprovados, uma entrega registrada nesta rodada, nenhuma evidência `FAIL` vigente, o worktree do card sem mudança pendente e a prova de merge. O GitHub é consultado de novo se não houver prova, se o PR entregue não for o da prova, se a branch local `factory/<id>` estiver em outro commit ou se o merge não for posterior a uma recusa. Card sem PR não chega a `done`. Com a branch local apagada, vale a prova gravada. `done` não repete a exigência de `ci-pr` e `cross-platform`.

## Gates

Há três gates: `implementation`, `merge` (registra o merge que uma pessoa fez no GitHub; a Factory não mescla) e `release`. Cada um só se aplica a uma coluna (`GATE_COLUMNS`): `implementation` em `ready`; `merge` e `release` em `review`. Só se suspende um gate pendente, e só se aprova ou recusa um gate suspenso. Um gate recusado bloqueia o card.

A recusa de `merge` ou `release` grava a data em `refused_at`. Nenhum comando a apaga (nem `unblock`, `rework` ou `replan`), e uma nova recusa a avança. A partir daí só vale merge **posterior** a essa data: no `unblock --pr`, no `gate merge approve` e no `done`. Data ilegível conta como não posterior. A data da recusa vem do relógio local e a do merge vem do GitHub: um relógio atrasado pode aceitar um merge feito pouco antes da recusa.

**Só o gate `merge` é humano.** Para aprová-lo ou recusá-lo, `--by` precisa ser um humano identificado: `is_human` normaliza o nome (unicode, caixa, invisíveis) e recusa o que se parece com um papel de agente; se `FACTORY_HUMANS` estiver definida, só os nomes dessa lista passam. É uma heurística sobre o nome, não autenticação: `factory.py` não verifica quem digitou o comando. A aprovação exige ainda a prova de merge abaixo; a recusa não consulta o GitHub. No `.claude/settings.json` não há `ask` no terminal (`ask: []`): em `review`, `cmd_delivery` registra a entrega antes do merge e o PR sai do rascunho (`gh pr ready`), ficando o merge no GitHub como única ação humana. Nos gates `implementation` e `release` o orquestrador registra a decisão: sem `--by`, vale o ator do comando.

## Entrega e prova de merge

`delivery --kind pr` exige, desta rodada e registrados com o card em `review`:

- `ci-pr` em `PASS` de kind `ci` (`product-tests` sozinho não libera);
- `cross-platform` em `PASS` de kind `ci`, ou em `NOT_RUN` com nota.

`draft-pr` não exige nada disso para ser registrado. O `gate merge approve`, porém, exige os dois sempre que há PR entregue na rodada, inclusive `draft-pr`. O CLI prova só que a `ref` é uma URL válida: não confere o SHA nem a conclusão da execução.

`gate merge approve` recusa primeiro um [worktree com mudança pendente](#worktree-do-card). Depois, `require_merged` consulta o GitHub pelo `gh` e só aprova se:

- o PR foi entregue nesta rodada e é do repositório do `origin`, não de um fork;
- está mesclado por uma pessoa (não bot, não nome de agente, dentro de `FACTORY_HUMANS` se definida), e `--by` é o login de quem mesclou;
- a branch do PR tem o id do card como segmento (`factory/FF-009`, `fix/FF-009-r2`; título não conta);
- o commit atual de `factory/<id>` (a branch local ou, sem ela, a de `origin/`) é o head do PR ou está entre os commits dele;
- o merge é posterior à última recusa de `merge` ou `release`, se houve.

Sem resposta do GitHub, a aprovação é recusada.

Se o PR foi atualizado com **Update with rebase**, o commit do card deixa de estar nele. A mensagem de recusa traz os comandos: buscar o head do PR, conferir com `git cherry` e, sem nenhuma linha com `+`, guardar a branch em `backup/<id>-rebase`, recriá-la a partir do PR, voltar o worktree para ela (`switch`) e repetir o `approve`. Linha com `+` é código novo, que precisa de outro PR.

### cross-platform

É um só check para macOS e Windows, fora dos checks obrigatórios do GitHub. O orquestrador lê a conclusão de **cada job**, nunca a da run, que fica verde pelo `continue-on-error`:

- os dois verdes: `PASS`;
- um falhou: `FAIL`;
- nenhum falhou e um não rodou: `NOT_RUN`, com nota dizendo qual. Job ainda na fila depois dos obrigatórios, ou encerrado sem runner (aparece como `fail`, mas sem nenhum passo), também é `NOT_RUN`.

É registrado em `qa` e de novo em `review`, para o SHA final. Depois de um `FAIL` registrado em `qa` ou `review` na rodada, só um `PASS` `ci` registrado em `review` libera: um `NOT_RUN` posterior não desfaz a falha. Um `FAIL` de `review` continua vigente após o `rework`, então o resultado do commit novo é registrado ainda em `qa`.

## Retentativas e rodada nova

`cmd_rework` devolve um card de `qa` ou `review` para `build` com o motivo, no máximo `MAX_ATTEMPTS` (2) vezes; a terceira bloqueia o card.

`cmd_replan` serve para quando falta uma fatia no plano: leva o card de `build` ou `qa` de volta a `ready`, exige `--reason`, devolve o gate `implementation` a pendente, guarda o plano antigo em `replans` e limpa as fatias. É preciso aprovar o gate de novo e rodar `plan` com as fatias completas. Depois de excedido o limite de retentativas, `replan` em `qa` é recusado, com ou sem `FAIL`: use `rework`.

`rework`, `replan` e os desbloqueios que mudam o código ou pedem nova verificação abrem uma **rodada nova**: os gates `merge` e `release` voltam a pendente e o `PASS` já registrado passa a valer `NOT_RUN` até ser refeito. A exceção é o `PASS` do `integrations` que não seja teste do produto. O `FAIL` continua vigente.

A rodada nova também descarta a prova de merge, e as entregas anteriores ficam só como histórico. Com o PR ainda aberto, registre `delivery` de novo com ele; com o PR já mesclado e código novo, entregue outro PR.

## Desbloqueio

Card em `blocked` só sai por `unblock`, e só o chief-of-staff o roda:

```
python3 factory/factory.py unblock <id> --reason "..." [--title T] [--request R] [--criterion C ...] [--by PESSOA] [--pr URL]
```

A origem do bloqueio é reconhecida pelo começo do motivo gravado (`BLOCK_ORIGINS`), e dela saem o destino e quem decide:

| Origem do bloqueio | Destino | Quem decide | O que acontece |
|---|---|---|---|
| Pedido vago, com segredo ou force-push | `backlog` | orquestrador | o texto corrigido precisa passar na triagem; rode `triage` em seguida |
| Fatias sobrepostas | `ready` | orquestrador até 2 vezes; depois pessoa (`--by`) | fatias limpas; a aprovação de `implementation` continua valendo |
| Gate `implementation` recusado, ou motivo desconhecido | `ready` | pessoa (`--by`) | fatias limpas, gate pendente, rodada nova |
| Gate `merge` ou `release` recusado; limite de rework | `build` | pessoa (`--by`) | rodada nova |
| As duas origens da linha acima, com PR já mesclado | `qa` | quem mesclou (`--pr` e `--by <login>`) | prova conferida no GitHub; rodada nova |

Regras:

- `--reason` é obrigatório. `--by` é recusado quando a origem não exige pessoa (e não há `--pr`).
- `--title`, `--request` e `--criterion` só valem para as origens que voltam a `backlog`. `--criterion` **substitui a lista inteira**: repita um para cada critério que continua valendo. Pedido vago exige `--criterion`; com segredo, todo campo removido precisa ser substituído.
- Cada card admite no máximo **2 voltas a `build`** por desbloqueio; depois disso, abra um card novo.
- `attempts` não zera. No limite de rework, cada volta a `build` dá uma tentativa; um gate recusado antes do limite mantém as tentativas que restavam.
- `unblock` não confere se outro card em andamento ocupa os mesmos caminhos: veja o `board` antes.

**Saída `--pr`.** O CLI faz no GitHub as mesmas conferências da [prova de merge](#entrega-e-prova-de-merge), sem exigir entrega registrada, e leva o card a `qa`. Não conta no teto de voltas a `build`. Bloqueado por recusa de gate sem `refused_at` gravado, `--pr` é recusado. Em `qa`, o card segue o ciclo: QA, Security, docs, `review`, `delivery` e os gates. Nada pode ser commitado em `factory/<id>` depois disso, ou o commit fica fora do PR mesclado: o agente de docs só lê e relata.

**Limite.** Sem `--pr`, o `--by` é declarativo: o CLI só confere se o nome parece de pessoa. A regra do orquestrador é rodar o comando depois de a pessoa responder na sessão, com a resposta em `--reason`.

**Histórico.** Cada desbloqueio entra em `unblocks` no card (origem, destino, motivo, decisor, motivo do bloqueio, texto anterior mascarado, PR e data) e na trilha como `unblocked`. Nenhuma evidência é apagada. O comando exato para cada card bloqueado aparece no resumo de início de sessão, no relatório do card e nas recusas do próprio `unblock`.

## Conflito com a base

Sem merge e sem force-push. São passos do orquestrador (etapa 7 do `chief-of-staff.md`), não um comando de `factory.py`:

1. Com o card fora de `build`, commite o pendente e abra rodada nova: `replan` em `qa` (não gasta tentativa) ou `rework` em `review` (gasta uma).
2. No worktree do card, renomeie a branch para `backup/<id>-rN`, recrie `factory/<id>` a partir de `origin/<base>` e reaplique as mudanças com `git apply --3way`. Se um arquivo apagado na base fizer o `apply` recusar o patch inteiro, repita com `--exclude=<arquivo>` e o dono da fatia decide se o recupera do backup.
3. O dono da fatia resolve os conflitos. Página de `openwiki/` fica com a versão da base (`checkout --ours`) e o `docs` a refaz.
4. Envie para `fix/<id>-rN` e abra um PR em rascunho novo, que substitui o anterior. Todo push seguinte usa o mesmo refspec, e CI, QA e Security valem para o commit novo.

`tests/test_conflict_procedure.py` confere que o texto traz esses comandos e os executa com git real e um `origin` local, assim como os da mensagem do "Update with rebase".

## Verificação que vence

Além da rodada nova, a entrada na coluna `qa` faz vencer o que foi verificado antes dela: o `PASS` de `qa`, `security`, `client-agent`, `pr-review` e o de teste do produto passam a valer `NOT_RUN`, porque não viram o código entregue.

O `review_gate` só procura os relatórios de QA e Security na evidência registrada depois do início da rodada, que é o mais recente entre o último início de rodada nova e a última entrada em `qa`.

Limites:

- um card que já estava em `qa` sem `qa_since` precisa registrar de novo os relatórios de QA e Security antes do primeiro `move review`;
- uma verificação registrada fora de `qa`/`review` ou um `NOT_RUN` não apagam um `FAIL` vigente.

## Docs depois do QA

Com `docs_after_qa` ligado, o plano precisa incluir a fatia `docs:openwiki/`, e `docs_gate` exige a evidência `openwiki-update` registrada pelo papel `docs`, que **não pode ser mais antiga** que a última evidência de QA, Security ou `client-agent`. Os carimbos são em segundos; no mesmo segundo, desempata a ordem de registro. Se um desses papéis rodar de novo depois do docs, o docs precisa rodar de novo.

O `docs_gate` confere a existência do check, não o status. Um `FAIL`, porém, já barra o card na exigência de não haver `FAIL` vigente, e um `NOT_RUN` passa e vira ressalva no cálculo de `outcome`.

## Worktree do card

`factory/wt.sh add FF-NNN` cria o worktree `../wt/<repositório>-FF-NNN` na branch `factory/FF-NNN`, para um card que já existe. Antes de criar, recusa se o destino existir ou se a branch já existir no clone ou no `origin`. Havendo `origin`, o script sai com código 3 sem criar nada se não conseguir consultá-lo.

Sem base informada, ele usa o `base_branch` do config. Quando a base é `origin/...`, o script a atualiza antes, e aborta se a atualização falhar. Com a base passada na linha de comando, não há atualização. Base que não resolve num commit, padrão ou explícita, também sai com código 3 sem criar nada: não há queda para `main`. Sem remoto `origin`, não há o que consultar.

`gate merge approve` e `done` recusam o worktree com mudança pendente, rastreada ou nova; o que o `.gitignore` ignora não conta. Efeito do OpenWiki sai com `wiki-clean`; o resto vai para `git stash push -u`, ou `rework` se for código do card. A conferência procura o worktree que está na branch `factory/<id>`: com HEAD destacado, no meio de um rebase ou em outra branch, a mudança pendente não é vista.

## Limpeza do OpenWiki

Ao iniciar, o OpenWiki escreve fora de `openwiki/`. `factory.py wiki-clean <id>`, com o card em `qa` ou `review` e antes do commit das páginas, desfaz no worktree do card:

- o bloco `OPENWIKI` de `CLAUDE.md` e `AGENTS.md`, preservando edição própria (um arquivo em que só o OpenWiki mexeu é revertido);
- o workflow `.github/workflows/openwiki-update.yml`, salvo se uma fatia do card o declarar: aí é conflito, para a pessoa resolver.

Sai com código 1 em conflito, sem worktree, em coluna errada ou em falha do git. O que já foi commitado não é desfeito.
