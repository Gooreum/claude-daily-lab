import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr

import desktop_patch_check as d

HERE = os.path.dirname(os.path.abspath(__file__))
INV = os.path.join(HERE, "samples", "inventory.csv")


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = d.main(argv)
    return rc, out.getvalue(), err.getvalue()


class TestParse(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(d.parse_version("20.3155.2"), (20, 3155, 2))

    def test_v_prefix_and_space(self):
        self.assertEqual(d.parse_version(" v20.3155.2 "), (20, 3155, 2))

    def test_two_parts_padded(self):
        self.assertEqual(d.parse_version("20.9"), (20, 9, 0))

    def test_invalid(self):
        for bad in ["", "abc", "20", "20.x.1", "1.2.3-beta", None]:
            self.assertIsNone(d.parse_version(bad), bad)

    def test_numeric_not_lexical(self):
        # 문자열 비교였다면 "20.9373.0" < "20.10000.0" 이 거꾸로 나온다
        self.assertGreater(d.parse_version("20.10000.0"), d.parse_version("20.9373.0"))


class TestJudgeKnownChannel(unittest.TestCase):
    def test_stable_boundary(self):
        self.assertEqual(d.judge("20.3155.2", "stable")[0], d.PATCHED)
        self.assertEqual(d.judge("20.3155.1", "stable")[0], d.UNPATCHED)

    def test_latest_boundary(self):
        self.assertEqual(d.judge("20.9373.0", "latest")[0], d.PATCHED)
        self.assertEqual(d.judge("20.9372.9", "latest")[0], d.UNPATCHED)

    def test_staggered_boundary(self):
        self.assertEqual(d.judge("19.39161.8", "staggered")[0], d.PATCHED)
        self.assertEqual(d.judge("19.39161.7", "staggered")[0], d.UNPATCHED)

    def test_channel_case_and_space(self):
        self.assertEqual(d.judge("20.3155.2", " Stable ")[0], d.PATCHED)

    def test_same_version_differs_by_channel(self):
        self.assertEqual(d.judge("20.5000.0", "stable")[0], d.PATCHED)
        self.assertEqual(d.judge("20.5000.0", "latest")[0], d.UNPATCHED)


class TestJudgeUnknownChannel(unittest.TestCase):
    def test_above_all(self):
        self.assertEqual(d.judge("20.9373.0")[0], d.PATCHED)
        self.assertEqual(d.judge("21.0.0")[0], d.PATCHED)

    def test_below_all(self):
        self.assertEqual(d.judge("19.39161.7")[0], d.UNPATCHED)
        self.assertEqual(d.judge("18.1.0")[0], d.UNPATCHED)

    def test_in_between_is_ambiguous(self):
        st, why = d.judge("20.5000.0")
        self.assertEqual(st, d.AMBIGUOUS)
        self.assertIn("latest", why)

    def test_strange_channel_name_treated_as_unknown(self):
        st, why = d.judge("20.5000.0", "beta")
        self.assertEqual(st, d.AMBIGUOUS)
        self.assertIn("beta", why)

    def test_invalid_version(self):
        self.assertEqual(d.judge("abc", "stable")[0], d.INVALID)


class TestInventory(unittest.TestCase):
    def write(self, text):
        f = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8")
        f.write(text)
        f.close()
        self.addCleanup(os.unlink, f.name)
        return f.name

    def test_sample_counts(self):
        rc, out, _ = run(["--inventory", INV, "--json"])
        data = json.loads(out)
        self.assertEqual(data["counts"], {"patched": 3, "unpatched": 4, "ambiguous": 1, "invalid": 1})
        self.assertEqual(rc, 1)

    def test_all_patched_exit_zero(self):
        p = self.write("host,version,channel\na,20.9373.0,latest\nb,20.3155.2,stable\n")
        rc, out, _ = run(["--inventory", p])
        self.assertEqual(rc, 0)
        self.assertIn("패치됨 2", out)

    def test_channel_column_optional(self):
        p = self.write("host,version\na,21.0.0\n")
        rc, _, _ = run(["--inventory", p])
        self.assertEqual(rc, 0)

    def test_header_case_insensitive_and_bom_and_blank_lines(self):
        p = self.write("﻿Host,Version,Channel\n\na,20.3155.2,stable\n\n")
        rc, out, _ = run(["--inventory", p, "--json"])
        self.assertEqual(rc, 0)
        self.assertEqual(len(json.loads(out)["results"]), 1)

    def test_missing_columns_is_usage_error(self):
        p = self.write("name,ver\na,1.2.3\n")
        rc, _, err = run(["--inventory", p])
        self.assertEqual(rc, 2)
        self.assertIn("host", err)

    def test_missing_file(self):
        rc, _, err = run(["--inventory", os.path.join(HERE, "nope.csv")])
        self.assertEqual(rc, 2)
        self.assertIn("오류", err)

    def test_invalid_row_makes_exit_one(self):
        p = self.write("host,version,channel\na,20.9373.0,latest\nb,zzz,\n")
        rc, _, _ = run(["--inventory", p])
        self.assertEqual(rc, 1)


class TestCli(unittest.TestCase):
    def test_single_patched(self):
        rc, out, _ = run(["--version", "20.3155.2", "--channel", "stable"])
        self.assertEqual(rc, 0)
        self.assertIn("패치됨", out)

    def test_single_unpatched(self):
        rc, _, _ = run(["--version", "20.0.0", "--channel", "stable"])
        self.assertEqual(rc, 1)

    def test_single_invalid_is_usage_error(self):
        rc, _, _ = run(["--version", "latest"])
        self.assertEqual(rc, 2)

    def test_needs_exactly_one_mode(self):
        self.assertEqual(run([])[0], 2)
        self.assertEqual(run(["--version", "1.2.3", "--inventory", INV])[0], 2)

    def test_thresholds_text_has_all_numbers_and_source(self):
        rc, out, _ = run(["--thresholds"])
        self.assertEqual(rc, 0)
        for s in ["20.3155.2", "20.9373.0", "19.39161.8", "support.claude.com"]:
            self.assertIn(s, out)

    def test_threshold_constants_match_official_text(self):
        self.assertEqual(d.THRESHOLDS, {"stable": (20, 3155, 2), "latest": (20, 9373, 0), "staggered": (19, 39161, 8)})


if __name__ == "__main__":
    unittest.main()
