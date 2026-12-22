"""GitHub simulado para os testes: install troca so pr_on_github, entao require_merged roda de verdade."""
from unittest import mock

import factory as F


def origin(testcase, repo="o/r"):
    """Simula a leitura do remote origin (as URLs de PR dos testes sao de o/r)."""
    patcher = mock.patch.object(F, "origin_repo", return_value=repo)
    patcher.start()
    testcase.addCleanup(patcher.stop)


def install(testcase, by="joana", **campos):
    """PR mesclado por `by`, na branch do ultimo card aberto. `campos` sobrescreve a resposta."""
    def answer(url):
        card = max((p.stem for p in F.CARDS.glob("*.json")), default="")
        return {"state": "MERGED", "mergedAt": "2026-12-22T12:00:00Z",
                "mergedBy": {"login": by, "is_bot": False},
                "headRefName": f"factory/{card}", "baseRefName": "main", **campos}

    patcher = mock.patch.object(F, "pr_on_github", side_effect=answer)
    fake = patcher.start()
    testcase.addCleanup(patcher.stop)
    return fake
