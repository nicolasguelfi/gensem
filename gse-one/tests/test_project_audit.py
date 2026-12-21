#!/usr/bin/env python3
"""Unit tests for plugin/tools/project-audit.py (the /gse:audit deterministic engine).

History:
- 2026-12-03 v0.93.6: parse_yaml_simple kept inline comments as part of the value, so
  `current_sprint: 2   # ...` (the shape of templates/status.yaml) crashed the audit with
  ValueError in get_current_sprint_dir on every project created from the template.
- 2026-12-04 v0.93.7: Check 16 `traceability` (REQ <-> TST across docs/sprints + docs/archive),
  `--check` selector, retired REQs skipped by Check 2, seeded files ignored by existence checks.
- 2026-12-04 v0.93.8 (engine 0.2.1): test waiver `**Tests:** waived — DEC-NNN (reason)` on a REQ —
  Check 16 no longer reports the waived Must REQ every sprint; an unknown DEC- id is LOW.
- 2026-12-20 v0.93.16 (engine 0.3.0): Check 17 `evidence-references` (issue #27).
- 2026-12-21 v0.93.37 (engine 0.4.0): Check 18 `decision-authorship` (issue #37) — an agent answered
  cancelled Gates by itself and recorded `Decided by: agent`; 104 of 208 records of the first cohort
  had no readable author.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import time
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


class EvidenceReferences(unittest.TestCase):
    """2026-12-20 (#27): campaigns and fix commits that exist nowhere were recorded as facts."""

    def test_missing_campaign_is_high(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".gse").mkdir()
            (Path(d) / ".gse/backlog.yaml").write_text(
                "items:\n  - id: TASK-001\n    test_evidence:\n      status: pass\n"
                "      campaign_ref: docs/none.md\n", encoding="utf-8")
            r = subprocess.run([sys.executable, "-B", str(TOOL), "--check", "evidence-references", "--json"],
                               capture_output=True, text=True, cwd=d)
            found = json.loads(r.stdout)["findings"]
            self.assertEqual([f["severity"] for f in found], ["HIGH", "LOW"])
            self.assertEqual(r.returncode, 2)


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


def _req(rid, title="Filter books by month", status="approved", priority="Must",
         since=1, changed="—", feature="reading-filter", traces=None):
    lines = [f"### {rid} — {title}", ""]
    if since is not None:
        lines += [f"- **Feature:** {feature}", f"- **Status:** {status}",
                  f"- **Since:** sprint {since}", f"- **Changed:** {changed}"]
    elif status:
        lines += [f"- **Status:** {status}"]
    lines += ["- **Type:** functional", f"- **Priority:** {priority}"]
    if traces:
        lines += [f"- **Traces:** {traces}"]
    return "\n".join(lines) + "\n\n"


def _reqs_md(active, retired="", status="approved"):
    return (f"---\ngse:\n  type: requirement\n  traces:\n    derives_from: []\n  status: {status}\n---\n\n"
            "# Requirements\n\n## Functional Requirements\n\n" + active
            + "## Non-Functional Requirements\n\n## Retired Requirements\n\n" + retired
            + "## Traceability Matrix\n\n| Req ID | Feature |\n")


def _tst(tid, reqs, bullet="Validates"):
    return f"### {tid} — test\n\n- **{bullet}:** {reqs}\n- **Level:** unit\n\n"


def _strategy_md(tsts, status="draft"):
    return (f"---\ngse:\n  type: test\n  traces:\n    implements: [REQ-999]\n  status: {status}\n---\n\n"
            "## Test Strategy\n\n- **Framework:** pytest\n\n## Unit Tests\n\n" + tsts)


class _ProjectFixture(unittest.TestCase):
    """Temp project; points project_audit.ROOT / GSE_DIR / DOCS_DIR at it."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / ".gse").mkdir()
        self._old = (project_audit.ROOT, project_audit.GSE_DIR, project_audit.DOCS_DIR)
        project_audit.ROOT = self.root
        project_audit.GSE_DIR = self.root / ".gse"
        project_audit.DOCS_DIR = self.root / "docs"
        self.status(1)

    def tearDown(self):
        project_audit.ROOT, project_audit.GSE_DIR, project_audit.DOCS_DIR = self._old
        self._tmp.cleanup()

    def status(self, sprint, phase="LC02"):
        (self.root / ".gse" / "status.yaml").write_text(
            f"current_sprint: {sprint}   # comment\ncurrent_phase: {phase}\n", encoding="utf-8")

    def write(self, rel, text):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def trace(self):
        return project_audit.check_traceability([0])

    def titles(self, findings=None):
        return sorted((f.severity, f.title) for f in (self.trace() if findings is None else findings))


class ReqTstTraceability(_ProjectFixture):

    def test_clean_project_has_no_finding(self):
        self.write("docs/sprints/sprint-01/reqs.md", _reqs_md(_req("REQ-003")))
        self.write("docs/sprints/sprint-01/test-strategy.md", _strategy_md(_tst("TST-007", "REQ-003")))
        self.assertEqual(self.trace(), [])

    def test_no_reqs_file_no_finding(self):
        self.assertEqual(self.trace(), [])

    def test_archive_dirs_are_included(self):
        # TST in the archive validates a REQ of the live latest reqs.md
        self.status(3)
        self.write("docs/archive/sprint-01/reqs.md", _reqs_md(_req("REQ-003")))
        self.write("docs/archive/sprint-01/test-strategy.md", _strategy_md(_tst("TST-007", "REQ-003")))
        self.write("docs/sprints/sprint-03/reqs.md", _reqs_md(_req("REQ-003") + _req("REQ-005", since=2)))
        self.write("docs/sprints/sprint-03/test-strategy.md", _strategy_md(_tst("TST-010", "REQ-005")))
        self.assertEqual(self.trace(), [])
        dirs = [d.name for d in project_audit._all_sprint_dirs()]
        self.assertEqual(dirs, ["sprint-01", "sprint-03"])

    def test_must_req_without_tst_is_medium(self):
        self.status(2)
        self.write("docs/sprints/sprint-02/reqs.md", _reqs_md(_req("REQ-003") + _req("REQ-005")))
        self.write("docs/sprints/sprint-02/test-strategy.md", _strategy_md(_tst("TST-007", "REQ-003")))
        self.assertEqual(self.titles(), [("MEDIUM", "Must REQ without TST: REQ-005")])

    def test_should_req_without_tst_is_not_reported(self):
        self.write("docs/sprints/sprint-01/reqs.md", _reqs_md(_req("REQ-003", priority="Should")))
        self.assertEqual(self.trace(), [])

    def test_retired_req_excluded_from_must_without_tst(self):
        self.status(2)
        self.write("docs/sprints/sprint-02/reqs.md",
                   _reqs_md(_req("REQ-005"), retired=_req("REQ-003", status="retired")))
        self.write("docs/sprints/sprint-02/test-strategy.md", _strategy_md(_tst("TST-010", "REQ-005")))
        self.assertEqual(self.trace(), [])

    def test_req_in_retired_section_without_status_bullet_is_retired(self):
        self.write("docs/sprints/sprint-01/reqs.md",
                   _reqs_md("", retired=_req("REQ-003", status=None, since=None)))
        self.assertEqual(project_audit._parse_reqs(self.root / "docs/sprints/sprint-01/reqs.md")
                         ["REQ-003"]["status"], "retired")

    def test_tst_of_retired_req_is_low(self):
        self.status(2)
        self.write("docs/sprints/sprint-02/reqs.md",
                   _reqs_md(_req("REQ-005"), retired=_req("REQ-003", status="retired")))
        self.write("docs/sprints/sprint-02/test-strategy.md",
                   _strategy_md(_tst("TST-007", "REQ-003") + _tst("TST-010", "REQ-005")))
        self.assertEqual(self.titles(), [("LOW", "TST of retired REQ: TST-007")])

    def test_superseded_req(self):
        # REQ-012 (month picker) replaces REQ-003 (free text); TST-007 still points at REQ-003.
        self.status(3)
        self.write("docs/sprints/sprint-03/reqs.md", _reqs_md(
            _req("REQ-012", since=3, traces="derives_from (—) | tested_by (—) | supersedes (REQ-003) | superseded_by (—)"),
            retired=_req("REQ-003", status="retired",
                         traces="derives_from (—) | tested_by (TST-007) | supersedes (—) | superseded_by (REQ-012)")))
        self.write("docs/sprints/sprint-01/test-strategy.md", _strategy_md(_tst("TST-007", "REQ-003")))
        self.write("docs/sprints/sprint-03/test-strategy.md", _strategy_md(_tst("TST-020", "REQ-012")))
        found = self.trace()
        self.assertEqual(self.titles(found), [("LOW", "TST of retired REQ: TST-007")])
        self.assertIn("REQ-012", found[0].recommendation)
        parsed = project_audit._parse_reqs(self.root / "docs/sprints/sprint-03/reqs.md")
        self.assertEqual(parsed["REQ-012"]["supersedes"], ["REQ-003"])
        self.assertEqual(parsed["REQ-003"]["superseded_by"], ["REQ-012"])
        self.assertEqual(parsed["REQ-003"]["supersedes"], [])

    def test_req_id_lost_is_high_when_latest_is_carry_over(self):
        self.status(2)
        self.write("docs/archive/sprint-01/reqs.md", _reqs_md(_req("REQ-003") + _req("REQ-004")))
        self.write("docs/sprints/sprint-02/reqs.md", _reqs_md(_req("REQ-003")))
        self.write("docs/sprints/sprint-02/test-strategy.md", _strategy_md(_tst("TST-007", "REQ-003")))
        found = self.trace()
        self.assertEqual(self.titles(found), [("HIGH", "REQ id lost: REQ-004")])
        self.assertEqual(found[0].category, "traceability")
        self.assertIn("docs/archive/sprint-01/reqs.md", found[0].evidence)

    def test_req_id_lost_skipped_when_latest_is_old_format(self):
        self.status(2)
        self.write("docs/sprints/sprint-01/reqs.md", _reqs_md(_req("REQ-003", since=None, priority="Could")))
        self.write("docs/sprints/sprint-02/reqs.md", _reqs_md(_req("REQ-005", since=None, priority="Could")))
        self.assertEqual(self.trace(), [])

    def test_three_link_forms(self):
        self.status(2)
        self.write("docs/sprints/sprint-02/reqs.md",
                   _reqs_md(_req("REQ-003") + _req("REQ-005") + _req("REQ-006") + _req("REQ-007")))
        self.write("docs/sprints/sprint-01/test-strategy.md",
                   _strategy_md(_tst("TST-007", "REQ-003") + _tst("TST-008", "REQ-005", bullet="Implements")))
        self.write("docs/sprints/sprint-02/tests/TST-011.md",
                   "---\ngse:\n  type: test\n  level: unit\n  status: draft\n  traces:\n"
                   "    validates: [REQ-006]\n    implements: [DES-003]\n---\n\n# TST-011 — export\n")
        self.write("docs/sprints/sprint-02/tests/export-block.md",
                   "---\ngse:\n  id: TST-012\n  traces:\n    validates:\n      - REQ-007\n---\n\nBody\n")
        self.assertEqual(self.trace(), [])
        tsts = project_audit._parse_tsts(self.root / "docs/sprints/sprint-02/tests/TST-011.md")
        self.assertEqual(tsts, {"TST-011": ["REQ-006"]})
        tsts = project_audit._parse_tsts(self.root / "docs/sprints/sprint-01/test-strategy.md")
        self.assertEqual(tsts, {"TST-007": ["REQ-003"], "TST-008": ["REQ-005"]})  # doc rollup ignored

    def test_tst_to_unknown_req_is_medium(self):
        self.write("docs/sprints/sprint-01/reqs.md", _reqs_md(_req("REQ-003")))
        self.write("docs/sprints/sprint-01/test-strategy.md",
                   _strategy_md(_tst("TST-007", "REQ-003") + _tst("TST-009", "REQ-042")))
        self.assertEqual(self.titles(), [("MEDIUM", "TST → unknown REQ: TST-009")])

    def test_current_sprint_ignored_before_its_tests(self):
        self.status(2)
        self.write("docs/sprints/sprint-01/test-strategy.md", _strategy_md(_tst("TST-007", "REQ-003")))
        self.write("docs/sprints/sprint-02/reqs.md", _reqs_md(
            _req("REQ-003") + _req("REQ-005", since=2) + _req("REQ-004", changed="sprint 2 — CSV columns")))
        self.assertEqual(self.trace(), [])
        # once the current sprint has a TST, its untested Must REQs are reported
        self.write("docs/sprints/sprint-02/test-strategy.md", _strategy_md(_tst("TST-010", "REQ-005")))
        self.assertEqual(self.titles(), [("MEDIUM", "Must REQ without TST: REQ-004")])

    def test_seeded_latest_reqs_is_the_reference(self):
        self.status(2)
        self.write("docs/sprints/sprint-02/reqs.md", _reqs_md(_req("REQ-003") + _req("REQ-005")))
        self.write("docs/sprints/sprint-02/test-strategy.md",
                   _strategy_md(_tst("TST-007", "REQ-003") + _tst("TST-010", "REQ-005")))
        self.write("docs/sprints/sprint-03/reqs.md", _reqs_md(_req("REQ-003"), status="seeded"))
        self.assertEqual(self.titles(), [("HIGH", "REQ id lost: REQ-005")])

    def test_performance_20_sprints_50_reqs(self):
        self.status(20)
        for n in range(1, 21):
            reqs = "".join(_req(f"REQ-{i:03d}", since=1) for i in range(1, 51))
            tsts = "".join(_tst(f"TST-{n * 100 + i:04d}", f"REQ-{i:03d}") for i in range(1, 51))
            base = "archive" if n < 15 else "sprints"
            self.write(f"docs/{base}/sprint-{n:02d}/reqs.md", _reqs_md(reqs))
            self.write(f"docs/{base}/sprint-{n:02d}/test-strategy.md", _strategy_md(tsts))
        t0 = time.time()
        found = self.trace()
        self.assertLess(time.time() - t0, 2.0)
        self.assertEqual(found, [])


class ReqTestWaiver(_ProjectFixture):
    """v0.93.8: a REQ verified without a dedicated test carries `**Tests:** waived — DEC-NNN (reason)`."""

    WAIVER = "- **Tests:** waived — DEC-004 (licence checked once at release, no automated test)\n"

    def decisions(self, *ids):
        self.write(".gse/decisions.md", "# Decision Journal\n\n" + "".join(
            f"### {d} — Publish under the MIT licence\n\n- **Sprint:** 1\n\n" for d in ids))

    def reqs_with_waiver(self, waiver=None):
        waived = _req("REQ-104", title="MIT licence").rstrip("\n") + "\n" + (waiver or self.WAIVER) + "\n"
        self.write("docs/sprints/sprint-02/reqs.md", _reqs_md(_req("REQ-003") + waived))
        self.write("docs/sprints/sprint-02/test-strategy.md", _strategy_md(_tst("TST-007", "REQ-003")))

    def test_waived_req_with_known_decision_is_not_flagged(self):
        self.status(2)
        self.decisions("DEC-003", "DEC-004")
        self.reqs_with_waiver()
        self.assertEqual(self.trace(), [])
        r = project_audit._parse_reqs(self.root / "docs/sprints/sprint-02/reqs.md")["REQ-104"]
        self.assertTrue(r["tests_waived"])
        self.assertEqual(r["waiver_dec"], "DEC-004")

    def test_waiver_citing_unknown_decision_is_low(self):
        self.status(2)
        self.decisions("DEC-003")
        self.reqs_with_waiver()
        self.assertEqual(self.titles(), [("LOW", "Test waiver cites unknown decision: REQ-104 → DEC-004")])

    def test_waiver_without_decisions_file_is_low(self):
        self.status(2)
        self.reqs_with_waiver()
        self.assertEqual(self.titles(), [("LOW", "Test waiver cites unknown decision: REQ-104 → DEC-004")])

    def test_waiver_without_dec_id_is_still_reported(self):
        self.status(2)
        self.reqs_with_waiver("- **Tests:** waived (checked by hand)\n")
        self.assertEqual(self.titles(), [("MEDIUM", "Must REQ without TST: REQ-104")])

    def test_waived_req_that_gets_a_tst_is_fine(self):
        self.status(2)
        self.reqs_with_waiver()  # no decisions.md: the TST makes the waiver moot
        self.write("docs/sprints/sprint-02/test-strategy.md",
                   _strategy_md(_tst("TST-007", "REQ-003") + _tst("TST-012", "REQ-104")))
        self.assertEqual(self.trace(), [])

    def test_inline_compact_layout(self):
        self.status(2)
        self.write(".gse/decisions.md", "### DEC-002 — Trunk holds the full app\n")
        self.write("docs/sprints/sprint-02/reqs.md", _reqs_md(
            "### REQ-104 — Trunk holds the full app\n"
            "- **type:** non-functional · **priority:** must · **tests:** waived — DEC-002\n"
            "- **Since:** sprint 1\n\n"))
        self.assertEqual(self.trace(), [])
        r = project_audit._parse_reqs(self.root / "docs/sprints/sprint-02/reqs.md")["REQ-104"]
        self.assertEqual((r["tests_waived"], r["waiver_dec"]), (True, "DEC-002"))


class RetiredAndSeededInOtherChecks(_ProjectFixture):

    def test_check2_skips_retired_reqs(self):
        self.write("docs/sprints/sprint-01/reqs.md",
                   _reqs_md(_req("REQ-005", priority="Could"), retired=_req("REQ-003", status="retired")))
        (self.root / ".gse" / "backlog.yaml").write_text(
            "tasks:\n  - id: TASK-001\n    traces:\n      derives_from: [REQ-003]\n", encoding="utf-8")
        self.assertEqual(project_audit.check_test_evidence([0]), [])

    def test_check3_and_check9_treat_seeded_file_as_absent(self):
        (self.root / ".gse" / "config.yaml").write_text("lifecycle:\n  mode: full\n", encoding="utf-8")
        (self.root / ".gse" / "plan.yaml").write_text(
            "workflow:\n  completed:\n    - activity: reqs\n", encoding="utf-8")
        self.write("docs/sprints/sprint-01/reqs.md", _reqs_md(_req("REQ-003"), status="seeded"))
        self.write("docs/sprints/sprint-01/test-strategy.md", _strategy_md(""))
        self.write("docs/sprints/sprint-01/design.md", "---\ngse:\n  status: draft\n---\n")
        c3 = [f.title for f in project_audit.check_required_files([0])]
        self.assertEqual(c3, ["Sprint artefact missing: reqs.md"])
        c9 = project_audit.check_workflow_completed_artefacts([0])
        self.assertEqual(len(c9), 1)
        self.assertIn("reqs.md", c9[0].title)
        # once an activity works on it (status draft), it counts
        self.write("docs/sprints/sprint-01/reqs.md", _reqs_md(_req("REQ-003"), status="draft"))
        self.assertEqual(project_audit.check_workflow_completed_artefacts([0]), [])

    def test_check7_ignores_seeded_strategy(self):
        self.write("docs/sprints/sprint-01/test-strategy.md", _strategy_md("", status="seeded"))
        self.assertEqual(project_audit.check_test_reports_non_empty([0]), [])


class CheckSelectorCli(unittest.TestCase):

    def run_tool(self, cwd, *args):
        return subprocess.run([sys.executable, str(TOOL), *args], cwd=cwd, capture_output=True, text=True)

    def test_check_traceability_only_json(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / ".gse").mkdir()
            (root / ".gse" / "status.yaml").write_text("current_sprint: 1\n", encoding="utf-8")
            sd = root / "docs" / "sprints" / "sprint-01"
            sd.mkdir(parents=True)
            (sd / "reqs.md").write_text(_reqs_md(_req("REQ-003")), encoding="utf-8")
            (sd / "test-strategy.md").write_text(_strategy_md(_tst("TST-009", "REQ-042")), encoding="utf-8")
            proc = self.run_tool(d, "--check", "traceability", "--json")
            out = json.loads(proc.stdout)
            self.assertEqual(out["audit_version"], "0.4.0")
            self.assertEqual(out["checks"], ["traceability"])
            # no dashboard-freshness finding although docs/dashboard.html is missing
            self.assertEqual({f["category"] for f in out["findings"]}, {"traceability"})
            self.assertEqual(sorted(f["title"] for f in out["findings"]),
                             ["Must REQ without TST: REQ-003", "TST → unknown REQ: TST-009"])
            self.assertEqual(proc.returncode, 1)
            # comma-separated and repeated forms
            out2 = json.loads(self.run_tool(d, "--check", "traceability,req-format", "--check", "intent",
                                            "--json").stdout)
            self.assertEqual(out2["checks"], ["req-format", "intent", "traceability"])

    def test_unknown_check_name_exits_2(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".gse").mkdir()
            proc = self.run_tool(d, "--check", "no-such-check")
            self.assertEqual(proc.returncode, 2)
            self.assertIn("no-such-check", proc.stderr)

    def test_eighteen_checks_registered(self):
        self.assertEqual(len(project_audit.CHECKS), 18)
        self.assertEqual(project_audit.CHECKS[-1][0], "decision-authorship")


def _dec(num, tier="Gate", status="accepted", sprint=1, by="user", reviewed=None, bold=True):
    b = "**" if bold else ""
    lines = [f"### DEC-{num:03d} — Decision {num}", "",
             f"- {b}Sprint:{b} {sprint}", f"- {b}Type:{b} architectural", f"- {b}Tier:{b} {tier}",
             f"- {b}Decision:{b} something", f"- {b}Status:{b} {status}"]
    if by is not None:
        lines.append(f"- {b}Decided by:{b} {by}")
    if reviewed:
        lines.append(f"- {b}Reviewed:{b} {reviewed}")
    return "\n".join(lines) + "\n\n"


class DecisionAuthorship(_ProjectFixture):
    """2026-12-21 (#37): who answered the Gates, read from the decision journal."""

    HEADER = ("# Decision Journal\n\n## Format\n\n### DEC-NNN — <Short title>\n\n"
              "- **Tier:** Gate | Inform | Auto\n- **Status:** draft | pending | accepted | superseded\n"
              "  <!-- pending: a Gate raised and not answered -->\n"
              "- **Decided by:** user | agent | agent (delegated)\n\n")

    def run_check(self):
        return sorted((f.severity, f.title) for f in project_audit.check_decision_authorship([0]))

    def journal(self, *entries):
        self.write(".gse/decisions.md", self.HEADER + "".join(entries))

    def test_no_journal_no_finding(self):
        self.assertEqual(self.run_check(), [])

    def test_template_placeholder_is_not_an_entry(self):
        self.journal()
        self.assertEqual(project_audit._parse_decisions(), [])
        self.assertEqual(self.run_check(), [])

    def test_clean_journal(self):
        self.journal(_dec(1), _dec(2, tier="Inform", by="agent"),
                     _dec(3, by="agent (delegated)", reviewed="2026-12-21 — kept"),
                     _dec(4, status="pending", by="—"))
        self.assertEqual(self.run_check(), [])

    def test_gate_decided_by_plain_agent_is_high(self):
        self.journal(_dec(1, by="agent"), _dec(2, tier="Inform", by="agent"))
        self.assertEqual(self.run_check(),
                         [("HIGH", "DEC-001: a Gate decided by the agent without delegation")])

    def test_unbolded_and_capitalised_fields_are_read(self):
        self.journal(_dec(1, by="Agent", bold=False))
        self.assertEqual([s for s, _ in self.run_check()], ["HIGH"])

    def test_missing_or_unknown_author_is_one_grouped_medium(self):
        self.journal(_dec(1, by=None), _dec(2, by="the team"), _dec(3, status="draft", by=None))
        self.assertEqual(self.run_check(), [("MEDIUM", "2 decision(s) without a readable author")])

    def test_delegated_unreviewed_counts_only_when_sprint_delivered(self):
        self.journal(_dec(1, by="agent (delegated)"))
        self.assertEqual(self.run_check(), [])                       # sprint 1 in progress
        self.write(".gse/plan.yaml", "sprint: 1\nstatus: completed\n")
        self.assertEqual(self.run_check(),
                         [("MEDIUM", "1 delegated decision(s) of a delivered sprint never reviewed")])
        self.write(".gse/plan.yaml", "sprint: 2\nstatus: active\n")
        self.status(2)
        self.assertEqual([s for s, _ in self.run_check()], ["MEDIUM"])  # earlier sprint

    def test_hyphenated_delegated_spelling_is_accepted(self):
        self.journal(_dec(1, by="agent-delegated", reviewed="2026-12-21 — reopened (DEC-002)"))
        self.assertEqual(self.run_check(), [])

    def test_pending_from_an_earlier_sprint_is_low(self):
        self.journal(_dec(1, status="pending", by="—"), _dec(2, status="pending", by="—", sprint=2))
        self.status(2)
        self.assertEqual(self.run_check(), [("LOW", "1 Gate(s) pending since an earlier sprint")])

    def test_cli_exit_code_is_2_on_a_gate_answered_by_the_agent(self):
        self.journal(_dec(1, by="agent"))
        r = subprocess.run([sys.executable, "-B", str(TOOL), "--check", "decision-authorship", "--json"],
                           capture_output=True, text=True, cwd=self.root)
        out = json.loads(r.stdout)
        self.assertEqual(out["checks"], ["decision-authorship"])
        self.assertEqual(out["phase"], "Phase 1 deterministic (checks 1-18)")
        self.assertEqual(r.returncode, 2)



class CompactInlineReqLayout(unittest.TestCase):
    """v0.93.7 rehearsal: an older compact layout puts several fields on one bullet."""

    def test_inline_fields_are_read(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "reqs.md"
            p.write_text("### REQ-003 — Filter books by month\n"
                         "- **type:** functional · **priority:** must · **changed:** sprint 2 — month picker\n"
                         "- **Since:** sprint 1\n", encoding="utf-8")
            r = project_audit._parse_reqs(p)["REQ-003"]
            self.assertEqual(r["priority"], "must")
            self.assertEqual(r["since"], 1)
            self.assertTrue(r["changed"].startswith("sprint 2"))


class StrategyProseIsNotATest(unittest.TestCase):
    """v0.93.7 rehearsal: a seeded test-strategy.md that only mentions TST ids in prose has no TST."""

    def test_prose_mention_is_not_a_tst(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "test-strategy.md"
            p.write_text("---\ngse:\n  type: test\n  status: seeded\n---\n\n## Test Strategy\n\n"
                         "> TST-001..TST-032 were defined in sprint 1.\n", encoding="utf-8")
            self.assertEqual(project_audit._parse_tsts(p), {})


class ValidatesInsideTracesBullet(unittest.TestCase):
    def test_traces_bullet_validates_list(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "test-strategy.md"
            p.write_text("### TST-032 — style checker config\n\n"
                         "- **Traces:** `validates: [REQ-005]`. **Status:** new.\n", encoding="utf-8")
            self.assertEqual(project_audit._parse_tsts(p), {"TST-032": ["REQ-005"]})

if __name__ == "__main__":
    unittest.main()
