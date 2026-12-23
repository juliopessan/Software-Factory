---
type: concept
title: Evidência, desfecho e trilha de auditoria
description: Como a Software Factory registra evidência tipada, quando uma verificação vence, como trata segredos e falhas de escopo, calcula o desfecho, gera o relatório do card e mantém uma trilha encadeada por hash.
tags: [factory, evidencia, trilha, auditoria, ingest, segredos, escopo]
sources:
  - resource: repo://factory/factory.py
verified:
  - by: openwiki/0.9.0
    at: 2026-12-22T23:52:20.917Z
generated: { by: "claude-code", at: "2026-12-22T23:52:20.917Z" }
---

# Evidência, desfecho e trilha

## Evidência tipada

Cada evidência tem um `kind`: `read` (lido no código), `ci`, `observed` (execução observada) ou `operator`. Só `ci` e `observed` contam como execução (`EXECUTED_KINDS`). `make_evidence` valida uma evidência sem efeitos colaterais: `ref` com cara de credencial é recusada; `check` é mascarado; `PASS` exige `ref`; um `PASS` de `ci`/`observed` exige uma URL válida (`FAIL` e `NOT_RUN` não precisam); um papel só pode declarar `PASS` com os `kind` que lhe cabem (`ROLE_PASS_KINDS`); e um `PASS` de `product-tests` por leitura ou operador é rebaixado para `NOT_RUN`.

## Evidência vigente

`effective` fica com a última evidência de cada checagem, com estas regras:

- um `FAIL` só é substituído por quem o registrou (ou pelo chief-of-staff), para que um papel não apague a falha de outro. Um `NOT_RUN` do mesmo papel não o desfaz, nem uma verificação registrada fora de `qa`/`review`;
- depois de uma rodada nova (`rework`, `replan` ou um [`unblock`](gates-and-state.md#desbloqueio) que mude o código ou o exija verificar de novo), o `PASS` da rodada anterior vale `NOT_RUN` até ser refeito. A exceção é o `PASS` do `integrations` (issue ou PR abertos), que não depende do código. O `product-tests` do `integrations` não entra na exceção e vence;
- o `PASS` registrado antes de o card entrar na coluna `qa` também vale `NOT_RUN` quando é de `qa`, `security`, `client-agent` ou `pr-review`, ou quando é teste do produto, de qualquer papel;
- um `FAIL` antigo continua vigente enquanto quem o registrou (ou o chief-of-staff) não registrar outro resultado.

Dois limites:

- um card antigo, que já estava em `qa` sem `qa_since`, conta esse valor como 0: nada vence por ter sido feito antes da coluna. Isso dura só até o primeiro `move review`, que é recusado: `review_gate` grava `qa_since` naquele ponto e exige que QA **e** Security registrem os relatórios de novo. A partir daí, o `PASS` anterior de `qa`, `security`, `client-agent`, `pr-review` e de teste do produto vale `NOT_RUN`. Registrar de novo não basta: sem `qa_sha`, o `move review` ainda recusa e exige `rework` e [nova verificação](gates-and-state.md#versão-vista-pelo-qa);
- um `PASS` vencido do mesmo papel ainda substitui um `FAIL` anterior quando foi registrado em `qa`/`review`, ou quando não é de verificação nem de teste do produto. A checagem passa a aparecer como `NOT_RUN`, e não como falha.

## Segredos

- Algo com formato forte de segredo (chaves e tokens conhecidos, chave privada, JWT) é **recusado**: num relatório de agente, em `check`, `note` e `ref` de uma evidência, num `followup` e nos argumentos da CLI. No `open`, o campo inteiro é trocado por um aviso e a triagem bloqueia o card.
- **Credencial em referência é recusada**: `ref` (evidência e relatório) e `--url` de `delivery` não aceitam `usuario:senha@host`, parâmetro de URL com nome sensível (inclusive `sig` e `signature`) nem atribuição com cara de senha, mesmo codificados com `%`.
- **Em texto, é mascarado** como `[removido]`: a atribuição com cara de senha (`password`, `passwd`, `senha`, `secret`, `token` ou `api_key`, com ou sem aspas, seguido de `:` ou `=` e um valor de 6 ou mais caracteres com letras e dígitos), o `usuario:senha@` de uma URL e o valor de parâmetro de URL com nome sensível. Vale para o relatório ingerido, para `check` e para `--text`, `--reason`, `--note`, `--add` e `--by` da CLI (em todo comando que os aceite). Caminhos citados numa violação de escopo também saem mascarados.

O mascaramento não cobre tudo. Numa atribuição, ficam como foram escritos:

- valores só com letras ou só com dígitos;
- valores que começam com `$`, `<`, `{`, `*`, `%` ou `[`, mesmo depois de aspas;
- o que vem depois de um espaço, de aspas, de vírgula ou de ponto e vírgula no valor. Se o trecho anterior não tiver 6 caracteres com letras e dígitos, nada é mascarado.

Numa URL, o `usuario@host` sem `:` não é tratado como credencial.

O `open` não mascara e usa uma regra mais larga para decidir o que é segredo: qualquer um daqueles nomes seguido de `:` ou `=` e de qualquer valor. Um texto como `token: ausente` já troca o campo inteiro pelo aviso, e a triagem bloqueia o card.

### Nomes de arquivo e caminhos nas recusas

Os nomes pendentes citados numa recusa passam por uma regra própria (`pending_name`), mais larga que a do texto. Nome com formato forte de segredo é trocado inteiro. O que vem atribuído a um campo com cara de senha sai como `[removido]` até o fim do nome. Caractere de controle, quebra de linha e byte não UTF-8 saem como escape. É uma heurística.

Caminho de worktree que essa regra mudaria não aparece num comando sugerido: ver [Worktree limpo](gates-and-state.md#worktree-limpo).

## Desfecho calculado

`outcome` nunca é digitado; sai da evidência vigente:

- `reprovado` se houver algum `FAIL`;
- `aceito` somente se o teste do produto (`product-tests`) estiver em `PASS` com execução observada (`ci` ou `observed`) e nenhuma checagem estiver em `NOT_RUN`;
- `aceito-com-ressalvas` em todos os outros casos. Um PR aberto ou um lint que passou no CI não provam o produto.

## Relatórios de agentes

`validate_report` e `ingest` registram o relatório estruturado de um agente: **tudo é validado antes de gravar qualquer coisa** (um relatório inválido não deixa rastro). Depois grava o card e, em seguida, as linhas da trilha; se a escrita da trilha falhar depois do `save`, card e trilha podem divergir.

O builder deve declarar `files_changed`, e o agente de docs pode declarar. A lista é conferida contra as fatias do card: as de código para o builder, a de `docs` para o agente de docs. Caminho fora delas não derruba o relatório, mas vira um `FAIL` `escopo-do-builder` ou `escopo-do-docs`. Com `docs_after_qa` ligado, o relatório do agente de docs só é aceito com o card em `qa`.

### Como uma falha de escopo sai

Reenviar uma lista limpa não basta. Quando o papel reenvia `files_changed` dentro das fatias e a falha ainda está aberta, a Factory confere a branch `factory/FF-NNN` no git (`card_changes`): a união dos commits desde o ponto de partida em relação à base e, havendo worktree, do índice, da árvore de trabalho e dos arquivos novos. A base e a branch são resolvidas para SHA. Se não sobrar violação, ela registra o `PASS`; se sobrar, um novo `FAIL`. Se o git não responder ou o diff vier vazio, a falha continua.

Um caminho que já violou o escopo e continua na branch é perdoado quando:

- o plano atual o permite **ao papel que falhou** (por exemplo, depois de um `replan`);
- um `openwiki-update` em `PASS` do docs, posterior à falha, declara a mesma página em `files_changed`;
- o chief-of-staff registra uma substituição da checagem.

`escopo-do-*` é reservado à Factory: um relatório de agente não pode declará-lo, e `evidence` só o aceita com o ator chief-of-staff (`--actor` é declarativo).

Limite: arquivos novos ignorados pelo git ficam fora da conferência, assim como qualquer arquivo não commitado quando não há worktree da branch.

## Aviso de despacho

Depois de gravar um relatório, `ingest` procura em `dispatch.jsonl` um despacho do mesmo papel desde a abertura do card ou o último `rework`, `replan` ou `unblock`. Sem ele, ou sem o arquivo no host, o retorno traz `warnings`, a CLI imprime `AVISO:` no stderr e a trilha recebe `dispatch_missing`. O aviso **nunca bloqueia**, e o driver headless pode recebê-lo mesmo sendo legítimo.

## Relatório do card

`factory.py report` grava `factory/reports/FF-NNN.md`. A seção **Evidência** mostra a evidência vigente, já com os vencimentos aplicados. Os demais registros aparecem em **Histórico substituído**, marcados como não válidos para o estado atual.

## Trilha

`trail` acrescenta uma linha por evento, encadeada por hash (HMAC se `FACTORY_TRAIL_KEY` existir), e recusa escrever se a última linha estiver corrompida. O desbloqueio entra como `unblocked`, com o decisor como ator e o detalhe `origem->destino: motivo`; ele não apaga evidência. `verify_trail` detecta linha alterada, removida ou reordenada, trilha ausente com cards existentes e, com uma âncora externa, truncamento do histórico.

Essa detecção tem limites:

- sem `FACTORY_TRAIL_KEY`, o hash é um SHA-256 sem segredo. Quem reescreve a trilha e recalcula os hashes não é detectado, a menos que se informe uma âncora (`--anchor`) e o hash dela deixe de existir. A âncora não cobre uma reescrita só das linhas posteriores a ela;
- linhas sem hash, no começo do arquivo, são aceitas como antigas e só são recusadas com `--strict`.
