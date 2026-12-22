"""FF-014, parte 2: comparacao de conteudo com o PR mesclado, com git real. O clone 'gh' faz o papel do
GitHub: atualiza a branch do PR e mescla (merge, squash ou rebase-merge)."""
import os
import re
import shlex
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "factory"))
sys.path.insert(0, str(ROOT / "tests"))
import factory as F  # noqa: E402
from test_conflict_procedure import GitRepos  # noqa: E402
from test_factory_ff009 import PR, RUN  # noqa: E402
from test_factory_unblock import Blocked  # noqa: E402

# as leituras reais, antes que o fake_github do Base as troque
REAL = {name: getattr(F, name) for name in ("branch_sha", "worktree_changes", "same_change")}

LINES = [f"linha{n} = {n}\n" for n in range(1, 21)]
BASE = "".join(LINES)
ADDED = "if linha2:\n    linha2 = 3\n    linha2 += 1\n"
CARD_A = BASE.replace(LINES[1], LINES[1] + ADDED)


class Scenario(GitRepos):
    """PR de dois commits na branch do card; `publish` e `merge` acontecem no clone 'gh'."""
    cid = "FF-900"

    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, self.env, clear=True)  # o git da fabrica tambem sem config global
        env.start()
        self.addCleanup(env.stop)
        self.patch("REPO", self.repo)
        self.patch("origin_repo", mock.Mock(return_value="o/r"))
        for name, real in REAL.items():
            self.patch(name, real)

    def patch(self, name, value):
        patcher = mock.patch.object(F, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def start(self):
        self.branch_name = f"factory/{self.cid}"
        self.commit(self.repo, {"a.py": BASE}, "base")
        self.git(self.repo, "push", "-q", "origin", "main")
        self.git(self.repo, "worktree", "add", "-q", "-b", self.branch_name, str(self.wt))
        self.commit(self.wt, {"a.py": CARD_A}, "card 1")
        self.local = self.commit(self.wt, {"b.py": "card\n"}, "card 2")
        self.git(self.wt, "push", "-q", "origin", self.branch_name)
        self.gh = self.tmp / "gh"
        self.git(self.tmp, "clone", "-q", "-c", "core.autocrlf=false", "-b", "main", str(self.bare), str(self.gh))

    def move_main(self, files=None):
        self.git(self.gh, "switch", "-q", "main")
        self.commit(self.gh, files or {"c.py": "base\n"}, "base andou")

    def publish(self, how="keep", extra=None):
        """Head do PR: como o card deixou ('keep'), 'Update branch' ('update') ou com rebase ('rebase')."""
        self.git(self.gh, "switch", "-q", "-C", "pr", f"origin/{self.branch_name}")
        if how == "update":
            self.git(self.gh, "merge", "-q", "--no-ff", "main", "-m", "update branch")
        elif how == "rebase":
            self.git(self.gh, "rebase", "-q", "main")
        if extra:
            self.commit(self.gh, extra, "commit no PR")
        self.head = self.git(self.gh, "rev-parse", "HEAD").strip()
        self.git(self.gh, "push", "-q", "origin", "HEAD:refs/pull/1/head")

    def merge(self, method="merge"):
        self.git(self.gh, "switch", "-q", "main")
        commits = self.git(self.gh, "rev-list", "main..pr").split()
        if method == "merge":
            self.git(self.gh, "merge", "-q", "--no-ff", "pr", "-m", "merge do PR")
        elif method == "squash":
            self.git(self.gh, "merge", "-q", "--squash", "pr")
            self.git(self.gh, "commit", "-q", "-m", "squash do PR")
        else:  # o GitHub sempre reescreve os commits no rebase-merge
            with mock.patch.dict(self.env, {"GIT_COMMITTER_NAME": "github"}):
                self.git(self.gh, "cherry-pick", "main..pr")
        self.git(self.gh, "push", "-q", "origin", "main")
        self.merge_oid = self.git(self.gh, "rev-parse", "HEAD").strip()
        body = {"state": "MERGED", "mergedAt": "2999-01-01T00:00:00Z",
                "mergedBy": {"login": "joana", "is_bot": False}, "headRefName": self.branch_name,
                "headRefOid": self.head, "baseRefName": "main", "isCrossRepository": False,
                "commits": [{"oid": c} for c in commits], "mergeCommit": {"oid": self.merge_oid}}
        self.patch("pr_on_github", mock.Mock(return_value=body))

    def fetch(self):
        self.git(self.repo, "fetch", "-q", "origin")
        self.git(self.repo, "fetch", "-q", "origin", "pull/1/head")

    def pr(self, how="keep", method="merge", extra=None, main=None):
        self.start()
        self.move_main(main)
        self.publish(how, extra)
        self.merge(method)
        self.fetch()

    def proof(self, **kwargs):
        card = {"id": self.cid, "delivery": [{"kind": "pr", "url": PR}], "column": "review"}
        return F.require_merged(card, **kwargs)

    def refusal(self, **kwargs):
        with self.assertRaises(F.FactoryError) as ctx:
            self.proof(**kwargs)
        return str(ctx.exception)

    def run_message(self, message):
        """Executa, na ordem, os comandos git entre crases da mensagem."""
        commands = [c for c in re.findall(r"`([^`]+)`", message) if c.startswith("git ")]
        for command in commands:
            self.git(self.repo, *shlex.split(command)[1:])
        return commands

    def rev(self, ref):
        return self.git(self.repo, "rev-parse", ref).strip()


class TestSameContent(Scenario):
    def accepted(self):
        self.assertNotEqual(self.local, self.head)
        self.assertEqual(self.proof()["commit"], self.local)
        self.assertIn("nao contem o codigo atual", self.refusal(exact=True))

    def test_clean_rebase(self):
        self.pr("rebase")
        self.accepted()

    def test_clean_update_branch(self):
        self.pr("update")
        self.accepted()

    def test_squash(self):
        self.pr("rebase", "squash")
        self.accepted()

    def test_rebase_merge_of_two_commits(self):
        self.pr("rebase", "rebase")
        # o primeiro pai e o outro commit do PR reescrito, nao a base de antes do merge
        self.assertEqual(self.git(self.repo, "log", "-1", "--format=%s", f"{self.merge_oid}^1").strip(), "card 1")
        self.accepted()

    def test_rebase_merge_sees_a_change_in_the_first_commit(self):
        self.pr("rebase", "rebase")
        self.commit(self.wt, {"a.py": CARD_A.replace("+= 1", "+= 2")}, "local difere no primeiro commit")
        self.assertIn("nao contem o codigo atual", self.refusal())

    def test_base_change_far_from_the_card_lines(self):
        self.pr("update", main={"a.py": BASE.replace(LINES[18], "novo = 0\n" + LINES[18])})
        self.accepted()

    def assert_diverged(self):
        message = self.refusal()
        for part in ("nao contem o codigo atual", self.local[:12], self.head[:12],
                     f"git diff {self.local[:12]} {self.head[:12]}", f"rework {self.cid}", "abra outro PR"):
            self.assertIn(part, message)

    def test_extra_commit_in_the_head(self):
        for method in ("merge", "squash"):
            with self.subTest(method=method):
                self.setUp()
                self.pr("keep", method, extra={"d.py": "extra\n"})
                self.assert_diverged()

    def test_indentation_only(self):
        self.pr("update", extra={"a.py": CARD_A.replace("    linha2 += 1", "linha2 += 1")})
        self.assert_diverged()

    def test_indentation_only_in_a_base_line_the_card_did_not_touch(self):
        self.pr("update", extra={"a.py": CARD_A.replace(LINES[14], "    " + LINES[14])})
        self.assert_diverged()

    def test_empty_diff_on_both_sides(self):
        self.start()
        self.git(self.wt, "revert", "--no-edit", "HEAD~2..HEAD")  # o card se desfaz por inteiro
        self.local = self.git(self.wt, "rev-parse", "HEAD").strip()
        self.git(self.wt, "push", "-q", "origin", self.branch_name)
        self.git(self.gh, "fetch", "-q", "origin")  # o clone 'gh' e anterior ao revert
        self.move_main()
        self.publish("update")
        self.merge()
        self.fetch()
        for sha in (self.local, self.head):
            fork = self.git(self.repo, "merge-base", f"{self.merge_oid}^1", sha).strip()
            self.assertEqual(self.git(self.repo, "diff", fork, sha), "")
        self.assert_diverged()

    def test_without_local_branch_or_worktree_the_commands_are_omitted(self):
        self.pr("keep", extra={"d.py": "extra\n"})
        self.git(self.repo, "worktree", "remove", "--force", str(self.wt))
        message = self.refusal()
        self.assertIn(f"backup/{self.cid}-{self.local[:12]}", message)
        self.assertNotIn(" switch ", message)
        self.git(self.repo, "branch", "-D", self.branch_name)
        message = self.refusal()
        self.assertNotIn("branch -m", message)
        self.assertIn(f"git fetch origin pull/1/head:{self.branch_name}", message)

    def test_missing_objects_ask_for_the_fetch(self):
        self.start()
        self.move_main()
        self.publish("update")
        self.merge()
        message = self.refusal()
        self.assertEqual(self.run_message(message), ["git fetch origin", "git fetch origin pull/1/head"])
        self.assertEqual(self.proof()["commit"], self.local)

    def test_two_rounds_of_backup(self):
        self.pr("keep", extra={"d.py": "extra\n"})
        first = self.local
        self.run_message(self.refusal())
        self.assertEqual(self.rev(self.branch_name), self.head)
        second = self.commit(self.wt, {"e.py": "de novo\n"}, "de novo")
        self.run_message(self.refusal())
        self.assertEqual(self.proof()["commit"], self.head)
        self.assertEqual([self.rev(f"backup/{self.cid}-{s[:12]}") for s in (first, second)], [first, second])


class TestMessageCommandsCloseTheCard(Scenario, Blocked):
    def setUp(self):
        Blocked.setUp(self)
        Scenario.setUp(self)

    def to_done(self, cid):
        self.verified(cid)
        self.assertEqual(self.run_cli("move", cid, "review"), 0)
        for check in ("ci-pr", "cross-platform"):
            self.run_cli("evidence", cid, "--check", check, "--status", "PASS", "--kind", "ci", "--ref", RUN)
        self.assertEqual(self.run_cli("delivery", cid, "--kind", "pr", "--url", PR), 0)
        for gate in ("merge", "release"):
            self.run_cli("gate", cid, gate, "suspend")
            self.assertEqual(self.run_cli("gate", cid, gate, "approve", "--by", "joana"), 0)
        self.assertEqual(self.run_cli("move", cid, "done"), 0)

    def test_blocked_exact_then_second_unblock(self):
        cid = self.cid = self.at_limit()
        self.pr("update")
        args = ("unblock", cid, "--reason", "r", "--pr", PR, "--by", "joana")
        message = self.err(*args)  # commit intermediario da lista do PR: exact recusa
        for part in ("nao contem o codigo atual", self.local[:12], self.head[:12], "repita o unblock"):
            self.assertIn(part, message)
        for part in ("git diff", "rework"):
            self.assertNotIn(part, message)
        self.assertEqual(len(self.run_message(message)), 3)
        self.assertEqual(self.run_cli(*args), 0)
        self.assertEqual(F.load(cid)["column"], "qa")
        # o FAIL que levou ao limite segue vigente ate o qa refazer a checagem
        self.run_cli("--actor", "qa", "evidence", cid, "--check", "bug", "--status", "PASS", "--kind", "ci", "--ref", RUN)
        self.to_done(cid)

    def test_review_rework_align_and_same_pr(self):
        cid = self.cid = self.in_review()
        self.pr("keep", extra={"d.py": "sugestao aceita no GitHub\n"})
        for check in ("ci-pr", "cross-platform"):
            self.run_cli("evidence", cid, "--check", check, "--status", "PASS", "--kind", "ci", "--ref", RUN)
        self.run_cli("delivery", cid, "--kind", "pr", "--url", PR)
        self.run_cli("gate", cid, "merge", "suspend")
        message = self.err("gate", cid, "merge", "approve", "--by", "joana")
        rework = next(c for c in re.findall(r"`([^`]+)`", message) if c.startswith("python3 "))
        self.assertEqual(self.run_cli(*shlex.split(rework)[2:]), 0)
        self.run_message(message.split("alinhe a branch")[1])
        self.assertEqual(self.rev(self.branch_name), self.head)
        self.assertEqual(self.run_cli("move", cid, "qa"), 0)  # sem commit novo
        self.to_done(cid)


if __name__ == "__main__":
    unittest.main()
