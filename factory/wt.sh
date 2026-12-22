#!/usr/bin/env bash
# Worktree isolado por card (paralelismo sem pisar nos arquivos de ninguem).
#   factory/wt.sh add FF-002 [base]   -> ../wt/<repo>-FF-002 na branch factory/FF-002 (base padrao: base_branch do config)
#   factory/wt.sh rm  FF-002          -> remove o worktree (a branch permanece)
# O nome do repositorio entra na pasta porque ../wt e dividida por todos os projetos vizinhos.
# Cards empilhados: passe a branch do card pai como base (ex.: factory/FF-001).
set -euo pipefail
cmd="${1:?uso: wt.sh add|rm <FF-NNN> [base]}"; card="${2:?card}"; base="${3:-}"
[[ "$card" =~ ^FF-[0-9]{3,}$ ]] || { echo "card invalido: $card" >&2; exit 2; }
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# checkout principal, mesmo se chamado de dentro de um worktree: e la que fica o estado
# git anterior ao --path-format nao falha: devolve a propria opcao na saida
common="$(git -C "$here" rev-parse --path-format=absolute --git-common-dir)" && [[ "$common" != --* ]] \
  || { echo "git nao localizou o clone principal: a fabrica exige git 2.38 ou mais novo (nada foi criado)" >&2; exit 3; }
main="$(dirname "$common")"
dest="$(dirname "$main")/wt/$(basename "$main")-$card"
branch="factory/$card"
case "$cmd" in
  add)
    python3 "$main/factory/factory.py" show "$card" >/dev/null   # o card precisa existir
    # tudo e conferido ANTES de criar a branch: falha nao deixa branch orfa
    [ ! -e "$dest" ] || { echo "ja existe: $dest (nada foi criado)" >&2; exit 3; }
    if git -C "$main" show-ref --verify --quiet "refs/heads/$branch"; then
      echo "a branch $branch ja existe neste clone (nada foi criado)" >&2; exit 3
    fi
    remote=""
    if git -C "$main" remote get-url origin >/dev/null 2>&1; then
      remote=1
      rc=0
      git -C "$main" ls-remote --exit-code --heads origin "refs/heads/$branch" >/dev/null 2>&1 || rc=$?
      case "$rc" in
        0) echo "a branch $branch ja existe no origin (nada foi criado)" >&2; exit 3 ;;
        2) ;;  # nao existe
        *) echo "nao foi possivel consultar o origin (git ls-remote saiu $rc); nada foi criado" >&2; exit 3 ;;
      esac
    fi
    if [ -z "$base" ]; then
      base="$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import factory; print(factory.config()["base_branch"])' "$main/factory")"
      if [[ -n "$remote" && "$base" == origin/* ]]; then
        # refspec explicito: em clone single-branch o fetch simples nao atualiza a referencia
        git -C "$main" fetch --quiet origin "+refs/heads/${base#origin/}:refs/remotes/$base" 2>/dev/null \
          || { echo "nao foi possivel atualizar $base; nada foi criado" >&2; exit 3; }
      fi
    fi
    # sem cair para main: o card nasceria de uma base que ninguem pediu
    if ! git -C "$main" rev-parse --verify --quiet "$base^{commit}" >/dev/null; then
      echo "a base $base nao existe neste clone; nada foi criado. Passe a base explicita (factory/wt.sh add $card main) ou corrija base_branch em factory/config.json" >&2
      exit 3
    fi
    mkdir -p "$(dirname "$dest")"
    git -C "$main" worktree add --no-track -b "$branch" "$dest" "$base"
    echo "$dest" ;;
  rm)
    # pela branch, nao pelo nome da pasta: nunca aponta para worktree de outro repositorio
    path="$(git -C "$main" worktree list --porcelain | awk -v b="branch refs/heads/$branch" '/^worktree /{p=substr($0,10)} $0==b{print p}')"
    [ -n "$path" ] || { echo "nenhum worktree deste repositorio na branch $branch" >&2; exit 3; }
    git -C "$main" worktree remove "$path" && echo "removido: $path" ;;
  *) echo "uso: wt.sh add|rm <FF-NNN> [base]" >&2; exit 2 ;;
esac
