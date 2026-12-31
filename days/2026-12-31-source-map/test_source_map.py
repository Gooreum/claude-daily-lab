import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest

import source_map as sm

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.join(HERE, "samples", "proj")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def hooks_json(n):
    cmds = [{"type": "command", "command": "echo %d" % i} for i in range(n)]
    return json.dumps({"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": cmds}]}})


def make_project(root):
    """측정 글의 실험 구성: 모든 종류의 파일이 있는 프로젝트 + 홈."""
    proj, home = os.path.join(root, "proj"), os.path.join(root, "home")
    write(os.path.join(proj, "CLAUDE.md"), "p\n")
    write(os.path.join(proj, "CLAUDE.local.md"), "l\n")
    write(os.path.join(proj, ".claude", "rules", "a.md"), "r\n")
    write(os.path.join(proj, ".claude", "commands", "c.md"), "c\n")
    write(os.path.join(proj, ".claude", "settings.json"), hooks_json(1))
    write(os.path.join(proj, ".claude", "settings.local.json"), hooks_json(2))
    write(os.path.join(home, ".claude", "CLAUDE.md"), "u\n")
    return proj, home


def loaded(res):
    return {r["name"]: r["loads"] for r in res["rows"]}


class ParseTests(unittest.TestCase):
    def test_forms(self):
        self.assertEqual(sm.parse_sources("project,local"), ("project", "local"))
        self.assertEqual(sm.parse_sources("['project', \"user\"]"), ("project", "user"))
        self.assertEqual(sm.parse_sources("none"), ())
        self.assertEqual(sm.parse_sources("[]"), ())
        self.assertEqual(sm.parse_sources("default"), sm.DEFAULT)

    def test_duplicates_collapse(self):
        self.assertEqual(sm.parse_sources("local,local"), ("local",))

    def test_unknown_value_is_error(self):
        with self.assertRaises(sm.UsageError):
            sm.parse_sources("project,managed")


class MatrixTests(unittest.TestCase):
    """측정표(dev.to 12-30)의 칸을 하나씩 고정한다."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.proj, self.home = make_project(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_for(self, sources, **kw):
        return sm.analyze(sources, self.proj, self.home, **kw)

    def test_default_loads_everything(self):
        res = self.run_for(sm.DEFAULT)
        self.assertTrue(all(r["loads"] for r in res["rows"]))
        self.assertEqual(res["warnings"], [])

    def test_project_only(self):
        l = loaded(self.run_for(("project",)))
        self.assertTrue(l["CLAUDE.md"])
        self.assertTrue(l["규칙 .claude/rules/"])
        self.assertTrue(l["명령 .claude/commands/"])
        self.assertTrue(l["훅 .claude/settings.json"])
        self.assertFalse(l["CLAUDE.local.md"])
        self.assertFalse(l["훅 .claude/settings.local.json"])
        self.assertFalse(l["사용자 CLAUDE.md"])

    def test_local_only(self):
        l = loaded(self.run_for(("local",)))
        self.assertTrue(l["CLAUDE.local.md"])
        self.assertTrue(l["훅 .claude/settings.local.json"])
        for k in ("CLAUDE.md", "규칙 .claude/rules/", "명령 .claude/commands/",
                  "훅 .claude/settings.json", "사용자 CLAUDE.md"):
            self.assertFalse(l[k], k)

    def test_project_local_without_user(self):
        l = loaded(self.run_for(("project", "local")))
        self.assertFalse(l["사용자 CLAUDE.md"])
        self.assertTrue(l["훅 .claude/settings.local.json"])

    def test_user_only_reads_user_claude_md(self):
        l = loaded(self.run_for(("user",)))
        self.assertTrue(l["사용자 CLAUDE.md"])
        self.assertFalse(l["CLAUDE.md"])

    def test_empty_drops_all_file_hooks_with_counts(self):
        res = self.run_for(())
        dropped = [w["text"] for w in res["warnings"] if w["code"] == "hooks-dropped"]
        self.assertEqual(len(dropped), 2)
        self.assertTrue(any("settings.json의 훅 1개" in t for t in dropped))
        self.assertTrue(any("settings.local.json의 훅 2개" in t for t in dropped))

    def test_memory_loads_in_every_case(self):
        for sources in ((), ("project",), ("local",), ("user",), sm.DEFAULT):
            l = loaded(self.run_for(sources))
            self.assertTrue(l[sm.MEMORY_NOTE], sources)

    def test_memory_warning_only_when_narrowed(self):
        codes = lambda s: [w["code"] for w in self.run_for(s)["warnings"]]
        self.assertIn("memory-leak", codes(()))
        self.assertIn("memory-leak", codes(("project",)))
        self.assertNotIn("memory-leak", codes(sm.DEFAULT))

    def test_memory_off_removes_leak(self):
        res = self.run_for((), memory_off=True)
        self.assertNotIn("memory-leak", [w["code"] for w in res["warnings"]])
        self.assertFalse(loaded(res)[sm.MEMORY_NOTE])

    def test_ignored_files_are_reported(self):
        res = self.run_for(("project",))
        texts = " ".join(w["text"] for w in res["warnings"])
        self.assertIn("CLAUDE.local.md", texts)
        self.assertIn("'user'", texts)

    def test_absent_files_do_not_warn(self):
        os.remove(os.path.join(self.proj, "CLAUDE.local.md"))
        os.remove(os.path.join(self.proj, ".claude", "settings.local.json"))
        res = self.run_for(("project",), memory_off=True)
        self.assertNotIn("CLAUDE.local.md", " ".join(w["text"] for w in res["warnings"]))

    def test_settings_without_hooks_is_not_a_hook_warning(self):
        write(os.path.join(self.proj, ".claude", "settings.local.json"), '{"model": "x"}')
        res = self.run_for(("project",))
        self.assertFalse(any(w["code"] == "hooks-dropped" for w in res["warnings"]))

    def test_broken_settings_json_still_warns(self):
        write(os.path.join(self.proj, ".claude", "settings.local.json"), "{not json")
        self.assertEqual(sm.count_hooks(os.path.join(self.proj, ".claude", "settings.local.json")), -1)
        res = self.run_for(("project",))
        self.assertTrue(any(w["code"] == "hooks-dropped" for w in res["warnings"]))


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_finds_ts_and_py_forms(self):
        write(os.path.join(self.tmp, "a.ts"),
              'import { query } from "@anthropic-ai/claude-agent-sdk";\n'
              'query({ options: { settingSources: ["project", "local"] } });\n')
        write(os.path.join(self.tmp, "b.py"),
              "from claude_agent_sdk import ClaudeAgentOptions\n"
              "o = ClaudeAgentOptions(setting_sources=[])\n")
        found = {os.path.basename(p): v for p, _, v in sm.scan_code(self.tmp)}
        self.assertEqual(found["a.ts"], ("project", "local"))
        self.assertEqual(found["b.py"], ())

    def test_omitted_value_is_none(self):
        write(os.path.join(self.tmp, "c.py"),
              "from claude_agent_sdk import query\nquery(prompt='x')\n")
        self.assertEqual([v for _, _, v in sm.scan_code(self.tmp)], [None])

    def test_non_sdk_files_ignored(self):
        write(os.path.join(self.tmp, "d.ts"), "const settingSources = ['x'];\n")
        self.assertEqual(sm.scan_code(self.tmp), [])

    def test_node_modules_skipped(self):
        write(os.path.join(self.tmp, "node_modules", "x", "e.ts"),
              'import "@anthropic-ai/claude-agent-sdk"; settingSources: []\n')
        self.assertEqual(sm.scan_code(self.tmp), [])

    def test_unparsable_value_is_marked(self):
        write(os.path.join(self.tmp, "f.ts"),
              'import "@anthropic-ai/claude-agent-sdk";\nsettingSources: ["admin"]\n')
        vals = [v for _, _, v in sm.scan_code(self.tmp)]
        self.assertTrue(isinstance(vals[0], str) and vals[0].startswith("?"))


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.proj, self.home = make_project(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def call(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = sm.main(list(argv))
        return rc, out.getvalue(), err.getvalue()

    def test_explain_default_exit_0(self):
        rc, out, _ = self.call("explain", "default", "--project", self.proj, "--home", self.home)
        self.assertEqual(rc, 0)
        self.assertIn("경고 없음", out)

    def test_explain_empty_exit_1_and_lists_hooks(self):
        rc, out, _ = self.call("explain", "none", "--project", self.proj, "--home", self.home)
        self.assertEqual(rc, 1)
        self.assertIn("훅 1개", out)
        self.assertIn("자동 메모리는 읽힌다", out)

    def test_explain_json(self):
        rc, out, _ = self.call("explain", "project", "--project", self.proj,
                               "--home", self.home, "--json")
        data = json.loads(out)
        self.assertEqual(data["sources"], ["project"])
        self.assertEqual(rc, 1)

    def test_bad_value_exit_2(self):
        rc, _, err = self.call("explain", "team", "--project", self.proj)
        self.assertEqual(rc, 2)
        self.assertIn("알 수 없는 출처", err)

    def test_scan_sample_project(self):
        self.assertTrue(os.path.isdir(SAMPLE))
        rc, out, _ = self.call("scan", SAMPLE, "--home", self.home)
        self.assertIn("agent.ts:5", out)
        self.assertIn("생략(기본값", out)
        self.assertIn("worker.py", out)

    def test_scan_missing_dir_exit_2(self):
        rc, _, err = self.call("scan", os.path.join(self.tmp, "nope"))
        self.assertEqual(rc, 2)

    def test_scan_nothing_found_exit_0(self):
        empty = os.path.join(self.tmp, "empty")
        os.makedirs(empty)
        rc, out, _ = self.call("scan", empty)
        self.assertEqual(rc, 0)
        self.assertIn("찾지 못했다", out)

    def test_table_prints_all_cases(self):
        rc, out, _ = self.call("table")
        self.assertEqual(rc, 0)
        self.assertEqual(out.count("settingSources = ["), 6)


if __name__ == "__main__":
    unittest.main()
