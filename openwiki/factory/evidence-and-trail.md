---
type: concept
title: Evidência, desfecho e trilha de auditoria
description: Como a Software Factory registra evidência tipada, quando uma verificação vence, como trata segredos e falhas de escopo, calcula o desfecho, gera o relatório do card e mantém uma trilha encadeada por hash.
tags: [factory, evidencia, trilha, auditoria, ingest, segredos, escopo]
sources:
  - resource: repo://factory/factory.py
verified:
  - by: openwiki/0.9.0
    at: 2026-12-22T01:01:21.711Z
generated: { by: "claude-code", at: "2026-12-21T23:47:15.222Z" }
---

# Evidência, desfecho e trilha

## Evidência tipada

Cada evidência tem um `kind`: `read` (lido no código), `ci`, `observed` (execução observada) ou `operator`. Só `ci` e `observed` contam como execução (`EXECUTED_KINDS`). `make_evidence` valida uma evidência sem efeitos colaterais: `PASS` exige `ref`; um `PASS` de `ci`/`observed` exige uma URL válida (`FAIL` e `NOT_RUN` não precisam); um papel só pode declarar `PASS` com os `kind` que lhe cabem (`ROLE_PASS_KINDS`); e um `PASS` de `product-tests` por leitura ou operador é rebaixado para `NOT_RUN`.

## Evidência vigente

`effective` fica com a última evidência de cada checagem, com estas regras:

- um `FAIL` só é substituído por quem o registrou (ou pelo chief-of-staff), para que um papel não apague a falha de outro;
- depois de um `rework` ou `replan`, o `PASS` da rodada anterior vale `NOT_RUN` até ser refeito. A exceção é o `PASS` do `integrations` (issue ou PR abertos), que não depende do código. O `product-tests` do `integrations` não entra na exceção e vence;
- o `PASS` registrado antes de o card entrar na coluna `qa` também vale `NOT_RUN` quando é de `qa`, `security`, `client-agent` ou `pr-review`, ou quando é teste do produto, de qualquer papel;
- um `FAIL` antigo continua vigente enquanto quem o registrou (ou o chief-of-staff) não registrar outro resultado.

Dois limites:

- um card que já estava em `qa` quando essa regra passou a existir não tem `qa_since`, que vale 0. Nele nada vence por ter sido feito antes da coluna `qa`, até uma nova entrada na coluna;
- um `PASS` vencido, registrado depois de um `FAIL` do mesmo papel, ainda substitui esse `FAIL`. A checagem passa a aparecer como `NOT_RUN`, e não como falha.

## Segredos

- Algo com formato forte de segredo (chaves e tokens conhecidos, chave privada, JWT) é **recusado**: num relatório de agente, em `check`, `note` e `ref` de uma evidência, num `followup` e nos argumentos da CLI. No `open`, o campo inteiro é trocado por um aviso e a triagem bloqueia o card.
- Uma atribuição com cara de senha (`password`, `passwd`, `senha`, `secret`, `token` ou `api_key` seguido de `:` ou `=` e um valor de 6 ou mais caracteres com letras e dígitos) é **mascarada** como `[removido]` antes de gravar. Vale para o relatório ingerido e para `--text`, `--reason`, `--note` e `--add` da CLI.

O mascaramento não cobre tudo. Ficam como foram escritos:

- a chave entre aspas, como no formato JSON (`"token": "..."`);
- valores só com letras ou só com dígitos;
- valores que começam com `$`, `<`, `{`, `*`, `%` ou `[`, mesmo depois de aspas;
- o que vem depois de um espaço, de aspas, de vírgula ou de ponto e vírgula no valor. Se o trecho anterior não tiver 6 caracteres com letras e dígitos, nada é mascarado;
- `files_changed`, inclusive quando um nome aparece na mensagem de violação de escopo;
- `--ref` e `--check` de `evidence` e `--url` de `delivery`.

O `open` não mascara e usa uma regra mais fraca para decidir o que é segredo: `password`, `senha`, `secret`, `token` ou `api_key` seguido de `:` ou `=` e de qualquer valor. Um texto como `token: ausente` já troca o campo inteiro pelo aviso, e a triagem bloqueia o card. `passwd` fica fora dessa regra, então `passwd: ...` sem formato forte é gravado como veio.

## Desfecho calculado

`outcome` nunca é digitado; sai da evidência vigente:

- `reprovado` se houver algum `FAIL`;
- `aceito` somente se o teste do produto (`product-tests`) estiver em `PASS` com execução observada (`ci` ou `observed`) e nenhuma checagem estiver em `NOT_RUN`;
- `aceito-com-ressalvas` em todos os outros casos. Um PR aberto ou um lint que passou no CI não provam o produto.

## Relatórios de agentes

`validate_report` e `ingest` registram o relatório estruturado de um agente: **tudo é validado antes de gravar qualquer coisa** (um relatório inválido não deixa rastro). Depois grava o card e, em seguida, as linhas da trilha; se a escrita da trilha falhar depois do `save`, card e trilha podem divergir.

O builder deve declarar `files_changed`, e o agente de docs pode declarar. A lista é conferida contra as fatias do card: as de código para o builder, a de `docs` para o agente de docs. Caminho fora delas não derruba o relatório, mas vira um `FAIL` `escopo-do-builder` ou `escopo-do-docs`. Com `docs_after_qa` ligado, o relatório do agente de docs só é aceito com o card em `qa`.

### Como uma falha de escopo sai

Reenviar uma lista limpa não basta. Quando o papel reenvia `files_changed` dentro das fatias e a falha ainda está aberta, a Factory confere a branch `factory/FF-NNN` no git (`card_changes`): o que mudou desde o ponto de partida em relação à base e, havendo worktree, as alterações locais e os arquivos novos. Se tudo estiver nas fatias, ela registra o `PASS`; se não, um novo `FAIL`. Se o git não responder ou o diff vier vazio, a falha continua.

Essa conferência tem limites:

- a base é passada ao git pelo nome abreviado do config (`base_branch`), então uma ref homônima pode ser usada no lugar;
- com worktree, um arquivo já commitado e restaurado localmente ao conteúdo de partida some do diff, embora continue nos commits;
- arquivos novos ignorados pelo git ficam fora da conferência, assim como qualquer arquivo não commitado quando não há worktree da branch;
- ela aceita qualquer fatia do card, não só as do papel que falhou;
- um agente pode declarar o check `escopo-do-*` por conta própria. O docs pode declarar `PASS` por leitura, e um `NOT_RUN` do mesmo papel também substitui o `FAIL`.

## Relatório do card

`factory.py report` grava `factory/reports/FF-NNN.md`. A seção **Evidência** mostra a evidência vigente, já com os vencimentos aplicados. Os demais registros aparecem em **Histórico substituído**, marcados como não válidos para o estado atual.

## Trilha

`trail` acrescenta uma linha por evento, encadeada por hash (HMAC se `FACTORY_TRAIL_KEY` existir), e recusa escrever se a última linha estiver corrompida. `verify_trail` detecta linha alterada, removida ou reordenada, trilha ausente com cards existentes e, com uma âncora externa, truncamento do histórico.

Essa detecção tem limites:

- sem `FACTORY_TRAIL_KEY`, o hash é um SHA-256 sem segredo. Quem reescreve a trilha e recalcula os hashes não é detectado, a menos que se informe uma âncora (`--anchor`) e o hash dela deixe de existir. A âncora não cobre uma reescrita só das linhas posteriores a ela;
- linhas sem hash, no começo do arquivo, são aceitas como antigas e só são recusadas com `--strict`.
