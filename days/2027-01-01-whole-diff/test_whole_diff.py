import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import whole_diff as wd  # noqa: E402


def sh(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def make_repo(commit=True):
    d = tempfile.mkdtemp(prefix="wd-test-")
    sh(d, "init", "-q", ".")
    sh(d, "config", "user.email", "t@t")
    sh(d, "config", "user.name", "t")
    sh(d, "config", "commit.gpgsign", "false")
    if commit:
        write(d, "tracked.py", "a\nb\nc\n")
        write(d, "src/m.py", "\n".join(str(i) for i in range(100)) + "\n")
        sh(d, "add", ".")
        sh(d, "commit", "-qm", "init")
    return d


def write(d, rel, text):
    p = os.path.join(d, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)


def index_hash(d):
    p = os.path.join(d, ".git", "index")
    if not os.path.exists(p):
        return None
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def run(d, *argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = wd.main(["--repo", d, *argv])
    return code, out.getvalue(), err.getvalue()


class WholeDiffTest(unittest.TestCase):
    def test_untracked_file_is_in_patch_but_not_in_plain_git_diff(self):
        d = make_repo()
        write(d, "new_file.py", "eval(input())\n")
        plain = subprocess.run(["git", "diff", "HEAD"], cwd=d, capture_output=True, text=True).stdout
        self.assertNotIn("new_file.py", plain)
        code, out, _ = run(d, "--patch")
        self.assertEqual(code, 0)
        self.assertIn("new_file.py", out)
        self.assertIn("+eval(input())", out)

    def test_real_index_is_untouched(self):
        d = make_repo()
        write(d, "new_file.py", "x\n")
        write(d, "tracked.py", "a\nb\nc\nd\n")
        before = index_hash(d)
        run(d)
        run(d, "--patch")
        self.assertEqual(index_hash(d), before)
        status = subprocess.run(["git", "status", "--porcelain"], cwd=d, capture_output=True, text=True).stdout
        self.assertIn("?? new_file.py", status)

    def test_summary_marks_untracked(self):
        d = make_repo()
        write(d, "new_file.py", "1\n2\n")
        write(d, "tracked.py", "a\nb\nc\nd\n")
        code, out, _ = run(d)
        self.assertIn("변경 파일 2개", out)
        self.assertIn("untracked) 것 1개", out)
        self.assertIn("A*", out)

    def test_deleted_file_and_big_deletion_flagged(self):
        d = make_repo()
        os.remove(os.path.join(d, "src/m.py"))
        code, out, _ = run(d, "--json")
        data = json.loads(out)
        kinds = {w["kind"] for w in data["warnings"]}
        self.assertIn("deleted-file", kinds)
        d2 = make_repo()
        write(d2, "src/m.py", "only\n")
        _, out2, _ = run(d2, "--json", "--max-delete", "50")
        self.assertIn("big-deletion", {w["kind"] for w in json.loads(out2)["warnings"]})
        _, out3, _ = run(d2, "--json", "--max-delete", "500")
        self.assertNotIn("big-deletion", {w["kind"] for w in json.loads(out3)["warnings"]})

    def test_secret_candidate_names(self):
        d = make_repo()
        for name in [".env", ".env.local", "deploy/server.pem", "id_rsa"]:
            write(d, name, "x\n")
        write(d, "readme.md", "x\n")
        _, out, _ = run(d, "--json")
        flagged = {w["path"] for w in json.loads(out)["warnings"] if w["kind"] == "secret-candidate"}
        self.assertEqual(flagged, {".env", ".env.local", "deploy/server.pem", "id_rsa"})

    def test_out_of_scope_with_allow(self):
        d = make_repo()
        write(d, "src/new.py", "x\n")
        write(d, "docs/a.md", "x\n")
        write(d, "tracked.py", "a\n")
        _, out, _ = run(d, "--json", "--allow", "src/", "--allow", "*.py")
        oos = {w["path"] for w in json.loads(out)["warnings"] if w["kind"] == "out-of-scope"}
        self.assertEqual(oos, {"docs/a.md"})

    def test_strict_exit_code(self):
        d = make_repo()
        write(d, "tracked.py", "a\nb\nc\nd\n")
        self.assertEqual(run(d, "--strict")[0], 0)
        write(d, ".env", "x\n")
        self.assertEqual(run(d, "--strict")[0], 1)
        self.assertEqual(run(d)[0], 0)

    def test_repo_without_commits(self):
        d = make_repo(commit=False)
        write(d, "a.py", "1\n")
        code, out, err = run(d, "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual([f["path"] for f in data["files"]], ["a.py"])
        self.assertTrue(data["files"][0]["untracked"])

    def test_gitignored_files_are_excluded(self):
        d = make_repo()
        write(d, ".gitignore", "build/\n")
        sh(d, "add", ".gitignore")
        sh(d, "commit", "-qm", "ignore")
        write(d, "build/out.js", "x\n")
        write(d, "keep.py", "x\n")
        _, out, _ = run(d, "--json")
        self.assertEqual([f["path"] for f in json.loads(out)["files"]], ["keep.py"])

    def test_unusual_names_binary_and_rename(self):
        d = make_repo()
        write(d, "한글 파일.py", "x\n")
        with open(os.path.join(d, "bin.dat"), "wb") as f:
            f.write(b"\x00\x01\x02\xff")
        sh(d, "mv", "src/m.py", "src/renamed.py")
        _, out, _ = run(d, "--json")
        files = {f["path"]: f for f in json.loads(out)["files"]}
        self.assertIn("한글 파일.py", files)
        self.assertTrue(files["bin.dat"]["binary"])
        self.assertEqual(files["src/renamed.py"]["status"], "R")
        self.assertEqual(files["src/renamed.py"]["old_path"], "src/m.py")

    def test_runs_from_subfolder_and_worktree(self):
        d = make_repo()
        write(d, "src/new.py", "x\n")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = wd.main(["--repo", os.path.join(d, "src"), "--json"])
        self.assertEqual(code, 0, err.getvalue())
        self.assertIn("src/new.py", [f["path"] for f in json.loads(out.getvalue())["files"]])
        wt = tempfile.mkdtemp(prefix="wd-wt-")
        os.rmdir(wt)
        sh(d, "worktree", "add", "-q", "-b", "side", wt)
        write(wt, "in_worktree.py", "x\n")
        code, out2, err2 = run(wt, "--json")
        self.assertEqual(code, 0, err2)
        self.assertEqual([f["path"] for f in json.loads(out2)["files"]], ["in_worktree.py"])

    def test_not_a_repo_returns_2(self):
        d = tempfile.mkdtemp(prefix="wd-plain-")
        code, _, err = run(d)
        self.assertEqual(code, 2)
        self.assertIn("저장소가 아니다", err)

    def test_clean_repo(self):
        d = make_repo()
        code, out, _ = run(d)
        self.assertEqual(code, 0)
        self.assertIn("변경 파일 0개", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
