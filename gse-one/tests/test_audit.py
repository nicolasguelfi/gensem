#!/usr/bin/env python3
"""Unit tests for gse-one/audit.py — regression guards against known false positives.

Each test corresponds to a false-positive class that was caught during real
audit sessions. The test asserts that the audit engine's patterns correctly
distinguish the positive case (real drift) from the false-positive case
(look-alike string that should NOT fire).

Run: python3 -m unittest discover tests
Or:  python3 gse_generate.py --verify   (runs verify + tests)

History:
- 2026-04-22 v0.48.9 P14 introduced CHANGELOG.md exclusion + regex prefix
  `(?:^|\\s)` + "specialized" negative lookahead. These tests guard against
  regression of those fixes.
- 2026-04-22 v0.50.0 initial test file creation.
"""

from __future__ import annotations

import re
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Make gse-one/ importable so we can import audit.py
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import audit  # noqa: E402


# ---------------------------------------------------------------------------
# Replicas of the audit_numeric() regex patterns — kept in sync with audit.py.
# If the audit patterns change, update these replicas to match.
# ---------------------------------------------------------------------------

SPECIALIZED_PATTERN = re.compile(
    r"(?:^|\s)(\d+)\s+specialized\b"
    r"(?!\s+(?:templates?|files?|Dockerfiles?|rules?|settings?|categories?))",
    re.IGNORECASE,
)

COMMANDS_PATTERN = re.compile(
    r"(?:^|\s)(\d+)\s+commands?\b(?!\s+up\s+front)",
    re.IGNORECASE,
)

PRINCIPLES_PATTERN = re.compile(
    r"(?:^|\s)(\d+)\s+principles?\b",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Test class — false positive regression guards
# ---------------------------------------------------------------------------

class TestAuditNumericPatterns(unittest.TestCase):
    """Guard against P14 regressions: the regex patterns must not match
    look-alike strings that were known false positives before v0.48.9."""

    # ----- "commands" pattern -----

    def test_commands_matches_real_claim(self):
        """Positive case: '23 commands covering the full SDLC' must match."""
        m = COMMANDS_PATTERN.search("GSE-One provides 23 commands covering the full SDLC")
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), "23")

    def test_commands_does_not_match_section_number(self):
        """Regression guard: '### 3.10 Commands by Lifecycle Phase' must NOT
        match because the digit '10' follows a period, not whitespace. Before
        P14 this was a false positive causing 'gse-one-spec.md:1226 claims
        10 commands — actual is 23' which the user could not correct (it's a
        section header, not a claim)."""
        m = COMMANDS_PATTERN.search("### 3.10 Commands by Lifecycle Phase")
        self.assertIsNone(m, "Section number 3.10 leaked as claim of 10 commands")

    def test_commands_matches_at_start_of_line(self):
        """Positive case: start-of-line prefix is accepted."""
        m = COMMANDS_PATTERN.search("23 commands are defined")
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), "23")

    def test_commands_does_not_match_partitive_up_front(self):
        """Regression guard (v0.76.0): 'the other 20 commands up front' is
        partitive (README onboarding sentence), NOT a total-count claim. Before
        the fix this leaked as 'README.md claims 20 commands — actual is 24'."""
        m = COMMANDS_PATTERN.search("you never need the other 20 commands up front")
        self.assertIsNone(m, "partitive '20 commands up front' leaked as a count claim")

    # ----- "principles" pattern -----

    def test_principles_matches_real_claim(self):
        """Positive case: '16 principles form the backbone' must match."""
        m = PRINCIPLES_PATTERN.search("The 16 principles form the methodological backbone")
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), "16")

    def test_principles_does_not_match_principle_id(self):
        """Regression guard: 'P10 principle rule 8' must NOT match because
        the digit '10' follows a letter 'P', not whitespace. Before P14 this
        was a false positive from CHANGELOG entries discussing individual
        principles by ID."""
        m = PRINCIPLES_PATTERN.search("The rule 8 of P10 principle was replaced")
        self.assertIsNone(m, "Principle ID P10 leaked as claim of 10 principles")

    # ----- "specialized" pattern -----

    def test_specialized_matches_real_claim(self):
        """Positive case: '10 specialized agents' must match."""
        m = SPECIALIZED_PATTERN.search("has 10 specialized agents in the roster")
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), "10")

    def test_specialized_matches_with_orchestrator_suffix(self):
        """Positive case: '10 specialized + orchestrator' form must match."""
        m = SPECIALIZED_PATTERN.search("has 10 specialized + orchestrator")
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), "10")

    def test_specialized_does_not_match_templates_context(self):
        """Regression guard: '4 specialized templates' must NOT match because
        it describes Dockerfile templates, not agents. Before P14 this was a
        false positive causing 'CHANGELOG.md claims 4 specialized — actual is
        10' on a line discussing Dockerfile specialization."""
        m = SPECIALIZED_PATTERN.search("replaced by 4 specialized templates")
        self.assertIsNone(m, "4 specialized templates leaked as agent count")

    def test_specialized_does_not_match_files_context(self):
        """Regression guard: negative lookahead must also filter 'specialized
        files', 'specialized Dockerfiles', etc."""
        for context in (
            "5 specialized files in the deploy module",
            "3 specialized Dockerfiles for Python/Node/static",
            "2 specialized rules for linting",
            "4 specialized categories of events",
        ):
            m = SPECIALIZED_PATTERN.search(context)
            self.assertIsNone(
                m, f"Negative lookahead leaked: {context!r}",
            )

    def test_specialized_does_not_match_digit_after_letter(self):
        """Regression guard: digit preceded by letter (like 'v10 specialized')
        should also NOT match. The `(?:^|\\s)` prefix handles this."""
        m = SPECIALIZED_PATTERN.search("v10 specialized")
        self.assertIsNone(m)


class TestDetectorFalsePositives(unittest.TestCase):
    """Regression guards for the 3 detector false positives fixed in v0.76.0
    (audit v0.74.0 remediation, LOT 7). Each runs the live detector against the
    real corpus and asserts the look-alike does NOT fire."""

    def test_orphan_check_excludes_lite_orchestrator(self):
        """gse-orchestrator-lite.md is a deliberate Codex-only condensed
        derivative (generated target), not an orphan agent."""
        findings = audit.audit_file_integrity()
        leaked = [f for f in findings
                  if "orphan agent" in f.title and "gse-orchestrator-lite" in (f.detail or "")]
        self.assertEqual(leaked, [], "gse-orchestrator-lite wrongly flagged as orphan agent")

    def test_debug_check_allows_tool_json_output(self):
        """print(json.dumps(...)) inside a CLI tool (counters.py) is the tool's
        stdout contract, not debug residue."""
        findings = audit.audit_plugin_debug()
        leaked = [f for f in findings
                  if f.severity == "warning" and "counters.py" in (f.detail or "")]
        self.assertEqual(leaked, [], "counters.py json.dumps print wrongly flagged as debug residue")


class TestAuditFileScanExclusions(unittest.TestCase):
    """Guard against P14 regression: CHANGELOG.md must be excluded from the
    numeric-claim file scan (it records historical states, not current ones)."""

    def test_changelog_excluded_from_files_to_scan(self):
        """Regression guard: audit_numeric() must not list CHANGELOG.md
        among its scanned files. Inspects the actual file_to_scan population
        logic by reading the source — if CHANGELOG is mentioned as scanned,
        the test fails."""
        # Read audit.py and verify CHANGELOG is explicitly excluded
        audit_src = (ROOT / "audit.py").read_text(encoding="utf-8")
        # Find the audit_numeric() function body
        self.assertIn(
            "CHANGELOG.md is intentionally excluded",
            audit_src,
            "audit_numeric() lost its exclusion comment for CHANGELOG.md",
        )
        # Extract the file list portion near the function start
        func_start = audit_src.index("def audit_numeric")
        func_end = audit_src.index("def ", func_start + 1)
        func_body = audit_src[func_start:func_end]
        # The canonical file list tuple must NOT contain CHANGELOG.md
        # (it's filtered out by design in v0.48.9).
        # Look for the tuple literal after `for name in (`
        import re as _re
        tuple_match = _re.search(
            r'for name in \(([^)]+)\)', func_body,
        )
        self.assertIsNotNone(
            tuple_match,
            "Could not locate the file-name tuple in audit_numeric()",
        )
        names = tuple_match.group(1)
        self.assertNotIn(
            "CHANGELOG.md", names,
            "CHANGELOG.md leaked back into the scan tuple",
        )


class TestAuditCategoriesPresent(unittest.TestCase):
    """Smoke test: audit.py declares the expected 19 deterministic categories
    (13 cohesion + 5 distribution hygiene + audit_layout). Guards against
    accidental removal."""

    def test_categories_list_is_complete(self):
        expected = {
            # Cohesion categories (A-E intersection with deterministic checks)
            "version", "file_integrity", "plugin_parity", "cross_refs",
            "numeric", "links", "git", "python", "templates", "todos",
            "test_coverage", "freshness", "agent_activation",
            # Category F — Distribution hygiene (plugin-as-product invariants)
            "plugin_language", "plugin_secrets", "plugin_personal",
            "plugin_debug", "plugin_runtime_paths",
            # Audit-directory organization hygiene (registry/backlog/archive)
            "audit_layout",
        }
        actual = set(audit.CATEGORIES)
        self.assertEqual(expected, actual)


class TestAuditCatalog(unittest.TestCase):
    """Regression guards for the audit catalog chain (.claude/audit-jobs.json
    + audit_catalog.py). Added after the v0.62 Category F incident: the 5 F-jobs
    shipped in the catalog while VALID_CATEGORIES still ended at E, so --list,
    --validate and audit.py --cluster were all broken with all tests green."""

    REPO_ROOT = ROOT.parent

    def test_shipped_catalog_loads(self):
        import audit_catalog
        jobs = audit_catalog.load_catalog(self.REPO_ROOT)
        self.assertGreaterEqual(len(jobs), 26)

    def test_every_job_within_enums(self):
        import audit_catalog
        jobs = audit_catalog.load_catalog(self.REPO_ROOT)
        for job in jobs:
            self.assertIn(job.category, audit_catalog.VALID_CATEGORIES, job.id)
            self.assertIn(job.type, audit_catalog.VALID_TYPES, job.id)
            self.assertIn(job.refinement, audit_catalog.VALID_REFINEMENTS, job.id)

    def test_catalog_cli_validate_exits_zero(self):
        import subprocess
        proc = subprocess.run(
            [sys.executable, str(ROOT / "audit_catalog.py"), "--validate"],
            capture_output=True, text=True,
        )
        self.assertEqual(
            proc.returncode, 0,
            f"--validate failed:\n{proc.stdout}\n{proc.stderr}",
        )


class TestCheckpointCoherence(unittest.TestCase):
    """The checkpoint round-trip property (template fields referenced by both
    pause.md writer and resume.md reader) is enforced by audit_templates()
    per CLAUDE.md Meta-3 (prose/template coherence lives in the audit engine,
    not in per-property unittest files). This test runs that engine check on
    the live corpus so a schema drift fails the suite at commit time."""

    def test_live_corpus_round_trip_clean(self):
        findings = audit.audit_templates()
        drift = [
            f for f in findings
            if "checkpoint schema coherence" in f.title
        ]
        self.assertEqual(
            [], [f.detail for f in drift],
            "checkpoint.yaml / pause.md / resume.md / status.yaml drifted",
        )


class TestBacklogRegistry(unittest.TestCase):
    """Durable backlog split (backlog.json) — id stability, promote dedup,
    and the audit_layout hygiene category."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self._saved = (audit.AUDIT_DIR, audit.REGISTRY_PATH,
                       audit.ARCHIVE_DIR, audit.BACKLOG_PATH)
        audit.AUDIT_DIR = base
        audit.REGISTRY_PATH = base / "audit.json"
        audit.ARCHIVE_DIR = base / "archive"
        audit.BACKLOG_PATH = base / "backlog.json"

    def tearDown(self):
        (audit.AUDIT_DIR, audit.REGISTRY_PATH,
         audit.ARCHIVE_DIR, audit.BACKLOG_PATH) = self._saved
        self.tmp.cleanup()

    def _seed_registry(self):
        reg = {
            "schema_version": audit.REGISTRY_SCHEMA_VERSION,
            "meta": {"audit_run_at": "2026-07-10T00:00:00Z", "version": "test"},
            "summary": {}, "clusters": [], "findings": [],
            "recommendations": [
                {"id": "REC-aaaaaaaa", "job": "j1", "category": "E",
                 "title": "Improve X calibration", "detail": "do X",
                 "impact": "low", "direction": "none", "status": "proposed"},
                {"id": "REC-bbbbbbbb", "job": "j2", "category": "E",
                 "title": "Rejected idea", "detail": "no",
                 "impact": "low", "direction": "none", "status": "rejected"},
            ],
            "detector_issues": [],
        }
        audit._save_registry(reg)

    def test_bkl_id_stable_and_normalized(self):
        self.assertEqual(audit.bkl_id("Improve X calibration"),
                         audit.bkl_id("improve   x CALIBRATION"))

    def test_promote_dedups_and_skips_rejected(self):
        self._seed_registry()
        self.assertEqual(audit.cmd_backlog_promote(), 0)
        bl = audit._load_backlog()
        self.assertEqual(len(bl["items"]), 1)
        self.assertEqual(bl["items"][0]["status"], "backlog")
        self.assertEqual(bl["items"][0]["origin"]["rec_id"], "REC-aaaaaaaa")
        # second promotion: no duplicate
        self.assertEqual(audit.cmd_backlog_promote(), 0)
        self.assertEqual(len(audit._load_backlog()["items"]), 1)
        # registry rec linked
        reg = audit._load_registry()
        self.assertEqual(reg["recommendations"][0]["backlog_id"],
                         audit.bkl_id("Improve X calibration"))

    def test_layout_flags_relocated_registry_and_stays_clean(self):
        audit.AUDIT_DIR.mkdir(exist_ok=True)
        (audit.AUDIT_DIR / "audit.json").write_text("{}")
        (audit.AUDIT_DIR / "backlog.json").write_text("{}")
        audit.ARCHIVE_DIR.mkdir()
        (audit.ARCHIVE_DIR / "audit-20260101000000-v0.1.0.json").write_text("{}")
        clean = audit.audit_layout()
        self.assertEqual([f.severity for f in clean], ["info"])
        stray = audit.AUDIT_DIR / "260613-2055"
        stray.mkdir()
        (stray / "audit.json").write_text("{}")
        sevs = {f.title: f.severity for f in audit.audit_layout()}
        self.assertIn("warning",
                      [s for t, s in sevs.items() if "260613-2055" in t])


class TestAgentActivation(unittest.TestCase):
    """agent_activation category (issue #18): Activated by lines <-> command
    call sites, both directions, plus the orchestrator review agent count.
    Runs against a temp src/ fixture."""

    ORCH_REVIEW = "| `review` | Multi-perspective code review ({n} agents) | x |\n"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.src = Path(self.tmp.name)
        (self.src / "agents").mkdir()
        (self.src / "activities").mkdir()
        self._agent("architect", "`/gse:design`, `/gse:review`")
        self._agent("code-reviewer", "`/gse:review`")
        # Excluded agents must never be checked.
        self._agent("coach", "the orchestrator")
        self._write("agents/gse-orchestrator.md", self.ORCH_REVIEW.format(n=2))
        self._write("activities/design.md",
                    "Invoke the `architect` sub-agent "
                    "(`$(cat ~/.gse-one)/agents/architect.md` — adopt this role).\n")
        self._write("activities/review.md",
                    "#### 2a — Code Quality (code-reviewer agent)\n"
                    "#### 2d — Design Coherence (architect agent)\n")
        self._write("activities/plan.md",
                    "Spawn nothing here; the architecture and architectural choices "
                    "are discussed, see `src/agents/architect.md` Output Format.\n")

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, rel, text):
        (self.src / rel).write_text(text, encoding="utf-8")

    def _agent(self, name, activated):
        self._write(f"agents/{name}.md",
                    f"---\nname: {name}\n---\n**Role:** x\n**Activated by:** {activated}\n")

    def _bad(self):
        return [f for f in audit.audit_agent_activation(self.src) if f.severity != "info"]

    def test_positive_fixture_is_clean(self):
        findings = audit.audit_agent_activation(self.src)
        self.assertEqual([f.severity for f in findings], ["info"], [f.title for f in findings])

    def test_missing_forward_call_is_error(self):
        self._write("activities/design.md", "No reviewer here.\n")
        bad = self._bad()
        self.assertEqual([f.severity for f in bad], ["error"])
        self.assertIn("/gse:design", bad[0].title)

    def test_missing_reverse_listing_is_warning(self):
        self._write("activities/tests.md", "Spawn the `code-reviewer` sub-agent on the diff.\n")
        bad = self._bad()
        self.assertEqual([f.severity for f in bad], ["warning"])
        self.assertIn("/gse:tests calls code-reviewer", bad[0].title)

    def test_substring_is_not_a_call(self):
        # plan.md (setUp) mentions "architecture", "architectural", "Spawn" and
        # src/agents/architect.md on one line: none of it is a call.
        self.assertEqual(audit._agent_call_lines(
            (self.src / "activities/plan.md").read_text(), "architect"), [])
        self.assertEqual(audit._agent_call_lines(
            "zero devil-advocate escalation", "devil-advocate"), [])
        self.assertEqual(self._bad(), [])

    def test_review_count_mismatch_is_error(self):
        self._write("agents/gse-orchestrator.md", self.ORCH_REVIEW.format(n=7))
        bad = self._bad()
        self.assertEqual([f.severity for f in bad], ["error"])
        self.assertIn("announces 7 review agents, review.md calls 2", bad[0].title)

    def test_live_corpus_has_no_error(self):
        errors = [f for f in audit.audit_agent_activation() if f.severity == "error"]
        self.assertEqual([], [f.title for f in errors])


class TestFreshness(unittest.TestCase):
    """freshness category: both marker forms count, each file is read once,
    and the generated copies under gse-one/plugin/ are skipped (tools/ kept).
    Runs against a temp repository tree. The dates are computed, so this file
    carries no literal marker — the live audit scans it too."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._saved = audit.REPO_ROOT
        audit.REPO_ROOT = Path(self.tmp.name).resolve()
        today = datetime.now(timezone.utc).date()
        self.recent = (today - timedelta(days=10)).isoformat()
        self.old = (today - timedelta(days=400)).isoformat()

    def tearDown(self):
        audit.REPO_ROOT = self._saved
        self.tmp.cleanup()

    def _write(self, rel, text):
        path = audit.REPO_ROOT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    @staticmethod
    def _marker(date, colon):
        return "Last verified" + (":" if colon else "") + " " + date

    def test_both_forms_counted_and_each_file_read_once(self):
        self._write("README.md", "pinned (" + self._marker(self.recent, False).lower() + ").\n")
        self._write("gse-one/src/references/a.md", "> " + self._marker(self.recent, True) + "\n")
        findings = audit.audit_freshness()
        self.assertEqual([(f.category, f.severity) for f in findings], [("freshness", "info")])
        self.assertEqual(findings[0].title, "2 'last verified' marker(s), all recent (< 180 days)")

    def test_generated_copies_skipped_but_tools_kept(self):
        self._write("gse-one/src/references/a.md", "> " + self._marker(self.old, True) + "\n")
        self._write("gse-one/plugin/references/a.md", "> " + self._marker(self.old, True) + "\n")
        self._write("gse-one/plugin/skills/x/SKILL.md", self._marker(self.old, False) + "\n")
        self._write("gse-one/plugin/tools/t.py", "# " + self._marker(self.old, True) + "\n")
        findings = audit.audit_freshness()
        self.assertEqual([f.severity for f in findings], ["warning"])
        self.assertEqual(findings[0].title, "2 'last verified' marker(s) older than 180 days")
        detail = findings[0].detail
        self.assertIn(str(Path("gse-one/src/references/a.md")), detail)
        self.assertIn(str(Path("gse-one/plugin/tools/t.py")), detail)
        self.assertNotIn(str(Path("plugin/references")), detail)
        self.assertNotIn(str(Path("plugin/skills")), detail)

    def test_other_wordings_are_not_markers(self):
        self._write("a.md", "> In-house estimates, last reviewed " + self.old + "\n"
                            "re-verified " + self.old + "\n")
        findings = audit.audit_freshness()
        self.assertEqual([f.title for f in findings], ["no 'last verified' markers found"])


if __name__ == "__main__":
    unittest.main()
