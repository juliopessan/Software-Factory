"""FF-009: gate merge confere o merge no GitHub; entrega pr exige CI executado."""
import contextlib
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "factory"))
sys.path.insert(0, str(ROOT / "tests"))
import factory as F  # noqa: E402
import fake_github  # noqa: E402
from test_factory import Base  # noqa: E402

PR = "https://github.com/o/r/pull/1"
RUN = "https://github.com/o/r/actions/runs/1"
REAL_PR_ON_GITHUB = F.pr_on_github  # capturada antes de qualquer fake


class Review(Base):
    def in_review(self):
        cid = self.ready_approved()
        self.run_cli("move", cid, "build")
        self.run_cli("move", cid, "qa")
        self.verified(cid)
        self.assertEqual(self.run_cli("move", cid, "review"), 0)
        return cid

    def waiting_merge(self, url=PR):
        cid = self.in_review()
        self.assertEqual(self.run_cli("delivery", cid, "--kind", "draft-pr", "--url", url), 0)
        self.run_cli("gate", cid, "merge", "suspend")
        return cid

    def approve(self, cid, by="joana"):
        return self.run_cli("gate", cid, "merge", "approve", "--by", by)

    def err(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stderr(out):
            self.assertEqual(self.run_cli(*args), 1)
        return out.getvalue()


class TestMergeProof(Review):
    def refused(self, **campos):
        cid = self.waiting_merge()
        fake_github.install(self, **campos)
        self.assertEqual(self.approve(cid), 1)
        c = F.load(cid)
        self.assertEqual(c["gates"]["merge"], "suspended")
        self.assertNotIn("merge_proof", c)

    def test_open_pr(self):
        self.refused(state="OPEN", mergedBy=None, mergedAt=None)

    def test_closed_pr(self):
        self.refused(state="CLOSED", mergedBy=None, mergedAt=None)

    def test_merged_by_someone_else(self):
        self.refused(by="maria")

    def test_merged_by_bot(self):
        self.refused(mergedBy={"login": "joana", "is_bot": True})

    def test_pr_of_another_card(self):
        self.refused(headRefName="factory/FF-0010", title="outro [FF-0010]")

    def test_merged_by_the_person(self):
        cid = self.waiting_merge()
        fake_github.install(self, headRefName=f"factory/{cid}", title="sem id")
        self.assertEqual(self.approve(cid, "@Joana"), 0)
        self.assertEqual(F.load(cid)["merge_proof"],
                         {"url": PR, "by": "joana", "merged_at": "2026-12-22T12:00:00Z"})
        self.run_cli("rework", cid, "--reason", "mudar")
        self.assertNotIn("merge_proof", F.load(cid))

    def test_issue_only_delivery_is_not_a_pr(self):
        cid = self.in_review()
        self.run_cli("delivery", cid, "--kind", "issue", "--url", "https://github.com/o/r/issues/1")
        self.run_cli("gate", cid, "merge", "suspend")
        fake = fake_github.install(self)
        self.assertIn("nenhum PR registrado", self.err("gate", cid, "merge", "approve", "--by", "joana"))
        fake.assert_not_called()

    def test_refuse_does_not_ask_github(self):
        cid = self.waiting_merge()
        fake = fake_github.install(self)
        self.assertEqual(self.run_cli("gate", cid, "merge", "refuse", "--by", "joana"), 0)
        fake.assert_not_called()

    def test_done_checks_old_approval_without_proof(self):
        cid = self.waiting_merge()
        c = F.load(cid)  # aprovado pelo CLI antigo: sem merge_proof
        c["gates"].update(merge="approved", release="approved")
        F.save(c)
        with mock.patch.object(F, "pr_on_github", return_value={"state": "OPEN", "mergedBy": None}):
            self.assertEqual(self.run_cli("move", cid, "done"), 1)
        self.assertEqual(F.load(cid)["column"], "review")
        fake_github.install(self)
        self.assertEqual(self.run_cli("move", cid, "done"), 0)
        self.assertEqual(F.load(cid)["merge_proof"]["url"], PR)


class TestPrOnGithub(Review):
    def call(self, url=PR, which="/usr/bin/gh", **run):
        with mock.patch.object(F.shutil, "which", return_value=which), \
                mock.patch.object(F.subprocess, "run", **run) as fake:
            self.fake_run = fake
            return REAL_PR_ON_GITHUB(url)

    def done(self, rc=0, out=b"{}", err=b""):
        return subprocess.CompletedProcess([], rc, out, err)

    def test_exact_arguments(self):
        body = {"state": "MERGED"}
        self.assertEqual(self.call(PR + "/", return_value=self.done(out=json.dumps(body).encode())), body)
        self.fake_run.assert_called_once_with(
            ["/usr/bin/gh", "pr", "view", PR, "--json", "state,mergedAt,mergedBy,headRefName,title"],
            capture_output=True, stdin=subprocess.DEVNULL, timeout=30)

    def test_failures_refuse(self):
        cases = ({"which": None}, {"side_effect": subprocess.TimeoutExpired("gh", 30)},
                 {"side_effect": OSError()}, {"return_value": self.done(rc=1, err=b"nope")},
                 {"return_value": self.done(out=b"<html>")}, {"return_value": self.done(out=b"[1]")})
        for case in cases:
            with self.assertRaises(F.FactoryError, msg=case):
                self.call(**case)

    def test_stderr_is_masked_and_cut(self):
        with self.assertRaises(F.FactoryError) as cm:
            self.call(return_value=self.done(rc=1, err=b"token=abc12345xyz " + b"x" * 500))
        self.assertNotIn("abc12345xyz", str(cm.exception))
        self.assertLess(len(str(cm.exception)), 300)

    def test_malicious_url_never_reaches_subprocess(self):
        for url in ("--repo=x", PR + ";x", PR + " --repo=x", PR + "\n", "https://evil.example/o/r/pull/1",
                    "https://github.com.evil.example/o/r/pull/1", "https://github.com/o/../pull/1",
                    "https://github.com/o/./pull/1", "http://github.com/o/r/pull/1", PR + "?a=1"):
            with self.assertRaises(F.FactoryError, msg=url):
                self.call(url)
            self.fake_run.assert_not_called()

    def test_malicious_delivery_is_refused_at_the_gate(self):
        cid = self.waiting_merge(url=PR + ";x")
        with mock.patch.object(F, "pr_on_github", REAL_PR_ON_GITHUB), \
                mock.patch.object(F.subprocess, "run") as fake:
            self.assertEqual(self.approve(cid), 1)
        fake.assert_not_called()


class TestCiBeforeDelivery(Review):
    def deliver(self, cid, kind="pr"):
        return self.run_cli("delivery", cid, "--kind", kind, "--url", PR)

    def ci(self, cid, check="ci-pr", kind="ci"):
        self.assertEqual(self.run_cli("evidence", cid, "--check", check, "--status", "PASS",
                                      "--kind", kind, "--ref", RUN), 0)

    def test_only_not_run_refuses_with_ready_command(self):
        cid = self.in_review()
        msg = self.err("delivery", cid, "--kind", "pr", "--url", PR)
        self.assertIn(f"evidence {cid} --check ci-pr --status PASS --kind ci --ref", msg)
        self.assertEqual(F.load(cid)["delivery"], [])

    def test_read_or_other_check_does_not_count(self):
        cid = self.in_review()
        self.ci(cid, kind="read")
        self.ci(cid, check="lint")
        self.assertEqual(self.deliver(cid), 1)

    def test_previous_round_does_not_count(self):
        cid = self.in_review()
        self.ci(cid)
        self.run_cli("rework", cid, "--reason", "mudar")
        self.run_cli("move", cid, "qa")
        self.verified(cid)
        self.run_cli("move", cid, "review")
        self.assertEqual(self.deliver(cid), 1)

    def test_ci_pr_is_enough_with_product_tests_not_run(self):
        cid = self.in_review()
        self.run_cli("evidence", cid, "--check", "product-tests", "--status", "NOT_RUN")
        self.ci(cid)
        self.assertEqual(self.deliver(cid), 0)

    def test_product_tests_on_ci_counts(self):
        cid = self.in_review()
        self.ci(cid, check="product-tests")
        self.assertEqual(self.deliver(cid), 0)

    def test_draft_pr_does_not_need_ci(self):
        self.assertEqual(self.deliver(self.in_review(), "draft-pr"), 0)


if __name__ == "__main__":
    unittest.main()
