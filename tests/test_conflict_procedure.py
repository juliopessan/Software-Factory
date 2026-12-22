"""FF-013: os comandos do conflito com a base e do 'Update with rebase', com git real e origin local."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "factory"))
import factory as F  # noqa: E402

CID = "FF-900"
CARD, BACKUP, FIX = f"factory/{CID}", f"backup/{CID}-r1", f"fix/{CID}-r1"

# iguais aos do chief-of-staff.md (etapa 7); test_text_has_the_commands confere
FETCH = "git -C <wt> fetch origin"
RENAME = "git -C <wt> branch -m factory/<id> backup/<id>-rN"
RECREATE = "git -C <wt> switch --no-track -c factory/<id> origin/<base>"
DIFF = "git -C <wt> diff --binary --output=/tmp/<id>.patch origin/<base>...backup/<id>-rN"
APPLY = "git -C <wt> apply --3way /tmp/<id>.patch"
EXCLUDE = "--exclude=<arquivo>"
RECOVER = "git -C <wt> checkout backup/<id>-rN -- <arquivo>"
OURS = "git -C <wt> checkout --ours -- <pagina>"
PUSH = "git -C <wt> push origin factory/<id>:refs/heads/fix/<id>-rN"


class GitRepos(unittest.TestCase):
    """origin bare, clone principal em main e o worktree do card em factory/<id>."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.cleanup, tmp)
        self.tmp = Path(tmp.name)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.bare, self.repo, self.wt = (self.tmp / n for n in ("origin.git", "repo", "wt"))
        self.git(self.tmp, "init", "-q", "--bare", str(self.bare))
        self.git(self.tmp, "init", "-q", str(self.repo))
        self.git(self.repo, "symbolic-ref", "HEAD", "refs/heads/main")
        self.git(self.repo, "config", "core.autocrlf", "false")
        self.git(self.repo, "remote", "add", "origin", str(self.bare))

    @staticmethod
    def cleanup(tmp):
        # no Windows os objetos do git sao somente leitura
        for path in Path(tmp.name).rglob("*"):
            if path.is_file():
                path.chmod(0o666)
        tmp.cleanup()

    def run_git(self, cwd, *args):
        return subprocess.run([shutil.which("git"), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                              cwd=cwd, env=self.env, capture_output=True, stdin=subprocess.DEVNULL, timeout=60)

    def git(self, cwd, *args):
        r = self.run_git(cwd, *args)
        self.assertEqual(r.returncode, 0, (args, r.stderr.decode("utf-8", "replace")))
        return r.stdout.decode("utf-8", "replace")

    def commit(self, cwd, files, message):
        for name, text in files.items():
            if text is None:
                self.git(cwd, "rm", "-q", name)
            else:
                (cwd / name).write_bytes(text.encode("utf-8"))
                self.git(cwd, "add", name)
        self.git(cwd, "commit", "-q", "-m", message)
        return self.git(cwd, "rev-parse", "HEAD").strip()

    def card_branch(self, base_files, card_files):
        self.commit(self.repo, base_files, "base")
        self.git(self.repo, "push", "-q", "origin", "main")
        self.git(self.repo, "worktree", "add", "-q", "-b", CARD, str(self.wt))
        head = self.commit(self.wt, card_files, "card")
        self.git(self.wt, "push", "-q", "origin", CARD)
        return head

    def move_base(self, files):
        self.commit(self.repo, files, "base andou")
        self.git(self.repo, "push", "-q", "origin", "main")

    def branch(self):
        return self.git(self.wt, "symbolic-ref", "--short", "HEAD").strip()

    def read(self, name):
        return (self.wt / name).read_bytes().decode("utf-8")


class TestConflictWithBase(GitRepos):
    def doc(self, template, *extra, **values):
        """Roda um comando do texto com os campos preenchidos."""
        # /tmp/ primeiro: a pasta temporaria do teste tambem pode conter /tmp/
        fields = {"/tmp/": f"{self.tmp}/", "<wt>": str(self.wt), "<id>": CID, "<base>": "main", "-rN": "-r1",
                  **{f"<{k}>": v for k, v in values.items()}}
        args = []
        for token in template.split()[1:]:
            for mark, value in fields.items():
                token = token.replace(mark, value)
            args.append(token)
        if extra:
            args[-1:-1] = extra
        return self.run_git(self.tmp, *args)

    def ok(self, template, *extra, **values):
        r = self.doc(template, *extra, **values)
        self.assertEqual(r.returncode, 0, (template, r.stderr.decode("utf-8", "replace")))

    def recreate(self):
        for template in (FETCH, RENAME, RECREATE, DIFF):
            self.ok(template)
        self.assertEqual(self.branch(), CARD)

    def status(self):
        return sorted(self.git(self.wt, "status", "--porcelain").splitlines())

    def test_text_has_the_commands(self):
        text = (ROOT / ".claude" / "agents" / "chief-of-staff.md").read_text(encoding="utf-8")
        for command in (FETCH, RENAME, RECREATE, DIFF, APPLY, EXCLUDE, RECOVER, OURS, PUSH):
            self.assertIn(f"`{command}`", text)

    def test_content_conflict_and_push(self):
        old_head = self.card_branch({"a.txt": "um\n", "b.txt": "um\n"}, {"a.txt": "card\n", "b.txt": "card\n"})
        self.move_base({"a.txt": "base\n"})
        self.recreate()
        self.assertEqual(self.doc(APPLY).returncode, 1)
        self.assertEqual(self.status(), ["M  b.txt", "UU a.txt"])
        self.assertEqual(self.read("b.txt"), "card\n")
        self.ok(OURS, pagina="a.txt")
        self.assertEqual(self.read("a.txt"), "base\n")  # --ours e a versao da base

        self.git(self.wt, "add", "a.txt")
        self.git(self.wt, "commit", "-q", "-m", "resolvido")
        for n in (1, 2):
            if n == 2:
                self.commit(self.wt, {"c.txt": "docs\n"}, "docs")
            self.ok(PUSH)
            head = self.git(self.wt, "rev-parse", "HEAD").strip()
            self.assertEqual(self.git(self.bare, "rev-parse", f"refs/heads/{FIX}").strip(), head)
            self.assertEqual(self.git(self.bare, "rev-parse", f"refs/heads/{CARD}").strip(), old_head)

    def test_file_deleted_in_base(self):
        self.card_branch({"apagado.txt": "um\n", "b.txt": "um\n"}, {"apagado.txt": "card\n", "b.txt": "card\n"})
        self.move_base({"apagado.txt": None})
        self.recreate()
        self.assertNotEqual(self.doc(APPLY).returncode, 0)
        self.assertEqual(self.status(), [])
        self.ok(APPLY, EXCLUDE.replace("<arquivo>", "apagado.txt"))
        self.assertEqual(self.status(), ["M  b.txt"])
        self.ok(RECOVER, arquivo="apagado.txt")
        self.assertEqual(self.read("apagado.txt"), "card\n")


class TestUpdateWithRebase(GitRepos):
    def setUp(self):
        super().setUp()
        self.card_branch({"a.txt": "um\n"}, {"b.txt": "card\n"})
        self.move_base({"c.txt": "base\n"})
        # o que o 'Update with rebase' faz no GitHub: o commit do card sobre a base nova
        self.git(self.repo, "switch", "-q", "-c", "rebase", "main")
        self.git(self.repo, "cherry-pick", CARD)
        self.git(self.repo, "push", "-q", "origin", "rebase")
        self.pr_head = self.git(self.repo, "rev-parse", "HEAD").strip()
        self.git(self.repo, "switch", "-q", "main")
        self.git(self.bare, "update-ref", "refs/pull/1/head", self.pr_head)

    def commands(self):
        """Os comandos entre crases da mensagem real do require_merged."""
        url = "https://github.com/o/r/pull/1"
        pr = {"state": "MERGED", "mergedAt": "2026-12-22T12:00:00Z", "mergedBy": {"login": "joana", "is_bot": False},
              "headRefName": CARD, "headRefOid": self.pr_head, "baseRefName": "main",
              "isCrossRepository": False, "commits": [{"oid": self.pr_head}]}
        with mock.patch.object(F, "origin_repo", return_value="o/r"), \
                mock.patch.object(F, "pr_on_github", return_value=pr), \
                mock.patch.object(F, "branch_sha", return_value="0" * 40), \
                mock.patch.object(F, "is_human", return_value=True), \
                self.assertRaises(F.FactoryError) as ctx:
            F.require_merged({"id": CID, "delivery": [], "column": "review"}, url=url)
        return [c for c in re.findall(r"`([^`]+)`", str(ctx.exception)) if c.startswith("git ")]

    def message_git(self, command):
        args = command.replace("<worktree do card>", "../wt").split()[1:]
        return self.git(self.repo, *args)

    def test_rebased_pr_then_worktree_back_on_the_card_branch(self):
        fetch_pr, cherry, rename, fetch_branch, switch = self.commands()
        self.message_git(fetch_pr)
        self.assertNotIn("+", self.message_git(cherry))
        self.message_git(rename)
        self.assertEqual(self.branch(), f"backup/{CID}-rebase")  # o branch -m leva o worktree junto
        self.message_git(fetch_branch)
        self.message_git(switch)
        self.assertEqual(self.branch(), CARD)
        self.assertEqual(self.git(self.wt, "rev-parse", "HEAD").strip(), self.pr_head)

    def test_new_commit_shows_plus(self):
        self.commit(self.wt, {"d.txt": "novo\n"}, "novo")
        fetch_pr, cherry = self.commands()[:2]
        self.message_git(fetch_pr)
        marks = [line[0] for line in self.message_git(cherry).splitlines()]
        self.assertEqual(sorted(marks), ["+", "-"])


if __name__ == "__main__":
    unittest.main()
