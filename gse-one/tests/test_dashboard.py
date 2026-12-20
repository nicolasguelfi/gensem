#!/usr/bin/env python3
"""Unit tests for plugin/tools/dashboard.py (v0.81.0).

Regression guard for the pre-first-sprint baseline state: just after /gse:hug a
project has no active sprint. The canonical encoding is `current_sprint: 0`
(see src/templates/status.yaml + go.md Adopt Step 5 — Set baseline), but a
hand-authored or migrated status.yaml may carry an explicit `current_sprint:
null`. dashboard.py must coerce null -> 0 and render, NOT crash on the
f"sprint-{n:02d}" format (the v0.80.0 TypeError, reported from a Codex sandbox
run, which corrupted status.yaml with an invented `current_phase: initialization`).

Run: python3 -m unittest discover tests
Or:  python3 gse_generate.py --verify   (runs verify + tests)
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DASHBOARD = ROOT / "plugin" / "tools" / "dashboard.py"


def _run_dashboard(project_dir):
    """Run dashboard.py with cwd=project_dir, offline, to a temp output file.
    Returns (returncode, stdout, stderr, output_exists, error_marker_exists)."""
    out = Path(project_dir) / "out.html"
    proc = subprocess.run(
        [sys.executable, str(DASHBOARD), "--no-cdn", "--output", str(out)],
        cwd=str(project_dir), capture_output=True, text=True,
    )
    error_marker = Path(project_dir) / ".gse" / ".dashboard-error.yaml"
    return (proc.returncode, proc.stdout, proc.stderr,
            out.exists() and out.stat().st_size > 0, error_marker.exists())


def _make_project(tmp, status_body):
    gse = Path(tmp) / ".gse"
    gse.mkdir(parents=True)
    (gse / "status.yaml").write_text(status_body, encoding="utf-8")
    return tmp


class TestDashboardPreSprintBaseline(unittest.TestCase):

    def test_null_current_sprint_does_not_crash(self):
        """current_sprint: null (pre-sprint baseline) must render, not TypeError."""
        with tempfile.TemporaryDirectory() as tmp:
            _make_project(tmp, 'gse_version: "0.81.0"\n'
                               'current_sprint: null\n'
                               'current_phase: null\n'
                               'last_activity: hug\n')
            rc, out, err, produced, error_marker = _run_dashboard(tmp)
            self.assertEqual(rc, 0, f"dashboard exited {rc}; stderr:\n{err}")
            self.assertNotIn("Traceback", err)
            self.assertTrue(produced, "dashboard HTML was not produced")
            self.assertFalse(error_marker,
                             ".dashboard-error.yaml written — the null state was "
                             "treated as a failure instead of the pre-sprint baseline")

    def test_zero_current_sprint_renders(self):
        """current_sprint: 0 (canonical baseline) renders cleanly."""
        with tempfile.TemporaryDirectory() as tmp:
            _make_project(tmp, 'gse_version: "0.81.0"\n'
                               'current_sprint: 0\n'
                               'current_phase: LC01\n'
                               'last_activity: hug\n')
            rc, out, err, produced, error_marker = _run_dashboard(tmp)
            self.assertEqual(rc, 0, f"dashboard exited {rc}; stderr:\n{err}")
            self.assertTrue(produced)
            self.assertFalse(error_marker)

    def test_active_sprint_still_renders(self):
        """A normal active sprint (current_sprint: 3) is unaffected by the fix."""
        with tempfile.TemporaryDirectory() as tmp:
            _make_project(tmp, 'gse_version: "0.81.0"\n'
                               'current_sprint: 3\n'
                               'current_phase: LC02\n'
                               'last_activity: produce\n')
            rc, out, err, produced, error_marker = _run_dashboard(tmp)
            self.assertEqual(rc, 0, f"dashboard exited {rc}; stderr:\n{err}")
            self.assertTrue(produced)
            self.assertFalse(error_marker)


class TestParseYamlInlineComments(unittest.TestCase):
    """Regression (v0.90.1): `key: value   # comment` must yield `value`.

    Seen in a classroom rehearsal: config.yaml lines such as
    `protect_main: true   # block direct commits` were read as the string
    "true   # block direct commits", so booleans and numbers were not coerced.
    """

    @classmethod
    def setUpClass(cls):
        import importlib.util
        sys.dont_write_bytecode = True
        spec = importlib.util.spec_from_file_location("gse_dashboard", DASHBOARD)
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    def _parse(self, text):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "x.yaml"
            f.write_text(text, encoding="utf-8")
            return self.mod.parse_yaml_simple(f)

    def test_trailing_comments_are_dropped(self):
        r = self._parse(
            "hooks:\n"
            "  protect_main: true          # block direct commits\n"
            "  max_points: 10 # budget\n"
            "mode: lightweight  # comment\n"
            "section:   # parent with a comment\n"
            "  child: ok\n"
        )
        self.assertIs(r["hooks.protect_main"], True)
        self.assertEqual(r["hooks.max_points"], 10)
        self.assertEqual(r["mode"], "lightweight")
        self.assertEqual(r["section.child"], "ok")

    def test_hash_inside_quotes_or_words_is_kept(self):
        r = self._parse('title: "Sprint #1 # not a comment"\nref: issue#42\n')
        self.assertEqual(r["title"], "Sprint #1 # not a comment")
        self.assertEqual(r["ref"], "issue#42")


def _req(rid, status="approved", since=True):
    extra = f"- **Since:** sprint 1\n" if since else ""
    return f"### {rid} — Filter books by month\n\n- **Status:** {status}\n{extra}- **Priority:** Must\n\n"


def _write(root, rel, text):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def _fm(status):
    return f"---\ngse:\n  traces:\n    derives_from: []\n  status: {status}\n---\n\n"


class TestReqCounting(unittest.TestCase):
    """v0.93.7 (dashboard 1.2): REQ count = unique active ids of the latest reqs.md."""

    @classmethod
    def setUpClass(cls):
        import importlib.util
        sys.dont_write_bytecode = True
        spec = importlib.util.spec_from_file_location("gse_dashboard_reqs", DASHBOARD)
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    def collect(self, root):
        m = self.mod
        old = (m.ROOT, m.GSE_DIR, m.DOCS_DIR)
        m.ROOT, m.GSE_DIR, m.DOCS_DIR = Path(root), Path(root) / ".gse", Path(root) / "docs"
        try:
            return m.collect_data()
        finally:
            m.ROOT, m.GSE_DIR, m.DOCS_DIR = old

    def project(self, tmp, sprint=3):
        _make_project(tmp, f"current_sprint: {sprint}\ncurrent_phase: LC02\n")

    def test_carry_over_no_double_count_across_sprints(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.project(tmp)
            _write(tmp, "docs/archive/sprint-01/reqs.md", _fm("approved") + _req("REQ-003"))
            _write(tmp, "docs/sprints/sprint-02/reqs.md", _fm("approved") + _req("REQ-003") + _req("REQ-005", "draft"))
            _write(tmp, "docs/sprints/sprint-03/reqs.md",
                   _fm("draft") + _req("REQ-003") + _req("REQ-005", "draft") + _req("REQ-006"))
            _write(tmp, "docs/sprints/sprint-02/test-strategy.md",
                   _fm("draft") + "### TST-007 — t\n\n- **Validates:** REQ-003\n")
            d = self.collect(tmp)
            self.assertEqual(d["reqs_total"], 3)
            self.assertEqual(d["reqs_approved"], 2)   # per-REQ **Status:** bullet
            self.assertEqual(d["reqs_tested"], 1)

    def test_waived_req_counted_separately(self):
        # v0.93.8 (dashboard 1.2.1): a test waiver citing a DEC- is covered by a decision, not tested
        with tempfile.TemporaryDirectory() as tmp:
            self.project(tmp, 1)
            _write(tmp, "docs/sprints/sprint-01/reqs.md", _fm("approved") + _req("REQ-003")
                   + _req("REQ-104").rstrip("\n") + "\n- **Tests:** waived — DEC-004 (licence checked at release)\n\n"
                   + _req("REQ-005"))
            _write(tmp, "docs/sprints/sprint-01/test-strategy.md",
                   _fm("draft") + "### TST-007 — t\n\n- **Validates:** REQ-003\n")
            d = self.collect(tmp)
            self.assertEqual((d["reqs_total"], d["reqs_tested"], d["reqs_waived"]), (3, 1, 1))

    def test_old_format_union_deduplicated(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.project(tmp, 2)
            _write(tmp, "docs/sprints/sprint-01/reqs.md", _fm("approved") + _req("REQ-003", since=False))
            _write(tmp, "docs/sprints/sprint-02/reqs.md",
                   _fm("approved") + _req("REQ-003", since=False) + _req("REQ-005", since=False))
            self.assertEqual(self.collect(tmp)["reqs_total"], 2)

    def test_retired_excluded(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.project(tmp, 1)
            _write(tmp, "docs/sprints/sprint-01/reqs.md",
                   _fm("approved") + _req("REQ-012") + _req("REQ-003", "retired")
                   + "## Retired Requirements\n\n### REQ-004 — old export\n\n- **Priority:** Must\n")
            d = self.collect(tmp)
            self.assertEqual(d["reqs_total"], 1)
            self.assertEqual(d["reqs_approved"], 1)

    def test_seeded_folder_excluded(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.project(tmp, 2)
            _write(tmp, "docs/sprints/sprint-02/reqs.md", _fm("approved") + _req("REQ-003"))
            _write(tmp, "docs/sprints/sprint-03/reqs.md",
                   _fm("seeded") + _req("REQ-003") + _req("REQ-099"))
            _write(tmp, "docs/sprints/sprint-03/test-strategy.md", _fm("seeded") + "## Test Strategy\n")
            d = self.collect(tmp)
            self.assertEqual(d["sprint_history"], ["sprint-02"])
            self.assertEqual(d["reqs_total"], 1)
            self.assertFalse(d["has_test_strategy"])



class TestTaskStatusCounting(unittest.TestCase):
    """v0.93.7 (issue #18): only the TASK-level status is counted, not branch_status or test_evidence.status."""

    def test_nested_status_keys_are_not_counted(self):
        import importlib.util
        sys.dont_write_bytecode = True
        spec = importlib.util.spec_from_file_location("gse_dashboard_tasks", DASHBOARD)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        backlog = (
            "items:\n"
            "  - id: TASK-001\n"
            "    title: \"Filter books by month\"\n"
            "    status: done\n"
            "    git:\n"
            "      branch_status: null\n"
            "    test_evidence:\n"
            "      status: pass\n"
            "  - id: TASK-002\n"
            "    status: planned\n"
            "    git:\n"
            "      branch_status: planned\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "backlog.yaml"
            f.write_text(backlog, encoding="utf-8")
            self.assertEqual(mod.count_tasks_by_status(f), {"done": 1, "planned": 1})

if __name__ == "__main__":
    unittest.main()
