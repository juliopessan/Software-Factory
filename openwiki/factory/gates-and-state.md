---
type: concept
title: Estados, gates e retentativas da Factory
description: As colunas do quadro, as transições permitidas, os três gates (só o de merge exige um humano), a versão vista pelo QA e a verificada, a entrega e a prova de merge, o desbloqueio de card, a regra de docs depois do QA e o worktree do card.
tags: [factory, gates, estado, transicoes, rework, unblock, docs, worktree]
sources:
  - resource: repo://factory/factory.py
  - id: openwiki-source-6e4f53f4ea0f06fbb2f98210
    resource: repo://.claude/agents/chief-of-staff.md
  - id: openwiki-source-26472d296f4280d8c7abb2bd
    resource: repo://.claude/agents/qa.md
  - id: openwiki-source-1fe463fcf07912e5cdbb5a91
    resource: repo://.claude/settings.json
  - id: openwiki-source-1b82c0f101fa113faf1a9049
    resource: repo://factory/config.json
  - id: openwiki-source-66b882b20dbeaf4b2fcf1085
    resource: repo://factory/doctor.py
  - id: openwiki-source-18b95adb85a2a4d9ee345dc5
    resource: repo://factory/wt.sh
  - id: openwiki-source-97236181b739b84862dac419
    resource: repo://tests/test_conflict_procedure.py
verified:
  - by: openwiki/0.9.0
    at: 2026-12-23T01:07:08.740Z
generated: { by: "claude-code", at: "2026-12-23T01:07:08.740Z" }
---

# Estados, gates e retentativas

Todo o estado vive em `factory/factory.py` e só muda por ele. Um card percorre as colunas `backlog, ready, build, qa, review, blocked, done`. Um card em `done` não muda mais de coluna, não recebe evidência nem issue ligada e não admite decisão de gate. A exceção é o `followup` (`cmd_followup`): ele continua aceitando abrir e fechar pendências, de propósito, para acompanhar o que só pode ser verificado depois.

## Transições

A triagem leva o card de `backlog` para `ready`, ou o bloqueia (segredo, pedido de force-push ou falta de critério observável). `cmd_move` só aceita `ready→build`, `build→qa`, `qa→review` e `review→done`; qualquer outra (inclusive pular colunas) é recusada. As voltas e saídas têm comandos próprios: `rework`, `replan` e [`unblock`](#desbloqueio).

- Ir para `build` exige o gate `implementation` aprovado e um plano com fatias.
- Ir para `qa` marca o ponto a partir do qual a verificação vale (`qa_since`) e grava a [versão vista pelo QA](#versão-vista-pelo-qa).
- Ir para `review` exige relatório de QA **e** de Security registrado na rodada atual (um `NOT_RUN` explícito vale; a omissão não), nenhuma evidência `FAIL` vigente, o [worktree limpo](#worktree-limpo) e a versão vista pelo QA. Com `docs_after_qa`, exige também a regra de docs. Grava a [versão verificada](#versão-verificada).
- Ir para `done` exige os gates `merge` e `release` aprovados, uma entrega registrada nesta rodada, nenhuma evidência `FAIL` vigente, o worktree limpo e a prova de merge. A prova é refeita, com consulta ao GitHub, se não houver prova gravada, se o card não tiver a versão verificada ou o commit dela não existir no clone, se o PR entregue for outro, se a branch local `factory/<id>` estiver em outro commit ou se o merge não for posterior a uma recusa. Card sem PR não chega a `done`. Com a branch local apagada, vale a prova gravada. `done` não repete a exigência de `ci-pr` e `cross-platform`.

## Gates

Há três gates: `implementation`, `merge` (registra o merge que uma pessoa fez no GitHub; a Factory não mescla) e `release`. Cada um só se aplica a uma coluna (`GATE_COLUMNS`): `implementation` em `ready`; `merge` e `release` em `review`. Só se suspende um gate pendente, e só se aprova ou recusa um gate suspenso. Um gate recusado bloqueia o card.

A recusa de `merge` ou `release` grava a data em `refused_at`. Nenhum comando a apaga (nem `unblock`, `rework` ou `replan`), e uma nova recusa a avança. A partir daí só vale merge **posterior** a essa data: no `unblock --pr`, no `gate merge approve` e no `done`. Data ilegível conta como não posterior. A data da recusa vem do relógio local e a do merge vem do GitHub: um relógio atrasado pode aceitar um merge feito pouco antes da recusa.

**Só o gate `merge` é humano.** Para aprová-lo ou recusá-lo, `--by` precisa ser um humano identificado: `is_human` normaliza o nome (unicode, caixa, invisíveis) e recusa o que se parece com um papel de agente; se `FACTORY_HUMANS` estiver definida, só os nomes dessa lista passam. É uma heurística sobre o nome, não autenticação: `factory.py` não verifica quem digitou o comando. A aprovação exige ainda a prova de merge; a recusa não consulta o GitHub. No `.claude/settings.json` não há `ask` no terminal (`ask: []`): em `review`, `cmd_delivery` registra a entrega antes do merge e o PR sai do rascunho (`gh pr ready`), ficando o merge no GitHub como única ação humana. Nos gates `implementation` e `release` o orquestrador registra a decisão: sem `--by`, vale o ator do comando.

## Versão vista pelo QA

Entrar em `qa` (`move qa` ou `unblock --pr`) grava `qa_sha`: o commit de `factory/<id>` ou, sem branch local, o de `origin/factory/<id>`. Sem nenhuma das duas, a entrada é recusada. A mensagem indica `git fetch origin`; `git fetch origin pull/<n>/head:factory/<id>`, se o card já entregou PR do repositório do `origin`; ou `factory/wt.sh add`, que cria a branch a partir da base, sem o código do card. Worktree fora da branch ou com mudança pendente também recusa a entrada.

No `move review`, a ponta da branch precisa ser `qa_sha`. Outra ponta só passa se `qa_sha` for ancestral dela e tudo o que mudou estiver sob `openwiki/` (`wiki_dir`, caixa exata) **e** na fatia `docs`. O resto é recusado com pedido de `rework`: código, renomeação de código para essa fatia, branch reescrita ou apagada, commit ausente do clone, falha do git ou card sem `qa_sha`.

## Versão verificada

O `move review` grava em `verified` o commit de `factory/<id>` (ou o de `origin/`). É esse commit que o `gate merge approve` e o `done` comparam com o PR mesclado, e não a ponta atual da branch. `rework`, `replan`, `unblock` que abre rodada e o bloqueio apagam `qa_sha` e `verified`.

Card sem `verified` é recusado no gate e no `done`. A saída é `rework` e nova verificação; alinhar a branch não libera.

## Entrega e prova de merge

`delivery --kind pr` exige, desta rodada e registrados com o card em `review`:

- `ci-pr` em `PASS` de kind `ci` (`product-tests` sozinho não libera);
- `cross-platform` em `PASS` de kind `ci`, ou em `NOT_RUN` com nota.

`delivery` de `pr` e `draft-pr` só aceita URL de PR do repositório do `origin`. Sem `origin` no GitHub, recusa. `draft-pr` não exige CI para ser registrado. O `gate merge approve`, porém, exige os dois checks sempre que há PR entregue na rodada, inclusive `draft-pr`. O CLI prova só que a `ref` é uma URL válida: não confere o SHA nem a conclusão da execução.

`gate merge approve` recusa primeiro o [worktree fora da branch ou com mudança pendente](#worktree-limpo). Depois, `require_merged` só aprova se:

- há PR entregue nesta rodada, do repositório do `origin`;
- o card tem a versão verificada e **o commit dela existe no clone**, mesmo quando é o próprio head mesclado;
- o GitHub (consultado pelo `gh`) mostra o PR mesclado por uma pessoa (não bot, não nome de agente, dentro de `FACTORY_HUMANS` se definida), e `--by` é o login de quem mesclou;
- o PR não vem de fork, e a branch dele tem o id do card como segmento (`factory/FF-009`, `fix/FF-009-r2`; título não conta);
- o head mesclado é a versão verificada ou tem o mesmo conteúdo (abaixo);
- a branch local `factory/<id>`, se existir, está na versão verificada ou no head mesclado;
- o merge é posterior à última recusa de `merge` ou `release`, se houve.

Sem resposta do GitHub, a aprovação é recusada. Commit verificado ausente pede `git fetch origin` e `git fetch origin pull/<n>/head` no clone que verificou o card; se o commit se perdeu, `rework`.

### Comparação de conteúdo

Com SHA diferente do verificado ("Update branch" ou rebase), o PR só é aceito se o head mesclado for exatamente o código verificado aplicado sobre a base do PR. A base é o merge-base do primeiro pai do merge commit com o head. A árvore de `git merge-tree --write-tree` precisa ser igual à do head. O comando só calcula: não mescla nem muda branch, índice ou worktree. Árvore diferente, conflito, mudança vazia, head que já estava na base ou cálculo impossível recusam. Sem os commits no clone, o CLI pede os `git fetch`. As chamadas git ignoram `refs/replace`.

A recusa por divergência mostra os dois SHAs e os comandos. Se o PR mesclado está certo: `rework`, alinhar a branch (backup `backup/<id>-<sha>`, fetch do head do PR, `switch`), verificar de novo e registrar `delivery` do mesmo PR. Sem tentativa de `rework` sobrando, o card bloqueia e uma pessoa usa `unblock --pr`. Se falta código do card no PR, abra outro PR.

Limites: a prova não mostra que a base nova e o card funcionam juntos, e o CLI não confere de qual SHA são o relatório de QA e o `ci-pr`.

### Git 2.38

A fábrica exige git 2.38 ou mais novo. O `doctor.py` acusa erro com git menor. As falhas do git em `merge-tree` e na listagem de worktrees citam a versão exigida quando a local é menor ou ilegível. O `wt.sh` para, sem criar nada, quando o git não localiza o clone principal.

### cross-platform

É um só check para macOS e Windows, fora dos checks obrigatórios do GitHub. O orquestrador lê a conclusão de **cada job**, nunca a da run, que fica verde pelo `continue-on-error`:

- os dois verdes: `PASS`;
- um falhou: `FAIL`;
- nenhum falhou e um não rodou: `NOT_RUN`, com nota dizendo qual. Job ainda na fila depois dos obrigatórios, ou encerrado sem runner (aparece como `fail`, mas sem nenhum passo), também é `NOT_RUN`.

Em PR só de produto os jobs são pulados, e o registro é `NOT_RUN` com a nota "PR so de produto".

É registrado em `qa` e de novo em `review`, para o SHA final. Depois de um `FAIL` registrado em `qa` ou `review` na rodada, só um `PASS` `ci` registrado em `review` libera: um `NOT_RUN` posterior não desfaz a falha. Um `FAIL` de `review` continua vigente após o `rework`, então o resultado do commit novo é registrado ainda em `qa`.

## Retentativas e rodada nova

`cmd_rework` devolve um card de `qa` ou `review` para `build` com o motivo, no máximo `MAX_ATTEMPTS` (2) vezes; a terceira bloqueia o card. Recusa que manda `rework` sem tentativa sobrando mostra também o `unblock` que vem depois.

Pela régua dos agentes (regra de prompt, não trava do CLI), `FAIL` e `rework` exigem achado `blocker` ou `high` real com caso concreto que reproduz, critério de aceite não cumprido (que conta como `high`) ou check obrigatório da CI vermelho; `medium`, `low` e `info` viram pendência (`followup`).

`cmd_replan` serve para quando falta uma fatia no plano: leva o card de `build` ou `qa` de volta a `ready`, exige `--reason`, devolve o gate `implementation` a pendente, guarda o plano antigo em `replans` e limpa as fatias. É preciso aprovar o gate de novo e rodar `plan` com as fatias completas. Depois de excedido o limite de retentativas, `replan` em `qa` é recusado, com ou sem `FAIL`: use `rework`.

`rework`, `replan` e os desbloqueios que mudam o código ou pedem nova verificação abrem uma **rodada nova**: os gates `merge` e `release` voltam a pendente e o `PASS` já registrado passa a valer `NOT_RUN` até ser refeito. A exceção é o `PASS` do `integrations` que não seja teste do produto. O `FAIL` continua vigente.

A rodada nova também descarta a prova de merge, `qa_sha` e `verified`, e as entregas anteriores ficam só como histórico. Com o PR ainda aberto, registre `delivery` de novo com ele; com o PR já mesclado e código novo, entregue outro PR.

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
- Destino `build` ou `qa` é recusado quando um card em `build`, `qa` ou `review` ocupa caminho das fatias (a fatia `docs` não conta). A recusa diz o caminho, o card e a coluna.

**Saída `--pr`.** Antes de consultar o GitHub, o CLI recusa worktree fora da branch ou com mudança pendente. Depois faz as conferências da [prova de merge](#entrega-e-prova-de-merge), sem exigir entrega registrada, mas sem comparação de conteúdo: a branch **local** `factory/<id>` precisa estar no head mesclado. O card vai a `qa` e grava `qa_sha`. Não conta no teto de voltas a `build`. Bloqueado por recusa de gate sem `refused_at` gravado, `--pr` é recusado. Em `qa`, o card segue o ciclo: QA, Security, docs, `review`, `delivery` e os gates. Nada pode ser commitado em `factory/<id>` depois disso, ou o commit fica fora do PR mesclado: o agente de docs só lê e relata.

**Recusa antiga sem data.** Num card recusado sem `refused_at`, o `unblock` sem `--pr` grava a data atual, e só vale merge posterior.

**Limite.** Sem `--pr`, o `--by` é declarativo: o CLI só confere se o nome parece de pessoa. A regra do orquestrador é rodar o comando depois de a pessoa responder na sessão, com a resposta em `--reason`.

**Histórico.** Cada desbloqueio entra em `unblocks` no card (origem, destino, motivo, decisor, motivo do bloqueio, texto anterior mascarado, PR e data) e na trilha como `unblocked`. Nenhuma evidência é apagada.

## Conflito com a base

Sem merge e sem force-push. São passos do orquestrador (etapa 7 do `chief-of-staff.md`), não um comando de `factory.py`:

1. Com o card fora de `build`, commite o pendente e abra rodada nova: `replan` em `qa` (não gasta tentativa) ou `rework` em `review` (gasta uma).
2. No worktree do card, renomeie a branch para `backup/<id>-rN`, recrie `factory/<id>` a partir de `origin/<base>` com `switch --no-overwrite-ignore` e reaplique as mudanças com `git apply --3way`. Se o `switch` recusar por arquivo ignorado, mova o arquivo para fora do worktree, sem apagar, e repita. Se um arquivo apagado na base fizer o `apply` recusar o patch inteiro, repita com `--exclude=<arquivo>` e o dono da fatia decide se o recupera do backup.
3. O dono da fatia resolve os conflitos. Página de `openwiki/` fica com a versão da base (`checkout --ours`) e o `docs` a refaz.
4. Envie para `fix/<id>-rN` e abra um PR em rascunho novo, que substitui o anterior. Todo push seguinte usa o mesmo refspec, e CI, QA e Security valem para o commit novo.

`tests/test_conflict_procedure.py` confere que o texto traz esses comandos e os executa com git real e um `origin` local. Ele também cobre o PR atualizado por rebase: mesmo conteúdo é aceito; com commit local a mais, a recusa traz comandos, que o teste executa.

## Verificação que vence

Além da rodada nova, a entrada na coluna `qa` faz vencer o que foi verificado antes dela: o `PASS` de `qa`, `security`, `client-agent`, `pr-review` e o de teste do produto passam a valer `NOT_RUN`, porque não viram o código entregue.

O `review_gate` só procura os relatórios de QA e Security na evidência registrada depois do início da rodada, que é o mais recente entre o último início de rodada nova e a última entrada em `qa`.

Limites:

- um card que já estava em `qa` sem `qa_since` precisa registrar de novo os relatórios de QA e Security; sem `qa_sha`, o `move review` ainda recusa e pede `rework`;
- uma verificação registrada fora de `qa`/`review` ou um `NOT_RUN` não apagam um `FAIL` vigente.

## Docs depois do QA

Com `docs_after_qa` ligado, o plano precisa incluir a fatia `docs:openwiki/`, e `docs_gate` exige a evidência `openwiki-update` registrada pelo papel `docs`, que **não pode ser mais antiga** que a última evidência de QA, Security ou `client-agent`. Os carimbos são em segundos; no mesmo segundo, desempata a ordem de registro. Se um desses papéis rodar de novo depois do docs, o docs precisa rodar de novo.

O `docs_gate` confere a existência do check, não o status. Um `FAIL`, porém, já barra o card na exigência de não haver `FAIL` vigente, e um `NOT_RUN` passa e vira ressalva no cálculo de `outcome`.

As páginas precisam estar commitadas na branch antes do `move review`, e só elas podem ter mudado depois da entrada em `qa`.

## Worktree do card

`factory/wt.sh add FF-NNN` cria o worktree `../wt/<repositório>-FF-NNN` na branch `factory/FF-NNN`, para um card que já existe. Antes de criar, recusa (código 3) se o destino existir, se a pasta de destino foi apagada mas segue registrada, ou se a branch já existir no clone ou no `origin`. Para pasta apagada ou branch local existente, a mensagem traz os comandos que seguem sem apagar branch nem commit (com `git branch backup/...` antes, se o commit só existia no HEAD destacado dela). Havendo `origin`, o script sai com código 3 sem criar nada se não conseguir consultá-lo. Se o `git worktree add` falhar depois de criar a branch, ela fica, e a mensagem avisa.

Sem base informada, ele usa o `base_branch` do config. Quando a base é `origin/...`, o script a atualiza antes, e aborta se a atualização falhar. Com a base passada na linha de comando, não há atualização. Base que não resolve num commit, padrão ou explícita, também sai com código 3 sem criar nada: não há queda para `main`. Sem remoto `origin`, não há o que consultar.

Nas mensagens do `wt.sh`, caminho com credencial ou caractere de controle sai mascarado, e o motivo do erro é mantido.

## Worktree limpo

`move qa`, `move review`, `unblock --pr`, `gate merge approve` e `done` recusam o worktree do card fora de `factory/<id>` (HEAD destacado, rebase ou outra branch), limpo ou sujo. Recusam também mudança pendente, rastreada ou nova; o que o `.gitignore` ignora não conta.

É worktree do card: a pasta cujo nome termina no id (nunca o clone principal só pelo nome), a que tem rebase da branch em andamento, ou a que está em HEAD destacado na ponta dela (este último só quando nenhum outro worktree tem a branch).

A saída depende do estado:

- **Operação parada** (rebase, merge, cherry-pick, revert, `git am` ou entrada não mesclada): a mensagem só pede para terminar ou abortar a operação, resolver os conflitos e repetir.
- **Branch em checkout em outro worktree:** a pasta extra sai do caminho com `git worktree move <pasta> <pasta>-extra`, que não apaga nada; se ela estiver travada, `git worktree unlock` vem antes do `move`.
- **Demais casos:** `git stash push -u`, se houver pendência, e `git switch --no-overwrite-ignore`, que recusa sobrescrever arquivo ignorado.

Nos dois últimos, commit fora de toda branch, remote e tag ganha antes `git branch backup/<id>-<sha>`. Pasta registrada e apagada: a mensagem pede `git worktree remove <pasta>`, com `git worktree unlock` antes, se travada.

Num comando sugerido, caminho com credencial ou caractere de controle vira o marcador `<pasta do worktree>`, a trocar pelo que `git worktree list` mostra.

Com mudança pendente na branch certa, a saída é o commit (em `qa` e `review`), o `stash` (em `unblock --pr`, gate e `done`), o `wiki-clean` para efeito do OpenWiki ou o `rework` para código do card, conforme a etapa.

## Limpeza do OpenWiki

Ao iniciar, o OpenWiki escreve fora de `openwiki/`. `factory.py wiki-clean <id>`, com o card em `qa` ou `review` e antes do commit das páginas, desfaz no worktree do card:

- o bloco `OPENWIKI` de `CLAUDE.md` e `AGENTS.md`, preservando edição própria (um arquivo em que só o OpenWiki mexeu é revertido);
- o workflow `.github/workflows/openwiki-update.yml`, salvo se uma fatia do card o declarar: aí é conflito, para a pessoa resolver.

Sai com código 1 em conflito, sem worktree, com a pasta apagada, em coluna errada ou em falha do git. O que já foi commitado não é desfeito.
