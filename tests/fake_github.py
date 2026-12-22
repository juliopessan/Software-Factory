"""GitHub simulado para os testes: troca so pr_on_github, entao require_merged roda de verdade."""
from unittest import mock

import factory as F


def install(testcase, by="joana", **campos):
    """PR mesclado por `by`; o titulo cita os cards abertos. `campos` sobrescreve a resposta."""
    def answer(url):
        ids = " ".join(sorted(p.stem for p in F.CARDS.glob("*.json")))
        return {"state": "MERGED", "mergedAt": "2026-12-22T12:00:00Z",
                "mergedBy": {"login": by, "is_bot": False},
                "headRefName": "factory/teste", "title": f"teste [{ids}]", **campos}

    patcher = mock.patch.object(F, "pr_on_github", side_effect=answer)
    fake = patcher.start()
    testcase.addCleanup(patcher.stop)
    return fake
