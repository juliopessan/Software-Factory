---
type: concept
title: Hooks e travas de segurança
description: O que cada hook do harness impede, como o bash_guard analisa comandos (modo principal e estrito) e detecta segredos, o que o scope_guard permite por coluna e dono, quando os guards bloqueiam ou liberam, o adaptador do Cursor e o que é conferido na proteção da main.
tags: [factory, hooks, seguranca, bash_guard, scope_guard]
sources:
  - resource: repo://.claude/hooks/bash_guard.py
  - resource: repo://.claude/hooks/scope_guard.py
  - resource: repo://.claude/settings.json
  - id: openwiki-source-98e9f8f752a06b62ef2a5030
    resource: repo://.claude/hooks/_common.py
  - id: openwiki-source-9fc84e93ec4c97311f8b8ebf
    resource: repo://.claude/hooks/dispatch_log.py
  - id: openwiki-source-796bafdffe9e476fd42e9a58
    resource: repo://.claude/hooks/prompt_guard.py
  - id: openwiki-source-bccb5d7e568efe7512be4584
    resource: repo://.claude/hooks/session_start.py
  - id: openwiki-source-71c4cf11353e86b1d9b0606d
    resource: repo://.claude/hooks/strict_allowlist.json
  - id: openwiki-source-95bf6cac12ad60bfbb05a971
    resource: repo://.cursor/hooks.json
  - id: openwiki-source-44bf4523262a46fe886d83c6
    resource: repo://.cursor/hooks/adapt.py
  - id: openwiki-source-f0713b0ddc621cc598611676
    resource: repo://docs/specs/factory-spec.md
  - id: openwiki-source-5b69920faeeea40dffc02706
    resource: repo://factory/branch_wall.py
verified:
  - by: openwiki/0.9.0
    at: 2026-12-22T23:52:20.917Z
generated: { by: "claude-code", at: "2026-12-22T23:52:20.917Z" }
---

# Hooks e travas de segurança

Os hooks aplicam por máquina o que antes era só promessa de prompt. São **defesa em profundidade**, não uma sandbox.

Do lado do servidor, a proteção vem das regras da `main` no GitHub. O `factory/branch_wall.py` confere que elas exigem pull request e os checks `identify`, `factory-tests`, `product-tests`, `workflow-lint`, `wiki-check` e `branch-protection`, e que barram force-push e a deleção da branch. Quanto às aprovações, basta o número estar declarado, e zero é aceito. Essa conferência, portanto, não garante que um merge tenha passado por revisão humana.

## Quando os guards bloqueiam

Se `factory/factory.py` não carregar, `bash_guard`, `scope_guard` e `prompt_guard` saem com código 2 e bloqueiam a chamada; o conserto é feito num terminal fora do agente. `bash_guard` e `scope_guard` também bloqueiam em erro interno. No `.claude/settings.json`, o comando de cada um dos três termina em `|| exit 2`, para que qualquer saída de erro vire bloqueio. No Cursor, os mesmos eventos usam `failClosed`.

Os três também recusam entrada ilegível: o que não for um objeto JSON é bloqueado com código 2. Isso não cobre toda situação em que um guard fica sem o que avaliar. Um objeto JSON válido, mas sem o comando ou sem o pedido, passa pelo `bash_guard` e pelo `prompt_guard` com saída 0.

Do `factory.py`, `bash_guard` e `prompt_guard` usam o padrão que reconhece segredos de formato forte. O `scope_guard` o usa para conferir as fatias do card e não lê o conteúdo que será escrito.

## bash_guard (PreToolUse em Bash)

Analisa o comando por **tokens** (`shlex`), não por regex sobre texto: aspas, escapes e concatenação são resolvidos antes das regras, e texto de mensagem não é confundido com comando. Tem dois modos:

- **principal** (sessão do orquestrador ou humano): lista negra. Comandos como `python3 -c` e scripts gerados na hora continuam possíveis;
- **estrito** (subagentes): lista de permissão. É ativado quando o payload traz `agent_id` de um agente que **não** é o `chief-of-staff`, ou quando `FACTORY_BASH_MODE=strict`.

### Permissões por papel no estrito

Todos os papéis podem usar comandos de leitura de uma lista (nos leitores de arquivo, com um conjunto fechado de opções em `strict_allowlist.json`), `git` e `gh` de consulta e `python3 factory/factory.py` com `show`, `board`, `stats`, `verify-trail` ou `scope-check`. Além disso:

- `pr-review` comenta no PR e roda `ocr delegate preview|rule`;
- `integrations` abre e edita issues, mexe em labels e assignees, comenta em issues e PRs, cria e consulta work item, abre PR em rascunho e promove o PR a pronto (`gh pr ready`);
- `builder` roda verificação local, sem watch: `tsc --noEmit`, `vitest run` e `jest` via `npx` ou `pnpm exec`, e `pytest` e `unittest` via `python3 -m`. Opções de instalação como `-y` e `--package` são recusadas, mas `npx` sem `--no-install` é aceito, então o guard não impede que o `npx` busque um pacote ausente.

Os demais papéis ficam só com a leitura.

### O que a leitura no estrito confere

O guard olha o **texto literal** dos argumentos, antes de o shell expandi-los:

- um argumento de comando de leitura que pareça nome de arquivo sensível (`.env*`, `*.pem`, `*.key`, chaves SSH, arquivos de credenciais) é recusado;
- nos leitores de arquivo, o argumento que aponta um caminho (tem `/`, começa com `.` ou existe no diretório corrente) precisa resolver, já seguidos os links simbólicos, para dentro do projeto, de `../wt`, de `/tmp` ou de `/var/tmp`. Padrões com glob são expandidos e conferidos;
- caminho que começa com `~` é recusado.

Além do texto literal, o modo estrito fecha os contornos de expansão e varredura:

- expansão de variável (`$VAR` e `${...}`) fora de aspas simples é recusada;
- o `cd` exige caminho literal cujo `realpath` fique dentro das raízes permitidas (fora da raiz de `/tmp`, de `/tmp/claude-*` e de diretórios sensíveis), e leitores sem argumento posicional validam `.`. Caminho do Windows com letra de unidade (`C:/x`) é tratado como absoluto, e `..` para na raiz da unidade (`pjoin`, também usado no modo principal);
- a leitura recursiva (`grep -r`, `rg`, `find`, `ls -R`, sem `--hidden` nem `--no-ignore`) percorre a árvore antes de liberar e recusa links para fora das raízes ou arquivos sensíveis;
- os comandos `git` de consulta conferem caminhos e revisões (`<rev>:<caminho>`), proíbem `:(...)` e globs em caminhos e restringem `git config` a `--get`/`--get-all` em chaves não sensíveis.

### Segredo no comando

O `bash_guard` recusa um comando com segredo de formato forte, procurando nos argumentos já sem aspas nem barras invertidas. Para pegar uma chave partida, cola todos os argumentos e procura os formatos fortes, exceto `sk-`. A chave `sk-` tem busca própria (`split_sk_key`), em que o quanto se junta depende de o início parecer chave ou nome comum; opção ou caminho encerra a junção, e o argumento vazio não separa pedaços. A detecção é por padrão: uma chave montada por variável ou por outro meio na hora da execução não é vista.

Limites declarados em `docs/specs/factory-spec.md`:

- `sk-refactor configuration` ainda é recusado (falso positivo);
- chave que começa como nome comum e segue só com letras passa;
- início curto e comum (como `sk-fix`) seguido de pedaços com menos de 8 caracteres passa, mesmo com dígitos;
- `sk-` sozinho seguido de pedaços curtos só com letras passa.

### Push na main

Para as formas escritas literalmente no comando, `check_push` recusa:

- `--force`, `--force-with-lease`, `--force-if-includes`, `--delete`, `--mirror`, `--prune`, `--all` e `--branches`, inclusive abreviados;
- flags curtas com `f` ou `d`, mesmo combinadas;
- refspec com `+`, com glob ou que apague uma ref remota;
- destino `main` ou `master`, escrito também como `heads/main` ou `refs/heads/main`;
- push sem refspec, ou com `HEAD`/`@`, quando a branch atual é `main`/`master` ou não pode ser determinada.

No modo principal, qualquer argumento ou refspec de `git push` e qualquer alvo de escrita (`check_write_target`) que continuem dinâmicos após expandir variáveis atribuídas no próprio comando são recusados. O estrito não permite `git push` e recusa substituição de comando.

## scope_guard (PreToolUse em Write/Edit)

O estado da Factory (`cards`, `specs`, `reports`, a trilha, o registro de despachos e o lock) não é escrito por Write/Edit nas raízes que o `scope_guard` protege: a ativa (`FACTORY_HOME` ou o `factory/` do projeto), o `factory/` do checkout principal do repositório de destino e o `factory/` do projeto. A comparação ignora maiúsculas e minúsculas, porque macOS e Windows abrem `factory/Cards` como `factory/cards`.

No modo principal, o `bash_guard` também ignora a caixa e protege o estado nos comandos de escrita que reconhece, como redirecionamentos, `rm`, `mv` e `cp`, mas só na raiz ativa (`FACTORY_HOME` ou o `factory/` do projeto).

Quando o agente está numa branch de card, o destino precisa estar dentro do próprio worktree. O contexto de card é reconhecido pela branch `factory/FF-*` ou pelo caminho de worktree em `wt/`, com ou sem prefixo no nome (`wt/FF-007` ou `wt/projeto-FF-007`). Nesse contexto só se escreve com a branch exatamente `factory/FF-NNN` e dentro das fatias: com o card em `build`, nas fatias de código; com o card em `qa`, somente nas fatias de dono `docs`. Qualquer outra coluna é bloqueada, assim como as áreas sempre proibidas (`.git` e o estado `factory/{cards,specs,reports,trail.jsonl,dispatch.jsonl,.lock}`). Código da fábrica (`factory/`), `.claude/`, `.cursor/` e `.github/` podem ser alterados por card quando declarados explicitamente nas fatias. HEAD solto também é bloqueado.

Na recusa por fatia ou por destino fora do worktree, o caminho sai sem segredo nem caractere de controle. Se essa máscara falhar, a escrita continua bloqueada e o caminho é omitido.

Fora de branch de card a escrita segue sem pedir confirmação, inclusive nos arquivos de hooks e de configuração. A confirmação humana fica no merge.

## Permissões do harness

O `.claude/settings.json` não usa `ask` (`ask: []`), permite `gh pr ready` e nega (`deny`), entre outros, `gh pr merge`, `gh pr review`, force-push e `git merge`.

A negação de leitura de `.env` cobre só a ferramenta `Read` em `./.env` e `./.env.*`. No modo principal, o `bash_guard` não checa leitura de arquivos sensíveis; essa checagem existe no estrito.

## Outros hooks

- `prompt_guard` recusa um pedido que contenha algo com formato de segredo.
- `session_start` entrega ao modelo o estado do quadro, os gates suspensos (só o `merge` aguarda uma pessoa), bloqueios (cada um com o comando de [desbloqueio](gates-and-state.md#desbloqueio) da sua origem), retentativas e alerta de trilha adulterada. Se falhar, a sessão segue.
- `dispatch_log` registra início e fim de cada subagente em `dispatch.jsonl`, usado por `factory.py stats`.

## Cursor

`.cursor/hooks/adapt.py` traduz os eventos do Cursor para `session_start`, `prompt_guard`, `bash_guard` e `scope_guard`; a política continua em `.claude/hooks/`. O adaptador não reproduz as regras `ask` e `deny` do `.claude/settings.json`: nele valem as recusas dos próprios guards.

Um evento que o adaptador não consiga ler como objeto JSON é recusado; a exceção é o `sessionStart`, que segue com o resumo do quadro. Um evento legível de um tipo que ele não trata é liberado.
