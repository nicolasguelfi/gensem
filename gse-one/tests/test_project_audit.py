#!/usr/bin/env python3
"""Unit tests for plugin/tools/project-audit.py (the /gse:audit deterministic engine).

History:
- 2026-12-03 v0.93.6: parse_yaml_simple kept inline comments as part of the value, so
  `current_sprint: 2   # ...` (the shape of templates/status.yaml) crashed the audit with
  ValueError in get_current_sprint_dir on every project created from the template.
"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "plugin" / "tools" / "project-audit.py"
spec = importlib.util.spec_from_file_location("project_audit", TOOL)
project_audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(project_audit)


class ParseYamlSimpleInlineComments(unittest.TestCase):
    def parse(self, text):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "s.yaml"
            p.write_text(text, encoding="utf-8")
            return project_audit.parse_yaml_simple(p)

    def test_inline_comment_after_integer_is_dropped(self):
        r = self.parse("current_sprint: 2                      # 0 = pre-first-sprint baseline\n")
        self.assertEqual(r["current_sprint"], 2)

    def test_inline_comment_after_nested_value_is_dropped(self):
        r = self.parse("testing:\n  pyramid: auto     # auto | custom\n")
        self.assertEqual(r["testing.pyramid"], "auto")

    def test_hash_inside_quoted_value_is_kept(self):
        r = self.parse('title: "issue #15 and #16"\n')
        self.assertEqual(r["title"], "issue #15 and #16")

    def test_template_status_parses_to_integer_sprint(self):
        tpl = Path(__file__).resolve().parent.parent / "src" / "templates" / "status.yaml"
        r = project_audit.parse_yaml_simple(tpl)
        self.assertEqual(r["current_sprint"], 0)


class ActivityHistoryCoherenceIsFast(unittest.TestCase):
    """2026-12-03: a nested-quantifier regex backtracked for minutes on a real plan.yaml."""

    def test_large_plan_finishes_and_reads_completed(self):
        import time
        with tempfile.TemporaryDirectory() as d:
            gse = Path(d) / ".gse"; gse.mkdir()
            filler = "".join(f"  note_{i}: value {i}\n" for i in range(400))
            (gse / "plan.yaml").write_text(
                "workflow:\n" + filler + "  completed:\n    - activity: reqs\n      at: x\n    - { activity: design, at: y }\n"
                "  pending:\n    - tests\n", encoding="utf-8")
            (gse / "status.yaml").write_text("activity_history:\n  - activity: reqs\n", encoding="utf-8")
            old = project_audit.GSE_DIR
            project_audit.GSE_DIR = gse
            try:
                t0 = time.time()
                found = project_audit.check_activity_history_coherence([0])
                self.assertLess(time.time() - t0, 2.0)
            finally:
                project_audit.GSE_DIR = old
            self.assertEqual(len(found), 1)
            self.assertIn("design", found[0].evidence)


if __name__ == "__main__":
    unittest.main()
