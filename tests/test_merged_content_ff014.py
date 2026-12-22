"""FF-014, parte 2: comparacao de conteudo com o PR mesclado, com git real. O clone 'gh' faz o papel do
GitHub: atualiza a branch do PR e mescla (merge, squash ou rebase-merge)."""
import os
import re
import shlex
import subprocess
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

    def start(self, base=BASE, card=CARD_A):
        self.branch_name = f"factory/{self.cid}"
        self.commit(self.repo, {"a.py": base}, "base")
        self.git(self.repo, "push", "-q", "origin", "main")
        self.git(self.repo, "worktree", "add", "-q", "-b", self.branch_name, str(self.wt))
        self.commit(self.wt, {"a.py": card}, "card 1")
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
        elif method == "push":  # o head do PR empurrado direto na main
            self.git(self.gh, "merge", "-q", "--ff-only", "pr")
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
        self.assertIn("difere do codigo verificado", self.refusal(exact=True))

    def test_hunk_moved_to_another_equal_block(self):
        body = "".join(f"    {v} = 0\n" for v in "abcdef") + "    return a\n"
        base = f"def um():\n{body}\n\ndef dois():\n{body}"
        moved = body.replace("    c = 0\n", "    c = 0\n    x = 9\n")
        card = f"def um():\n{moved}\n\ndef dois():\n{body}"
        other = f"def um():\n{body}\n\ndef dois():\n{moved}"
        for context in (None, "0"):
            for extra in ({"a.py": other}, None):
                with self.subTest(context=context, moved=bool(extra)):
                    self.setUp()
                    self.start(base, card)
                    if context:
                        self.git(self.repo, "config", "diff.context", context)
                    self.move_main()
                    self.publish("update", extra)
                    self.merge()
                    self.fetch()
                    if extra:
                        self.assertIn("difere do codigo verificado", self.refusal())
                    else:
                        self.accepted()

    def test_rebase_merge_with_more_in_the_first_commit_of_the_pr(self):
        self.start()
        self.move_main()
        self.git(self.gh, "switch", "-q", "-C", "pr", f"origin/{self.branch_name}~1")
        (self.gh / "d.py").write_bytes(b"a mais\n")
        self.git(self.gh, "add", "d.py")
        self.git(self.gh, "commit", "-q", "--amend", "--no-edit")
        self.git(self.gh, "cherry-pick", f"origin/{self.branch_name}")
        self.git(self.gh, "rebase", "-q", "main")
        self.head = self.git(self.gh, "rev-parse", "HEAD").strip()
        self.git(self.gh, "push", "-q", "origin", "HEAD:refs/pull/1/head")
        self.merge("rebase")
        self.fetch()
        self.assertIn("difere do codigo verificado", self.refusal())

    def test_base_change_near_the_card_lines_without_conflict(self):
        self.pr("update", main={"a.py": BASE.replace(LINES[3], "linha4 = 40\n")})
        self.accepted()

    def test_conflict_with_the_base_resolved_in_the_pr(self):
        self.start()
        self.move_main({"a.py": BASE.replace(LINES[1], "linha2 = 20\n")})
        self.git(self.gh, "switch", "-q", "-C", "pr", f"origin/{self.branch_name}")
        self.assertNotEqual(self.run_git(self.gh, "merge", "main").returncode, 0)
        self.commit(self.gh, {"a.py": CARD_A.replace(LINES[1], "linha2 = 20\n")}, "resolve o conflito")
        self.head = self.git(self.gh, "rev-parse", "HEAD").strip()
        self.git(self.gh, "push", "-q", "origin", "HEAD:refs/pull/1/head")
        self.merge()
        self.fetch()
        self.assertIn("difere do codigo verificado", self.refusal())

    def test_linear_pr_pushed_with_more_in_the_first_commit(self):
        self.start()
        self.move_main()
        self.git(self.gh, "switch", "-q", "-C", "pr", f"origin/{self.branch_name}~1")
        (self.gh / "d.py").write_bytes(b"a mais\n")
        self.git(self.gh, "add", "d.py")
        self.git(self.gh, "commit", "-q", "--amend", "--no-edit")
        self.git(self.gh, "cherry-pick", f"origin/{self.branch_name}")
        self.git(self.gh, "rebase", "-q", "main")
        self.head = self.git(self.gh, "rev-parse", "HEAD").strip()
        self.git(self.gh, "push", "-q", "origin", "HEAD:refs/pull/1/head")
        self.merge("push")
        self.fetch()
        self.assertEqual(self.merge_oid, self.head)
        self.assertIn("difere do codigo verificado", self.refusal())

    def test_head_pushed_straight_to_the_base(self):
        self.pr("update", "push")
        self.assertEqual(self.merge_oid, self.head)
        self.assertIn("difere do codigo verificado", self.refusal())

    def test_merge_tree_failure_asks_for_a_newer_git(self):
        self.pr("update")
        real = F._git

        def old_git(*args, **kwargs):
            if args[0] == "merge-tree":
                return subprocess.CompletedProcess(args, 129, b"", b"unknown option")
            return real(*args, **kwargs)

        self.patch("_git", old_git)
        self.assertIn("2.38", self.refusal())

    def test_missing_or_malformed_merge_commit(self):
        self.pr("update")
        for merge in (None, {}, {"oid": None}, {"oid": "HEAD"}):
            with self.subTest(merge=merge):
                F.pr_on_github.return_value["mergeCommit"] = merge
                self.assertIn("sem os campos esperados", self.refusal())

    def test_switch_command_with_a_space_in_the_worktree_path(self):
        self.wt = self.tmp / "wt do card"
        self.pr("keep", extra={"d.py": "extra\n"})
        message = self.refusal()
        self.assertIn(" switch ", message)
        self.run_message(message)
        self.assertEqual(self.git(self.wt, "rev-parse", "HEAD").strip(), self.head)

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
        self.assertIn("difere do codigo verificado", self.refusal())

    def test_base_change_far_from_the_card_lines(self):
        self.pr("update", main={"a.py": BASE.replace(LINES[18], "novo = 0\n" + LINES[18])})
        self.accepted()

    def assert_diverged(self):
        message = self.refusal()
        for part in ("difere do codigo verificado", self.local[:12], self.head[:12],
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
        for part in ("difere do codigo verificado", self.local[:12], self.head[:12], "repita o unblock",
                     f"git diff {self.local[:12]} {self.head[:12]}", "apenas no backup", "unblock sem --pr",
                     f"unblock {cid} --reason"):
            self.assertIn(part, message)
        self.assertNotIn("rework", message)
        card = dict(F.load(cid), unblocks=[{"to": "build"}] * F.MAX_UNBLOCKS)
        with self.assertRaisesRegex(F.FactoryError, "apenas no backup.*abra um card novo") as ctx:
            F.require_merged(card, "joana", PR, exact=True)
        self.assertNotIn("use unblock sem --pr", str(ctx.exception))  # no teto nao ha essa saida
        self.assertEqual(len(self.run_message(message)), 4)  # o diff e os tres do alinhamento
        self.assertEqual(self.run_cli(*args), 0)
        self.assertEqual(F.load(cid)["column"], "qa")
        # o FAIL que levou ao limite segue vigente ate o qa refazer a checagem
        self.run_cli("--actor", "qa", "evidence", cid, "--check", "bug", "--status", "PASS", "--kind", "ci", "--ref", RUN)
        self.to_done(cid)

    def test_unblock_pr_refuses_a_pending_file_in_the_worktree(self):
        cid = self.cid = self.at_limit()
        self.pr("update")
        (self.wt / "solto.py").write_bytes(b"pendente\n")
        message = self.err("unblock", cid, "--reason", "r", "--pr", PR, "--by", "joana")
        for part in ("mudanca pendente", "solto.py"):
            self.assertIn(part, message)
        self.assertEqual(F.load(cid)["column"], "blocked")

    def test_gate_without_rework_attempts_left(self):
        cid = self.cid = self.in_review()
        card = F.load(cid)
        card["attempts"] = F.MAX_ATTEMPTS
        F.save(card)
        self.pr("keep", extra={"d.py": "sugestao aceita no GitHub\n"})
        for check in ("ci-pr", "cross-platform"):
            self.run_cli("evidence", cid, "--check", check, "--status", "PASS", "--kind", "ci", "--ref", RUN)
        self.run_cli("delivery", cid, "--kind", "pr", "--url", PR)
        self.run_cli("gate", cid, "merge", "suspend")
        message = self.err("gate", cid, "merge", "approve", "--by", "joana")
        self.assertIn("tentativas de rework acabaram", message)
        rework, unblock = (c for c in re.findall(r"`([^`]+)`", message) if c.startswith("python3 "))
        self.assertEqual(self.run_cli(*shlex.split(rework)[2:]), 0)
        self.assertEqual(F.load(cid)["column"], "blocked")
        self.run_message(message.split("alinhe a branch")[1])
        unblock = unblock.replace("<login de quem mesclou>", "joana")
        self.assertEqual(self.run_cli(*shlex.split(unblock)[2:]), 0)
        self.assertEqual(F.load(cid)["column"], "qa")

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


class TestVerifiedVersion(Scenario, Blocked):
    def setUp(self):
        Blocked.setUp(self)
        Scenario.setUp(self)

    def reviewed(self):
        cid = self.cid = self.ready_approved()
        self.run_cli("move", cid, "build")
        self.run_cli("move", cid, "qa")
        self.start()
        self.verified(cid)
        self.assertEqual(self.run_cli("move", cid, "review"), 0)
        self.assertEqual(F.load(cid)["verified"], self.local)
        return cid

    def merged(self, how="keep", extra=None):
        self.move_main()
        self.publish(how, extra)
        self.merge()
        self.fetch()

    def deliver(self, cid):
        for check in ("ci-pr", "cross-platform"):
            self.run_cli("evidence", cid, "--check", check, "--status", "PASS", "--kind", "ci", "--ref", RUN)
        self.assertEqual(self.run_cli("delivery", cid, "--kind", "pr", "--url", PR), 0)
        self.run_cli("gate", cid, "merge", "suspend")

    def approve(self, cid):
        return self.run_cli("gate", cid, "merge", "approve", "--by", "joana")

    def release_and_done(self, cid):
        self.run_cli("gate", cid, "release", "suspend")
        self.assertEqual(self.run_cli("gate", cid, "release", "approve", "--by", "joana"), 0)

    def align(self):
        steps = F.align_steps(self.cid, "1")
        self.run_message(steps)
        self.assertEqual(self.rev(self.branch_name), self.head)

    def test_aligning_without_rework_stays_refused(self):
        cid = self.reviewed()
        self.merged(extra={"d.py": "sugestao aceita no GitHub\n"})
        self.deliver(cid)
        args = ("gate", cid, "merge", "approve", "--by", "joana")
        message = self.err(*args)
        for part in ("versao verificada " + self.local[:12], "So alinhar a branch nao basta"):
            self.assertIn(part, message)
        self.run_message(message.split("alinhe a branch")[1])
        self.assertEqual(self.rev(self.branch_name), self.head)
        self.assertIn("difere do codigo verificado", self.err(*args))
        self.assertEqual(self.run_cli("rework", cid, "--reason", "commit no PR"), 0)
        self.assertNotIn("verified", F.load(cid))
        self.assertEqual(self.run_cli("move", cid, "qa"), 0)
        self.verified(cid)
        self.assertEqual(self.run_cli("move", cid, "review"), 0)
        self.assertEqual(F.load(cid)["verified"], self.head)
        self.deliver(cid)
        self.assertEqual(self.approve(cid), 0)
        self.release_and_done(cid)
        self.assertEqual(self.run_cli("move", cid, "done"), 0)

    def test_local_commit_after_review_is_refused_by_gate_and_done(self):
        cid = self.reviewed()
        self.merged()
        self.deliver(cid)
        self.commit(self.wt, {"e.py": "depois do review\n"}, "depois")
        message = self.err("gate", cid, "merge", "approve", "--by", "joana")
        self.assertIn("codigo posterior a versao verificada", message)
        self.run_message(message.split("alinhe a branch:")[1])
        self.assertEqual(self.approve(cid), 0)
        self.release_and_done(cid)
        self.commit(self.wt, {"f.py": "depois do approve\n"}, "de novo")
        self.assertIn("codigo posterior a versao verificada", self.err("move", cid, "done"))

    def test_update_branch_then_aligned_after_approve_is_done(self):
        cid = self.reviewed()
        self.merged("update")
        self.deliver(cid)
        self.assertEqual(self.approve(cid), 0)
        self.assertEqual(F.load(cid)["merge_proof"]["commit"], self.local)
        self.align()
        self.release_and_done(cid)
        self.assertEqual(self.run_cli("move", cid, "done"), 0)

    def test_verified_missing_or_invalid(self):
        self.pr("update")
        card = {"id": self.cid, "delivery": [{"kind": "pr", "url": PR}], "column": "review"}
        for value, part in (("d" * 40, "nao esta neste clone"), ("HEAD", "invalida"), (7, "invalida")):
            with self.subTest(value=value), self.assertRaisesRegex(F.FactoryError, part):
                F.require_merged(dict(card, verified=value))

    def test_replan_and_unblock_clear_verified(self):
        cid = self.reviewed()
        self.assertEqual(self.run_cli("rework", cid, "--reason", "r"), 0)
        F.save(dict(F.load(cid), verified=self.local))
        self.assertEqual(self.run_cli("replan", cid, "--reason", "fatia"), 0)
        self.assertNotIn("verified", F.load(cid))
        F.save(dict(F.load(cid), verified=self.local, column="blocked",
                    blocked_reason="gate merge recusado", refused_at="2000-01-01T00:00:00Z"))
        self.assertEqual(self.run_cli("unblock", cid, "--reason", "r", "--by", "joana"), 0)
        self.assertNotIn("verified", F.load(cid))

    def test_unblock_pr_needs_the_local_branch(self):
        self.start()
        self.publish()
        self.merge()
        self.fetch()
        self.git(self.repo, "worktree", "remove", "--force", str(self.wt))
        self.git(self.repo, "branch", "-D", self.branch_name)
        self.assertEqual(self.rev(f"origin/{self.branch_name}"), self.head)
        self.assertIn(f"git fetch origin pull/1/head:{self.branch_name}", self.refusal(exact=True))
        self.assertEqual(self.proof()["commit"], self.head)


class TestQaVersion(Scenario, Blocked):
    """Depois da entrada em qa so entra commit da fatia docs."""

    def setUp(self):
        Blocked.setUp(self)
        Scenario.setUp(self)

    def at_qa(self):
        cid = self.cid = self.ready_approved(("backend:src/api/", "docs:openwiki/"))
        self.run_cli("move", cid, "build")
        self.start()
        self.assertEqual(self.run_cli("move", cid, "qa"), 0)
        self.assertEqual(F.load(cid)["qa_sha"], self.local)
        self.verified(cid)
        return cid

    def after_qa(self, *names):
        (self.wt / "openwiki").mkdir(exist_ok=True)
        return self.commit(self.wt, {name: "depois do qa\n" for name in names}, "depois do qa")

    def accepted(self, cid, tip):
        self.assertEqual(self.run_cli("move", cid, "review"), 0)
        self.assertEqual(F.load(cid)["verified"], tip)

    def refused(self, cid, *parts):
        before = self.stored(cid)
        message = self.err("move", cid, "review")
        for part in ("move review recusado", f"rework {cid} --reason", *parts):
            self.assertIn(part, message)
        self.assertEqual(self.stored(cid), before)
        return message

    def test_docs_only_commit_is_accepted(self):
        cid = self.at_qa()
        self.accepted(cid, self.after_qa("openwiki/p.md"))

    def test_code_commit_is_refused_until_rework_and_new_qa(self):
        cid = self.at_qa()
        tip = self.after_qa("e.py")
        self.refused(cid, "e.py", self.local[:12], tip[:12])
        self.assertEqual(self.run_cli("rework", cid, "--reason", "r"), 0)
        self.assertNotIn("qa_sha", F.load(cid))
        self.assertEqual(self.run_cli("move", cid, "qa"), 0)
        self.assertEqual(F.load(cid)["qa_sha"], tip)
        self.verified(cid)
        self.accepted(cid, tip)

    def test_mixed_commit_lists_up_to_five_code_paths(self):
        cid = self.at_qa()
        self.after_qa("openwiki/p.md", *(f"m{n}.py" for n in range(7)))
        message = self.refused(cid, "m0.py", "m4.py", "e mais 2")
        for name in ("m5.py", "openwiki/p.md"):
            self.assertNotIn(name, message)

    def test_rename_of_code_into_the_docs_slice(self):
        cid = self.at_qa()
        (self.wt / "openwiki").mkdir()
        self.git(self.wt, "mv", "a.py", "openwiki/a.py")
        self.git(self.wt, "commit", "-q", "-m", "renomeia")
        self.refused(cid, "docs depois do QA: a.py")

    def test_rewritten_branch(self):
        cid = self.at_qa()
        self.git(self.wt, "reset", "-q", "--hard", "HEAD~1")
        self.after_qa("openwiki/p.md")
        self.refused(cid, "reescrita")

    def test_missing_branch_and_bad_or_unknown_sha(self):
        cid = self.at_qa()
        for value, part in (("d" * 40, "nao esta neste clone"), ("HEAD", "invalido"), (7, "invalido")):
            with self.subTest(value=value):
                F.save(dict(F.load(cid), qa_sha=value))
                self.refused(cid, part)
        F.save(dict(F.load(cid), qa_sha=self.local))
        self.git(self.repo, "worktree", "remove", "--force", str(self.wt))
        self.git(self.repo, "branch", "-D", self.branch_name)
        self.git(self.repo, "update-ref", "-d", f"refs/remotes/origin/{self.branch_name}")
        self.refused(cid, "sumiu depois do QA", "ausente")

    def test_card_without_qa_sha_behaves_as_before(self):
        cid = self.at_qa()
        card = F.load(cid)
        del card["qa_sha"]
        F.save(card)
        self.accepted(cid, self.after_qa("e.py"))

    def test_remote_branch_is_the_fallback_and_block_clears_it(self):
        cid = self.cid = self.ready_approved()
        self.run_cli("move", cid, "build")
        self.start()
        self.git(self.repo, "worktree", "remove", "--force", str(self.wt))
        self.git(self.repo, "branch", "-D", self.branch_name)
        self.assertEqual(self.run_cli("move", cid, "qa"), 0)
        card = F.load(cid)
        self.assertEqual(card["qa_sha"], self.local)
        F.block(card, "chief-of-staff", "r")
        self.assertNotIn("qa_sha", F.load(cid))

    def test_unblock_to_qa_records_it(self):
        cid = self.cid = self.at_limit()
        self.pr()
        self.assertNotIn("qa_sha", F.load(cid))
        self.assertEqual(self.run_cli("unblock", cid, "--reason", "r", "--pr", PR, "--by", "joana"), 0)
        self.assertEqual(F.load(cid)["column"], "qa")
        self.assertEqual(F.load(cid)["qa_sha"], self.head)


if __name__ == "__main__":
    unittest.main()
