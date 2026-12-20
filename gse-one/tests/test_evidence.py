#!/usr/bin/env python3
"""Unit tests for plugin/tools/evidence.py (v0.93.16 — issue #27).

During a real sprint the agent wrote by hand a campaign with no file, a test
count from an older run, and fix commits that did not exist. These tests hold
the tool to the contract: derive from the artefact, refuse when it is missing.

Run: python3 -m unittest discover tests
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "plugin" / "tools"))

import evidence  # noqa: E402

CAMPAIGN = """\
---
gse:
  id: TCP-004
  type: test-campaign
  traces:
    implements: [REQ-001]
    derives_from: [TASK-001]
  created: "2026-12-01T10:00:00Z"
---

# Test Campaign TCP-004

## Summary
- Executed: {n} tests ({n} unit, 0 integration, 0 E2E)
- Passed: {p} (x%)
- Failed: {f}
- Code coverage: 87.5%
"""

BACKLOG = """\
# unified backlog
items:
  - id: TASK-001          # first
    title: "Filter by month"
    status: review
    test_evidence:
      status: pass
      campaign_ref: docs/nowhere.md
      summary: "25 tests"
    origin: plan

  - id: TASK-002
    title: "Export"
    status: planned       # keep this comment
  - id: TASK-010
    title: "Other"
"""

REVIEW = """\
# Review — Sprint 1

### RVW-001 [HIGH] — First
- **perspective:** architect
- **status:** open
- **Detail:** the status: open word in prose stays

```
RVW-002 [LOW] — Second
  severity: LOW
  status: open          # open | fixed
  fixed_by_commit: ""   # optional
```

RVW-010 [LOW] — Tenth
  perspective: architect
  Detail: no status field here
"""


def git(*a):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *a],
                          capture_output=True, text=True, check=True).stdout.strip()


class Base(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory()
        os.chdir(self._tmp.name)
        Path(".gse").mkdir()
        self.reports = Path("docs/sprints/sprint-01/test-reports")
        self.reports.mkdir(parents=True)
        Path(".gse/backlog.yaml").write_text(BACKLOG, encoding="utf-8")
        self.review = Path("docs/sprints/sprint-01/review.md")
        self.review.write_text(REVIEW, encoding="utf-8")

    def tearDown(self):
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def campaign(self, n=19, p=19, f=0, name="campaign-2026-12-01-TASK-001.md"):
        path = self.reports / name
        path.write_text(CAMPAIGN.format(n=n, p=p, f=f), encoding="utf-8")
        return path

    def backlog(self):
        return Path(".gse/backlog.yaml").read_text(encoding="utf-8")

    def commit(self):
        git("init", "-q")
        git("add", "-A")
        git("commit", "-q", "-m", "x")
        return git("rev-parse", "HEAD")


class TestEvidenceWrite(Base):
    def test_replaces_block_and_keeps_the_rest(self):
        self.campaign()
        r = evidence.write_test_evidence("TASK-001")
        self.assertEqual(r["status"], "ok", r)
        b = self.backlog()
        self.assertIn('summary: "19/19 tests passed, coverage 87.5% (TCP-004)"', b)
        self.assertNotIn("docs/nowhere.md", b)
        self.assertEqual(b.count("test_evidence:"), 1)
        for kept in ("# unified backlog", "- id: TASK-001          # first", "    origin: plan\n\n",
                     "planned       # keep this comment", '"Other"'):
            self.assertIn(kept, b)

    def test_rewrite_is_idempotent(self):
        self.campaign()
        evidence.write_test_evidence("TASK-001")
        first = self.backlog()
        evidence.write_test_evidence("TASK-001")
        self.assertEqual(first, self.backlog())

    def test_failed_tests_give_fail(self):
        self.campaign(n=10, p=8, f=2)
        r = evidence.write_test_evidence("TASK-001")
        self.assertEqual((r["test_evidence"]["status"], r["test_evidence"]["pass_rate"]), ("fail", 80))

    def test_one_failure_in_many_is_never_100(self):
        self.campaign(n=10000, p=9999, f=1)
        r = evidence.write_test_evidence("TASK-001")
        self.assertEqual((r["test_evidence"]["status"], r["test_evidence"]["pass_rate"]), ("fail", 99.9))

    def test_refusals_leave_backlog_untouched(self):
        before = self.backlog()
        self.assertEqual(evidence.write_test_evidence("TASK-001")["status"], "error")
        self.assertEqual(evidence.write_test_evidence("TASK-001", "docs/none.md")["status"], "error")
        p = self.campaign()
        self.assertEqual(evidence.write_test_evidence("TASK-002", str(p))["status"], "error")
        self.campaign(n=0, p=0)
        self.assertEqual(evidence.write_test_evidence("TASK-001")["status"], "error")
        self.campaign(n=5, p=5, f=2)
        self.assertEqual(evidence.write_test_evidence("TASK-001")["status"], "error")
        self.assertEqual(before, self.backlog())

    def test_task_id_is_not_a_prefix_match(self):
        p = self.campaign()
        p.write_text(p.read_text().replace("TASK-001", "TASK-0010"), encoding="utf-8")
        self.assertEqual(evidence.write_test_evidence("TASK-001")["status"], "error")


class TestFixed(Base):
    def test_marks_each_layout(self):
        sha = self.commit()
        for rid in ("RVW-001", "RVW-002", "RVW-010"):
            r = evidence.mark_fixed(rid)
            self.assertEqual(r["status"], "ok", r)
            self.assertTrue(sha.startswith(r["fixed_by_commit"]))
        t = self.review.read_text(encoding="utf-8")
        self.assertIn("- **status:** fixed", t)
        self.assertIn("the status: open word in prose stays", t)
        self.assertEqual(t.count("fixed_by_commit"), 3)
        self.assertEqual(evidence.check()["unresolved_commits"], [])

    def test_unknown_commit_and_finding_are_refused(self):
        self.commit()
        before = self.review.read_text(encoding="utf-8")
        self.assertEqual(evidence.mark_fixed("RVW-001", "1926e")["status"], "error")
        self.assertEqual(evidence.mark_fixed("RVW-099")["status"], "error")
        self.assertEqual(before, self.review.read_text(encoding="utf-8"))


class TestCheck(Base):
    def test_reports_missing_campaign_and_commit(self):
        self.commit()
        self.review.write_text(REVIEW.replace('fixed_by_commit: ""', "fixed_by_commit: 1926e"), encoding="utf-8")
        r = evidence.check()
        self.assertFalse(r["clean"])
        self.assertEqual(r["unresolved_campaigns"][0]["task"], "TASK-001")
        self.assertEqual(r["unresolved_commits"][0]["finding"], "RVW-002")
        self.assertEqual(r["evidence_not_written_by_tool"], ["TASK-001"])

    def test_quick_and_skipped_tasks_are_not_reported(self):
        Path(".gse/backlog.yaml").write_text("""items:
  - id: TASK-001
    test_evidence:
      status: pass
      summary: "3/3"
    origin_ref: quick
  - id: TASK-002
    test_evidence:
      status: skipped
  - id: TASK-003
    test_evidence:
      status: pass
""", encoding="utf-8")
        self.assertEqual(evidence.check()["evidence_not_written_by_tool"], ["TASK-003"])

    def test_outside_git_commits_are_not_judged(self):
        self.review.write_text(REVIEW.replace('fixed_by_commit: ""', "fixed_by_commit: 1926e"), encoding="utf-8")
        r = evidence.check()
        self.assertEqual((r["git"], r["unresolved_commits"]), (False, []))

    def test_archived_sprint_still_resolves(self):
        self.campaign()
        evidence.write_test_evidence("TASK-001")
        Path("docs/archive").mkdir()
        Path("docs/sprints/sprint-01").rename("docs/archive/sprint-01")
        self.assertEqual(evidence.check()["unresolved_campaigns"], [])

    def test_template_backlog_is_clean(self):
        Path(".gse/backlog.yaml").write_text(
            (ROOT / "src/templates/backlog.yaml").read_text(encoding="utf-8"), encoding="utf-8")
        self.assertTrue(evidence.check()["clean"], evidence.check())

    def test_cli_exit_codes(self):
        tool = str(ROOT / "plugin" / "tools" / "evidence.py")
        ok = subprocess.run([sys.executable, "-B", tool, "check"], capture_output=True, text=True)
        self.assertEqual((ok.returncode, json.loads(ok.stdout)["status"]), (0, "ok"))
        ko = subprocess.run([sys.executable, "-B", tool], capture_output=True, text=True)
        self.assertEqual(ko.returncode, 2)


if __name__ == "__main__":
    unittest.main()
