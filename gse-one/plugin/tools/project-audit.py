#!/usr/bin/env python3
# @gse-tool project-audit 0.4.0
"""
GSE-One Project Methodology Audit — Deterministic audit of project state.

Usage (via registry):
    python3 "$(cat ~/.gse-one)/tools/project-audit.py"              # Human-readable output
    python3 "$(cat ~/.gse-one)/tools/project-audit.py" --json       # JSON output (consumed by /gse:audit)
    python3 "$(cat ~/.gse-one)/tools/project-audit.py" --severity-filter HIGH
    python3 "$(cat ~/.gse-one)/tools/project-audit.py" --check traceability --json   # one check only
    python3 "$(cat ~/.gse-one)/tools/project-audit.py" --help

Detects methodology drift via deterministic checks. Outputs findings as
AUD-NNN entries. Runs the full set of 18 checks (checks 1-18), or only the
checks named with --check (repeatable or comma-separated; see CHECKS).
Semantic layer (project-reviewer agent) ships in Phase 2.

See design §3.4 Dashboard parser format contracts and §5.19 — /gse:audit
for the authoritative formats and activity workflow.

Exit codes (severity-graded):
    0 = no findings
    1 = findings at LOW or MEDIUM severity only
    2 = at least one HIGH finding
    3 = at least one CRITICAL finding
"""

import argparse
import importlib.util
import json
import re
import sys
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

AUDIT_ENGINE_VERSION = "0.4.0"


def find_project_root():
    """Find the project root by looking for .gse/ directory (same pattern as dashboard.py)."""
    current = Path.cwd()
    if current.name == ".gse":
        return current.parent
    if (current / ".gse").is_dir():
        return current
    for parent in current.parents:
        if (parent / ".gse").is_dir():
            return parent
    return current


ROOT = find_project_root()
GSE_DIR = ROOT / ".gse"
DOCS_DIR = ROOT / "docs"


# ---------------------------------------------------------------------------
# Finding data structure
# ---------------------------------------------------------------------------

@dataclass
class Finding:
    """A single audit finding. AUD-NNN ID allocated at emission time (J.2.a.4.B)."""
    id: str
    severity: str  # CRITICAL | HIGH | MEDIUM | LOW
    category: str
    title: str
    detail: str
    evidence: str
    recommendation: str
    auto_fixable: bool = False
    fix_command: Optional[str] = None


# ---------------------------------------------------------------------------
# YAML parser — minimal, 2-level nesting. Mirrors dashboard.py's parse_yaml_simple
# (J.2.a.1.B: recopied rather than imported, for decoupling per CLAUDE.md tool convention).
# ---------------------------------------------------------------------------

def parse_yaml_simple(filepath):
    """Parse a YAML file with up to 2 levels of nesting. Returns flat dict with dotted keys."""
    if not filepath.exists():
        return {}
    try:
        content = filepath.read_text(encoding="utf-8")
        if content.startswith("---"):
            parts = content.split("---", 2)
            if len(parts) >= 3:
                content = parts[1]
            elif len(parts) == 2:
                content = parts[1]
        result = {}
        parent_key = None
        parent_indent = -1
        for line in content.split("\n"):
            if not line.strip() or line.strip().startswith("#"):
                continue
            indent = len(line) - len(line.lstrip())
            stripped = line.strip()
            if indent == 0:
                parent_key = None
                parent_indent = -1
            match_parent = re.match(r'^(\w[\w.-]*)\s*:\s*$', stripped)
            if match_parent:
                key = match_parent.group(1)
                if indent == 0:
                    parent_key = key
                    parent_indent = indent
                elif parent_key and indent > parent_indent:
                    parent_key = f"{parent_key}.{key}"
                continue
            match_kv = re.match(r'^(\w[\w.-]*)\s*:\s*(.+)$', stripped)
            if match_kv:
                key = match_kv.group(1)
                raw = match_kv.group(2).strip()
                if raw[:1] not in ('"', "'"):
                    raw = re.sub(r"\s+#.*$", "", raw).strip()  # inline comment (the templates use them)
                val = raw.strip('"').strip("'")
                if val.lower() == "true":
                    val = True
                elif val.lower() == "false":
                    val = False
                elif val.lower() == "null" or val == "~":
                    val = None
                else:
                    try:
                        val = int(val)
                    except ValueError:
                        try:
                            val = float(val)
                        except ValueError:
                            pass
                if parent_key and indent > parent_indent:
                    result[f"{parent_key}.{key}"] = val
                else:
                    result[key] = val
                    parent_key = None
                    parent_indent = -1
        return result
    except Exception:
        return {}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def get_current_sprint_dir():
    """Return the current sprint directory, or None if no sprint is active."""
    status = parse_yaml_simple(GSE_DIR / "status.yaml")
    current_sprint = status.get("current_sprint", 0)
    if not current_sprint or current_sprint == 0:
        return None
    for pattern in (f"sprint-{int(current_sprint):02d}", f"sprint-{int(current_sprint)}"):
        sprint_dir = DOCS_DIR / "sprints" / pattern
        if sprint_dir.exists():
            return sprint_dir
    return None


def get_lifecycle_mode():
    """Return the project's lifecycle mode (full | lightweight | micro) or None."""
    config = parse_yaml_simple(GSE_DIR / "config.yaml")
    return config.get("lifecycle.mode") or config.get("mode")


def next_id(counter):
    """Allocate the next AUD-NNN ID."""
    counter[0] += 1
    return f"AUD-{counter[0]:03d}"


# ---------------------------------------------------------------------------
# Sprint-file helpers (seeded files, REQ / TST parsing) — used by Checks 1-3, 7, 9, 16
# ---------------------------------------------------------------------------

def _frontmatter(text):
    """Return the YAML frontmatter text (between the first two `---` lines), or ''."""
    if not text.startswith("---"):
        return ""
    end = text.find("\n---", 3)
    return text[3:end] if end != -1 else ""


def _is_seeded(path):
    """True if `path` is a file whose frontmatter status is `seeded`.

    Seeded files are written by /gse:compound Step 4.5 — Sprint Consolidation for the
    NEXT sprint; nobody has worked on them yet, so existence checks treat them as absent.
    """
    try:
        with open(path, encoding="utf-8") as fh:
            head = fh.read(4096)
    except OSError:
        return False
    m = re.search(r'(?m)^ {0,2}status:\s*([\w-]+)', _frontmatter(head))
    return bool(m and m.group(1) == "seeded")


def _real_file(path):
    """An artefact counts as produced only if it exists and is not a seeded file."""
    return path.is_file() and not _is_seeded(path)


def _sprint_number(sprint_dir):
    m = re.match(r'^sprint-(\d+)$', sprint_dir.name)
    return int(m.group(1)) if m else None


def _all_sprint_dirs():
    """docs/sprints/sprint-* and docs/archive/sprint-*, merged and sorted by sprint number.

    If both trees hold the same number, the docs/sprints/ copy sorts last (it is the live one).
    """
    found = []
    for rank, base in ((0, DOCS_DIR / "archive"), (1, DOCS_DIR / "sprints")):
        if not base.is_dir():
            continue
        for d in base.iterdir():
            num = _sprint_number(d)
            if d.is_dir() and num is not None:
                found.append((num, rank, d))
    return [d for _, _, d in sorted(found)]


_REQ_ID = re.compile(r'REQ-\d+')
_DEC_ID = re.compile(r'DEC-\d+')
_BULLET = re.compile(r'^\s*[-*]\s+\*\*([A-Za-z_ ]+):\*\*\s*(.*)$')


_INLINE_FIELD = re.compile(r'\*\*([A-Za-z_ ]+):\*\*\s*([^·]*)')


def _bullet_fields(line):
    """(key, value) pairs of a REQ bullet line. Canonical form: one `- **Key:** value` per
    line; also tolerated: several `**key:** value` fields on one bullet separated by ` · `
    (an older compact layout seen in real projects). Keys are lower-cased."""
    if not re.match(r'^\s*[-*]\s+\*\*', line):
        return []
    return [(k.strip().lower(), v.strip()) for k, v in _INLINE_FIELD.findall(line)]


def _sprint_of(value):
    """`sprint 3 — month picker` → 3; anything else → None."""
    m = re.search(r'(?i)\bsprint\s+(\d+)', value or "")
    return int(m.group(1)) if m else None


def _parse_reqs(path):
    """Parse a reqs.md into {REQ-id: {status, priority, feature, since, changed, supersedes, superseded_by,
    tests_waived, waiver_dec}}.

    Reads the per-REQ bullets of the template (src/templates/sprint/reqs.md). `status` is the
    first word of the `**Status:**` bullet, lower-cased; a REQ under `## Retired Requirements`
    without a Status bullet is `retired`. `since` is an int (or None); `changed` is the raw
    bullet text (or None); `supersedes` / `superseded_by` are lists of REQ ids from the Traces bullet.
    `tests_waived` is True when a `**Tests:** waived — DEC-NNN (reason)` bullet is present;
    `waiver_dec` is the first DEC- id it cites (or None).
    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    reqs = {}
    cur = None
    in_retired = False
    for line in text.splitlines():
        h = re.match(r'^(#{1,3})\s+(.*)$', line)
        if h:
            cur = None
            if len(h.group(1)) <= 2:
                if len(h.group(1)) == 2:
                    in_retired = bool(re.match(r'(?i)retired\b', h.group(2).strip()))
                continue
            rm = re.match(r'(REQ-\d+)\b', h.group(2).strip())
            if rm:
                cur = {"status": None, "priority": None, "feature": None, "since": None,
                       "changed": None, "supersedes": [], "superseded_by": [],
                       "tests_waived": False, "waiver_dec": None,
                       "_in_retired": in_retired}
                reqs[rm.group(1)] = cur
            continue
        if cur is None:
            continue
        for key, val in _bullet_fields(line):
            word = re.match(r'[\w-]+', val)
            if key == "status" and word:
                cur["status"] = word.group(0).lower()
            elif key == "priority" and word:
                cur["priority"] = word.group(0).lower()
            elif key == "feature":
                cur["feature"] = val or None
            elif key == "since":
                cur["since"] = _sprint_of(val) if _sprint_of(val) is not None else (
                    int(val) if val.isdigit() else None)
            elif key == "changed":
                cur["changed"] = val or None
            elif key == "tests" and word and word.group(0).lower() == "waived":
                cur["tests_waived"] = True
                dec = _DEC_ID.search(val)
                cur["waiver_dec"] = dec.group(0) if dec else None
            elif key == "traces":
                sup = re.search(r'\bsupersedes\s*\(([^)]*)\)', val)
                sby = re.search(r'\bsuperseded_by\s*\(([^)]*)\)', val)
                cur["supersedes"] = _REQ_ID.findall(sup.group(1)) if sup else []
                cur["superseded_by"] = _REQ_ID.findall(sby.group(1)) if sby else []
    for r in reqs.values():
        if r["status"] is None and r.pop("_in_retired"):
            r["status"] = "retired"
        r.pop("_in_retired", None)
    return reqs


def _parse_fm_list(fm, key):
    """REQ ids listed under a frontmatter key, inline (`key: [a, b]`) or block (`key:\\n  - a`)."""
    ids = []
    for m in re.finditer(rf'(?m)^(\s*){key}:\s*(.*)$', fm):
        rest = m.group(2)
        if rest.strip():
            ids.extend(_REQ_ID.findall(rest.split("#", 1)[0]))
            continue
        indent = len(m.group(1))
        for ln in fm[m.end():].splitlines()[1:]:
            if not ln.strip():
                continue
            if len(ln) - len(ln.lstrip()) <= indent and not ln.lstrip().startswith("-"):
                break
            if not ln.lstrip().startswith("-"):
                break
            ids.extend(_REQ_ID.findall(ln.split("#", 1)[0]))
    return ids


def _parse_tsts(path):
    """Parse a test file into {TST-id: [REQ ids it validates]}.

    Reads the 3 link forms: per-TST bullets `**Validates:**` and `**Implements:**`
    (H3 `### TST-NNN` sections of test-strategy.md), and the frontmatter `validates:` /
    `implements:` lists of a standalone TST file (docs/sprints/sprint-NN/tests/*.md).
    Only REQ- ids are kept (implements may also list DES- ids).
    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    tsts = {}
    cur = None
    for line in text.splitlines():
        h = re.match(r'^(#{1,3})\s+(.*)$', line)
        if h:
            tm = re.match(r'(TST-\d+)\b', h.group(2).strip()) if len(h.group(1)) == 3 else None
            cur = tm.group(1) if tm else None
            if cur:
                tsts.setdefault(cur, [])
            continue
        if cur is None:
            continue
        rids = []
        b = _BULLET.match(line)
        if b and b.group(1).strip().lower() in ("validates", "implements"):
            rids = _REQ_ID.findall(b.group(2))
        else:
            # Also tolerated: a link written inside another bullet, e.g.
            # `- **Traces:** `validates: [REQ-005]`` (seen in real projects).
            m = re.search(r'(?i)\bvalidates:?\s*[\[(]([^\])]*)', line) if re.match(r'^\s*[-*]\s', line) else None
            rids = _REQ_ID.findall(m.group(1)) if m else []
        for rid in rids:
            if rid not in tsts[cur]:
                tsts[cur].append(rid)
    if tsts or path.parent.name != "tests":
        return tsts
    # Standalone TST file (docs/sprints/sprint-NN/tests/*.md): the links live in the
    # frontmatter. Only files in a tests/ folder qualify — a test-strategy.md without
    # `### TST-` sections (e.g. a seeded one) merely mentions TST ids in its prose.
    fm = _frontmatter(text)
    if not fm:
        return {}
    idm = (re.search(r'(?m)^\s*id:\s*(TST-\d+)', fm) or re.search(r'(TST-\d+)', path.name)
           or re.search(r'(TST-\d+)', text[len(fm):]))
    if not idm:
        return {}
    ids = []
    for rid in _parse_fm_list(fm, "validates") + _parse_fm_list(fm, "implements"):
        if rid not in ids:
            ids.append(rid)
    return {idm.group(1): ids}


def _sprint_test_files(sprint_dir):
    files = [sprint_dir / "test-strategy.md"]
    tests_dir = sprint_dir / "tests"
    if tests_dir.is_dir():
        files.extend(sorted(tests_dir.glob("*.md")))
    return [f for f in files if f.is_file()]


# ---------------------------------------------------------------------------
# Check 1 — Dashboard freshness
# ---------------------------------------------------------------------------

def check_dashboard_freshness(id_counter):
    """docs/dashboard.html must be regenerated at each activity transition
    (/gse:go Step 2.6 Dashboard Refresh). If state files are newer, it is stale.
    """
    findings = []
    dashboard = DOCS_DIR / "dashboard.html"
    if not dashboard.exists():
        findings.append(Finding(
            id=next_id(id_counter),
            severity="HIGH",
            category="dashboard-freshness",
            title="Dashboard file does not exist",
            detail="docs/dashboard.html is missing. It should be generated at every /gse:go invocation (Step 2.6 Dashboard Refresh).",
            evidence=f"{dashboard} not found",
            recommendation="Run the dashboard generator now.",
            auto_fixable=True,
            fix_command='python3 "$(cat ~/.gse-one)/tools/dashboard.py"',
        ))
        return findings

    dash_mtime = dashboard.stat().st_mtime
    state_max = 0.0
    if GSE_DIR.exists():
        for f in GSE_DIR.rglob("*.yaml"):
            if f.is_file():
                state_max = max(state_max, f.stat().st_mtime)
    sprints = DOCS_DIR / "sprints"
    if sprints.exists():
        for f in sprints.rglob("*.md"):
            if f.is_file() and not _is_seeded(f):
                state_max = max(state_max, f.stat().st_mtime)

    lag_seconds = state_max - dash_mtime
    if lag_seconds > 30:
        dash_iso = datetime.fromtimestamp(dash_mtime, tz=timezone.utc).isoformat()
        state_iso = datetime.fromtimestamp(state_max, tz=timezone.utc).isoformat()
        findings.append(Finding(
            id=next_id(id_counter),
            severity="MEDIUM",
            category="dashboard-freshness",
            title="Dashboard is stale",
            detail=f"docs/dashboard.html is {int(lag_seconds)}s older than the latest state file change. Per /gse:go Step 2.6 Dashboard Refresh, it should be regenerated at each activity transition.",
            evidence=f"dashboard mtime={dash_iso}, latest state mtime={state_iso}",
            recommendation="Regenerate the dashboard.",
            auto_fixable=True,
            fix_command='python3 "$(cat ~/.gse-one)/tools/dashboard.py"',
        ))
    return findings


# ---------------------------------------------------------------------------
# Check 2 — Test evidence on must-priority REQs
# ---------------------------------------------------------------------------

def check_test_evidence(id_counter):
    """Per spec §6.3 Test Execution and Evidence: every TASK implementing a
    must-priority REQ must carry test_evidence.status = 'pass'.
    """
    findings = []
    sprint_dir = get_current_sprint_dir()
    if not sprint_dir:
        return findings

    reqs_file = sprint_dir / "reqs.md"
    if not reqs_file.exists():
        return findings

    # Must-priority REQs; retired REQs are skipped (they no longer need evidence).
    must_reqs = [rid for rid, r in _parse_reqs(reqs_file).items()
                 if r["priority"] == "must" and r["status"] != "retired"]

    if not must_reqs:
        return findings

    backlog_file = GSE_DIR / "backlog.yaml"
    if not backlog_file.exists():
        return findings
    backlog_content = backlog_file.read_text(encoding="utf-8")

    # Parse each TASK block (rough regex split by TASK-NNN id lines)
    task_blocks = re.split(r'(?m)^\s*-\s+id:\s*(TASK-\d+)', backlog_content)
    for i in range(1, len(task_blocks), 2):
        task_id = task_blocks[i]
        task_body = task_blocks[i + 1] if i + 1 < len(task_blocks) else ""
        implemented_must = [r for r in must_reqs if r in task_body]
        if not implemented_must:
            continue
        ev_match = re.search(r'test_evidence:\s*\n(?:\s+.*\n)*?\s+status:\s*(\w+)', task_body)
        status = ev_match.group(1).strip() if ev_match else None
        if status != "pass":
            findings.append(Finding(
                id=next_id(id_counter),
                severity="HIGH",
                category="test-evidence",
                title=f"{task_id} implementing must-priority REQs has no passing test evidence",
                detail=f"{task_id} implements {', '.join(implemented_must)} (priority: must) but test_evidence.status is {status or 'absent'}. Per spec §6.3 Test Execution and Evidence, every covered TASK must carry evidence after the canonical test run. /gse:deliver Step 1.5 will block delivery.",
                evidence=f"backlog.yaml {task_id} test_evidence.status={status or 'absent'}",
                recommendation=f"Run /gse:tests --run on {task_id} to populate the evidence.",
                auto_fixable=False,
                fix_command=None,
            ))
    return findings


# ---------------------------------------------------------------------------
# Check 3 — Required files per phase
# ---------------------------------------------------------------------------

def check_required_files(id_counter):
    """Each lifecycle phase requires specific artefacts (Full mode LC02+: reqs, design, test-strategy)."""
    findings = []
    mode = get_lifecycle_mode()
    if not mode:
        return findings
    sprint_dir = get_current_sprint_dir()
    if not sprint_dir:
        return findings
    status = parse_yaml_simple(GSE_DIR / "status.yaml")
    phase = status.get("current_phase", "LC00")

    if mode == "full" and phase in ("LC02", "LC03"):
        expected = {
            "reqs.md": "Requirements",
            "test-strategy.md": "Test strategy",
            "design.md": "Design (may be in workflow.skipped — not enforced here in Phase 1)",
        }
        for filename, description in expected.items():
            if not _real_file(sprint_dir / filename):  # a seeded file is not produced yet
                findings.append(Finding(
                    id=next_id(id_counter),
                    severity="MEDIUM",
                    category="file-structure",
                    title=f"Sprint artefact missing: {filename}",
                    detail=f"In Full mode phase {phase}, sprint directory should contain {filename} ({description}). File is missing.",
                    evidence=f"{sprint_dir / filename} not found",
                    recommendation=f"Run the matching activity to create it, or add to plan.yaml workflow.skipped if intentional.",
                    auto_fixable=False,
                    fix_command=None,
                ))
    return findings


# ---------------------------------------------------------------------------
# Check 4 — REQ format canonical (H3 heading)
# ---------------------------------------------------------------------------

def check_req_format(id_counter):
    """Per template src/templates/sprint/reqs.md and design §3.4, REQ entries
    must use `### REQ-NNN — {title}` (H3 heading).
    """
    findings = []
    sprint_dir = get_current_sprint_dir()
    if not sprint_dir:
        return findings
    reqs_file = sprint_dir / "reqs.md"
    if not reqs_file.exists():
        return findings
    content = reqs_file.read_text(encoding="utf-8")

    canonical = len(re.findall(r'(?im)^\s*###\s+REQ-\d+\b', content))
    legacy_id = len(re.findall(r'(?im)^\s*id:\s*REQ-\d+\b', content))

    if legacy_id > 0 and canonical == 0:
        findings.append(Finding(
            id=next_id(id_counter),
            severity="LOW",
            category="format",
            title="reqs.md uses legacy `id: REQ-NNN` format instead of canonical H3 heading",
            detail="Per template src/templates/sprint/reqs.md and design §3.4 Dashboard parser format contracts, REQ entries should use `### REQ-NNN — {title}` (H3 heading). The dashboard does not count the legacy format.",
            evidence=f"{legacy_id} `id: REQ-NNN` mentions found, {canonical} H3 heading mentions",
            recommendation="Reformat REQ entries to use `### REQ-NNN — {title}` H3 headings.",
            auto_fixable=False,
            fix_command=None,
        ))
    return findings


# ---------------------------------------------------------------------------
# Check 5 — Review severity format canonical (square brackets)
# ---------------------------------------------------------------------------

def check_review_severity_format(id_counter):
    """Per agent src/agents/code-reviewer.md Output Format and design §3.4,
    findings use `RVW-NNN [SEVERITY] — {title}` (square brackets).
    """
    findings = []
    sprint_dir = get_current_sprint_dir()
    if not sprint_dir:
        return findings
    review_file = sprint_dir / "review.md"
    if not review_file.exists():
        return findings
    content = review_file.read_text(encoding="utf-8")

    canonical = len(re.findall(r'RVW-\d+\s*\[(?:HIGH|MEDIUM|LOW|CRITICAL)\]', content))
    parens = len(re.findall(r'RVW-\d+\s*\((?:HIGH|MEDIUM|LOW|CRITICAL)\)', content))

    if parens > 0 and canonical == 0:
        findings.append(Finding(
            id=next_id(id_counter),
            severity="LOW",
            category="format",
            title="review.md uses parentheses instead of canonical square brackets",
            detail="Per agent src/agents/code-reviewer.md Output Format and design §3.4, findings should use `RVW-NNN [SEVERITY] — {title}` with square brackets. Parentheses is a common LLM drift; the dashboard tolerates it but the canonical form is brackets.",
            evidence=f"{parens} findings in parentheses form, {canonical} in canonical brackets form",
            recommendation="Reformat all findings to use `[HIGH]`, `[MEDIUM]`, `[LOW]` (square brackets).",
            auto_fixable=True,
            fix_command="# Sed-like replacement: s/RVW-([0-9]+)\\s*\\(([A-Z]+)\\)/RVW-\\1 [\\2]/g on review.md",
        ))
    return findings


# ---------------------------------------------------------------------------
# Check 6 — Health dimensions nested path
# ---------------------------------------------------------------------------

def check_health_dimensions_nested(id_counter):
    """Per template src/templates/status.yaml, health scores live at
    health.dimensions.<dim>. Flat health.<dim> is legacy (design §3.4)."""
    findings = []
    status_file = GSE_DIR / "status.yaml"
    if not status_file.exists():
        return findings
    content = status_file.read_text(encoding="utf-8")
    has_nested = bool(re.search(r'(?m)^health:\s*\n\s+dimensions:', content))
    has_flat_dim = bool(re.search(
        r'(?m)^health:\s*\n(?!\s+dimensions:)\s+(test_pass_rate|review_findings|git_hygiene|design_debt|requirements_coverage|ai_integrity|complexity_budget|traceability)\s*:',
        content))
    if has_flat_dim and not has_nested:
        findings.append(Finding(
            id=next_id(id_counter), severity="LOW", category="format",
            title="status.yaml uses flat `health.<dim>` instead of canonical nested `health.dimensions.<dim>`",
            detail="Per template src/templates/status.yaml and design §3.4 Dashboard parser format contracts, health scores must be nested under health.dimensions. Dashboard primary lookup uses the nested path.",
            evidence="status.yaml has flat health dimension entries without health.dimensions.* nesting",
            recommendation="Restructure status.yaml to nest health scores under health.dimensions.",
            auto_fixable=False, fix_command=None,
        ))
    return findings


# ---------------------------------------------------------------------------
# Check 7 — Test reports directory non-empty (if strategy exists)
# ---------------------------------------------------------------------------

def check_test_reports_non_empty(id_counter):
    """If test-strategy.md exists, docs/sprints/NN/test-reports/ should have files."""
    findings = []
    sprint_dir = get_current_sprint_dir()
    if not sprint_dir:
        return findings
    strategy = sprint_dir / "test-strategy.md"
    if not _real_file(strategy):  # a seeded strategy has not been worked on yet
        return findings
    reports_dir = sprint_dir / "test-reports"
    if not reports_dir.exists() or not any(reports_dir.iterdir()):
        findings.append(Finding(
            id=next_id(id_counter), severity="MEDIUM", category="test-evidence",
            title="Test strategy defined but no test reports emitted",
            detail=f"test-strategy.md exists but {reports_dir} is empty or missing. Per spec §6.3 Step 4, every canonical test run writes a TCP- campaign report to this directory.",
            evidence="test-strategy.md present, test-reports directory empty or missing",
            recommendation="Run /gse:tests --run to execute the test suite and emit a campaign report.",
            auto_fixable=False, fix_command=None,
        ))
    return findings


# ---------------------------------------------------------------------------
# Check 8 — Activity history coherence (status ↔ plan)
# ---------------------------------------------------------------------------

def _workflow_completed_activities(plan_content):
    """Activities listed under plan.yaml workflow.completed, in order (line-based scan).

    Replaces a nested-quantifier regex that backtracked for minutes on real plan.yaml
    files (2026-12-03). Accepts block (`- activity: x`) and flow (`- { activity: x, ... }`) items.
    """
    in_workflow, block, comp_indent = False, None, None
    for ln in plan_content.splitlines():
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        ind = len(ln) - len(ln.lstrip())
        if re.match(r"^workflow:\s*(#.*)?$", ln):
            in_workflow = True
            continue
        if in_workflow and ind == 0:
            in_workflow = False
        if block is None:
            if in_workflow and re.match(r"^\s+completed:\s*(#.*)?$", ln):
                block, comp_indent = [], ind
            continue
        if ind < comp_indent or (ind == comp_indent and not ln.lstrip().startswith("-")):
            break
        block.append(ln)
    return re.findall(r"(?m)^\s*-\s*(?:\{\s*)?activity:\s*([\w-]+)", "\n".join(block or []))


def check_activity_history_coherence(id_counter):
    """status.yaml.activity_history and plan.yaml.workflow.completed should agree."""
    findings = []
    status_file = GSE_DIR / "status.yaml"
    plan_file = GSE_DIR / "plan.yaml"
    if not status_file.exists() or not plan_file.exists():
        return findings
    status_content = status_file.read_text(encoding="utf-8")
    plan_content = plan_file.read_text(encoding="utf-8")
    activities_in_history = set(re.findall(r'(?m)^\s+-\s+activity:\s*(\S+)', status_content))
    activities_in_plan = set(_workflow_completed_activities(plan_content))
    if not activities_in_plan:
        return findings
    missing = activities_in_plan - activities_in_history
    if missing:
        findings.append(Finding(
            id=next_id(id_counter), severity="MEDIUM", category="workflow",
            title="plan.yaml workflow.completed and status.yaml activity_history disagree",
            detail=f"Activities in plan.yaml workflow.completed missing from status.yaml activity_history: {sorted(missing)}. Per gse-orchestrator.md Sprint Plan Maintenance, both files must be updated atomically at each transition.",
            evidence=f"Plan-only activities: {sorted(missing)}",
            recommendation="Review Sprint Plan Maintenance application; may indicate a silent skip.",
            auto_fixable=False, fix_command=None,
        ))
    return findings


# ---------------------------------------------------------------------------
# Check 9 — Workflow completed matches reality (artefacts exist)
# ---------------------------------------------------------------------------

def check_workflow_completed_artefacts(id_counter):
    """For each activity in plan.yaml.workflow.completed, verify expected artefact exists."""
    findings = []
    plan_file = GSE_DIR / "plan.yaml"
    sprint_dir = get_current_sprint_dir()
    if not plan_file.exists() or not sprint_dir:
        return findings
    plan_content = plan_file.read_text(encoding="utf-8")
    expected_artefacts = {
        "reqs": "reqs.md", "design": "design.md", "preview": "preview.md",
        "tests": "test-strategy.md", "review": "review.md",
    }
    completed_activities = _workflow_completed_activities(plan_content)
    for activity in completed_activities:
        expected = expected_artefacts.get(activity)
        if expected and not _real_file(sprint_dir / expected):  # seeded counts as absent
            findings.append(Finding(
                id=next_id(id_counter), severity="HIGH", category="workflow",
                title=f"Activity '{activity}' marked completed but expected artefact '{expected}' is missing",
                detail=f"plan.yaml lists '{activity}' in workflow.completed but {sprint_dir / expected} does not exist. The activity was marked complete without producing its artefact — a silent methodology violation.",
                evidence=f"plan.yaml completed: {activity}; file {expected} not found in sprint dir",
                recommendation=f"Either re-run /gse:{activity} to produce the artefact, or remove the entry from plan.yaml workflow.completed.",
                auto_fixable=False, fix_command=None,
            ))
    return findings


# ---------------------------------------------------------------------------
# Check 10 — Git state consistency
# ---------------------------------------------------------------------------

def check_git_state_consistency(id_counter):
    """If git.strategy = worktree | branch-only, git repo must exist with commits on main."""
    findings = []
    config = parse_yaml_simple(GSE_DIR / "config.yaml")
    git_strategy = config.get("git.strategy")
    if git_strategy not in ("worktree", "branch-only"):
        return findings
    git_dir = ROOT / ".git"
    if not git_dir.exists():
        findings.append(Finding(
            id=next_id(id_counter), severity="HIGH", category="git-state",
            title=f"config declares git.strategy: {git_strategy} but no git repository exists",
            detail=f"config.yaml sets git.strategy: {git_strategy} which requires a git repo with commits on main. {git_dir} is missing. Per HUG Step 4 Git Initialization, the foundational commit is mandatory before branching operations.",
            evidence=f"config.yaml: git.strategy={git_strategy}, {git_dir} not found",
            recommendation="Run /gse:go (auto-triggers Step 2.7 Git Baseline Verification) or initialize git manually.",
            auto_fixable=False, fix_command=None,
        ))
        return findings
    import subprocess
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--verify", "main"],
            capture_output=True, text=True, cwd=str(ROOT), timeout=5,
        )
        if result.returncode != 0:
            findings.append(Finding(
                id=next_id(id_counter), severity="HIGH", category="git-state",
                title="main branch has no verifiable commit",
                detail=f"config.yaml git.strategy={git_strategy} requires commits on main. git rev-parse --verify main failed.",
                evidence=f"git rev-parse --verify main failed: {result.stderr.strip()}",
                recommendation="Create a foundational commit on main (chore: initialize repository) per spec §P12.",
                auto_fixable=False, fix_command=None,
            ))
    except (subprocess.TimeoutExpired, FileNotFoundError):
        pass
    return findings


# ---------------------------------------------------------------------------
# Check 11 — Sprint freeze honored
# ---------------------------------------------------------------------------

def check_sprint_freeze_honored(id_counter):
    """If plan.yaml.status = completed, no TASK in that sprint should have non-terminal status."""
    findings = []
    plan_file = GSE_DIR / "plan.yaml"
    if not plan_file.exists():
        return findings
    plan = parse_yaml_simple(plan_file)
    if plan.get("status") != "completed":
        return findings
    backlog_file = GSE_DIR / "backlog.yaml"
    if not backlog_file.exists():
        return findings
    backlog_content = backlog_file.read_text(encoding="utf-8")
    sprint_num = plan.get("sprint")
    if not sprint_num:
        return findings
    task_blocks = re.split(r'(?m)^\s*-\s+id:\s*(TASK-\d+)', backlog_content)
    for i in range(1, len(task_blocks), 2):
        task_id = task_blocks[i]
        task_body = task_blocks[i + 1] if i + 1 < len(task_blocks) else ""
        if f"sprint: {sprint_num}" not in task_body:
            continue
        status_match = re.search(r'status:\s*(\w+)', task_body)
        if not status_match:
            continue
        task_status = status_match.group(1).strip()
        if task_status in ("planned", "in-progress", "review", "fixing"):
            findings.append(Finding(
                id=next_id(id_counter), severity="HIGH", category="sprint-freeze",
                title=f"{task_id} in frozen sprint {sprint_num} has non-terminal status '{task_status}'",
                detail=f"plan.yaml.status='completed' (sprint {sprint_num} frozen per Sprint Freeze Invariant spec §14.3), but {task_id} has status={task_status}. Sprint closure immutability violated.",
                evidence=f"plan.yaml.status=completed, {task_id} status={task_status}",
                recommendation="Either resolve the TASK to a terminal state (delivered/done/reviewed) before freezing, or open a successor sprint for pending work.",
                auto_fixable=False, fix_command=None,
            ))
    return findings


# ---------------------------------------------------------------------------
# Check 12 — Intent artefact exists for greenfield
# ---------------------------------------------------------------------------

def check_intent_artefact_greenfield(id_counter):
    """If greenfield (no package manifest, no source dir), docs/intent.md should exist."""
    findings = []
    intent = DOCS_DIR / "intent.md"
    if intent.exists():
        return findings
    package_manifests = ["package.json", "pyproject.toml", "Cargo.toml", "go.mod", "requirements.txt"]
    has_manifest = any((ROOT / m).exists() for m in package_manifests)
    source_dirs = ["src", "app", "lib", "source"]
    has_source_dir = any((ROOT / d).is_dir() for d in source_dirs)
    if has_manifest or has_source_dir:
        return findings
    status = parse_yaml_simple(GSE_DIR / "status.yaml")
    sprint = status.get("current_sprint", 0)
    if sprint >= 1:
        findings.append(Finding(
            id=next_id(id_counter), severity="MEDIUM", category="intent",
            title="Greenfield project has no intent artefact (INT-001)",
            detail="Per spec §3 Step 5 Intent Capture, greenfield projects must produce INT-001 at docs/intent.md before complexity assessment. Current sprint ≥ 1 but no intent file.",
            evidence="docs/intent.md not found; no package manifest or source directory detected",
            recommendation="Re-run /gse:go; the orchestrator will enter Intent Capture if the project is still greenfield.",
            auto_fixable=False, fix_command=None,
        ))
    return findings


# ---------------------------------------------------------------------------
# Check 13 — Backlog traces.derives_from populated
# ---------------------------------------------------------------------------

def check_backlog_traces_populated(id_counter):
    """Each TASK should have traces.derives_from with at least one entry."""
    findings = []
    backlog_file = GSE_DIR / "backlog.yaml"
    if not backlog_file.exists():
        return findings
    content = backlog_file.read_text(encoding="utf-8")
    task_blocks = re.split(r'(?m)^\s*-\s+id:\s*(TASK-\d+)', content)
    missing = []
    for i in range(1, len(task_blocks), 2):
        task_id = task_blocks[i]
        task_body = task_blocks[i + 1] if i + 1 < len(task_blocks) else ""
        derives_nested = re.search(r'derives_from:\s*\n\s*-\s+\S+', task_body)
        derives_inline = re.search(r'derives_from:\s*\[([^\]]*)\]', task_body)
        has_entry = bool(derives_nested) or (derives_inline and derives_inline.group(1).strip())
        if not has_entry:
            missing.append(task_id)
    if missing:
        findings.append(Finding(
            id=next_id(id_counter), severity="LOW", category="backlog",
            title=f"{len(missing)} TASK(s) missing traces.derives_from",
            detail=f"Per spec §P6 Traceability, every artefact must trace to its origin. TASKs without derives_from lose provenance. Missing: {', '.join(missing[:5])}{'...' if len(missing) > 5 else ''}.",
            evidence=f"TASKs with empty or missing derives_from: {missing}",
            recommendation="Populate traces.derives_from for each TASK (INT-NNN, PLN-NNN, user request, etc.).",
            auto_fixable=False, fix_command=None,
        ))
    return findings


# ---------------------------------------------------------------------------
# Check 14 — Coach workflow_observations consistent
# ---------------------------------------------------------------------------

def check_coach_observations(id_counter):
    """If coach.enabled, workflow_observations should have entries during active sprints."""
    findings = []
    config = parse_yaml_simple(GSE_DIR / "config.yaml")
    if not config.get("coach.enabled", False):
        return findings
    status = parse_yaml_simple(GSE_DIR / "status.yaml")
    sprint = status.get("current_sprint", 0)
    if sprint < 1:
        return findings
    status_file = GSE_DIR / "status.yaml"
    if not status_file.exists():
        return findings
    status_content = status_file.read_text(encoding="utf-8")
    observation_count = len(re.findall(r'(?m)^\s*-\s+axis:', status_content))
    history_count = len(re.findall(r'(?m)^\s+-\s+activity:', status_content))
    if history_count >= 5 and observation_count == 0:
        findings.append(Finding(
            id=next_id(id_counter), severity="MEDIUM", category="coach",
            title="Coach enabled but no workflow observations recorded",
            detail=f"config.yaml coach.enabled: true, but status.yaml workflow_observations is empty after {history_count} activities. Coach is silent or invocation is skipped.",
            evidence=f"activity_history: {history_count} entries, workflow_observations: 0 entries",
            recommendation="Verify the orchestrator invokes the coach per its delegation invariant (src/agents/gse-orchestrator.md).",
            auto_fixable=False, fix_command=None,
        ))
    return findings


# ---------------------------------------------------------------------------
# Check 15 — Open questions resolution status
# ---------------------------------------------------------------------------

def check_open_questions_resolution(id_counter):
    """Open questions (OQ-NNN) should be resolved by their target activity."""
    findings = []
    intent = DOCS_DIR / "intent.md"
    if not intent.exists():
        return findings
    content = intent.read_text(encoding="utf-8")
    pending_oqs = re.findall(
        r'id:\s*(OQ-\d+)[\s\S]*?resolves_in:\s*(\w+)[\s\S]*?status:\s*pending',
        content)
    if not pending_oqs:
        return findings
    status_file = GSE_DIR / "status.yaml"
    status_content = status_file.read_text(encoding="utf-8") if status_file.exists() else ""
    for oq_id, resolves_in in pending_oqs:
        resolves_in_lower = resolves_in.lower()
        if re.search(rf'(?m)activity:\s*{resolves_in_lower}\b', status_content):
            findings.append(Finding(
                id=next_id(id_counter), severity="MEDIUM", category="open-questions",
                title=f"{oq_id} is still pending but {resolves_in} activity has already completed",
                detail=f"{oq_id} in docs/intent.md declares resolves_in: {resolves_in} with status: pending, but {resolves_in} is listed as completed in status.yaml activity_history. Per Open Questions Resolution Invariant, each OQ must be resolved in-place when its target activity runs.",
                evidence=f"{oq_id} status=pending, {resolves_in} listed as completed",
                recommendation=f"Update {oq_id} in docs/intent.md: set status: resolved, fill resolved_at, answer, answered_by, confidence.",
                auto_fixable=False, fix_command=None,
            ))
    return findings


# ---------------------------------------------------------------------------
# Check 16 — REQ ↔ TST traceability across all sprints (docs/sprints + docs/archive)
# ---------------------------------------------------------------------------

def _current_sprint_number(sprint_dirs):
    """status.yaml current_sprint; else the highest sprint dir that is not wholly seeded."""
    status = parse_yaml_simple(GSE_DIR / "status.yaml")
    try:
        cur = int(status.get("current_sprint") or 0)
    except (TypeError, ValueError):
        cur = 0
    if cur:
        return cur
    for d in reversed(sprint_dirs):
        mds = list(d.glob("*.md"))
        if mds and not all(_is_seeded(f) for f in mds):
            return _sprint_number(d)
    return None


def _known_decisions():
    """DEC- ids recorded in .gse/decisions.md: a heading `### DEC-NNN — title` (canonical
    format, templates/decisions.md) or an `id: DEC-NNN` line. Empty set if the file is absent."""
    try:
        text = (GSE_DIR / "decisions.md").read_text(encoding="utf-8")
    except OSError:
        return set()
    return set(re.findall(r'(?m)^\s*(?:#{1,6}\s+|[-*]?\s*id:\s*)\**(DEC-\d+)', text))


def check_traceability(id_counter):
    """Project-wide REQ ↔ TST traceability (design: /gse:compound Step 4.5 — Sprint Consolidation).

    The latest reqs.md (highest-numbered sprint dir holding one, seeded included) is the
    current state of the requirements. Findings:
      - HIGH   REQ id lost: an id of an earlier reqs.md is missing from the latest one
               (only when the latest is carry-over format, i.e. has a `**Since:**` bullet).
      - MEDIUM must REQ without TST: active Must REQ of the latest reqs.md that no TST
               of any sprint validates (REQs created/changed in the current sprint are
               ignored while the current sprint has no TST yet). A REQ with a test waiver
               (`**Tests:** waived — DEC-NNN (reason)`) citing a DEC- id is not reported.
      - LOW    test waiver cites unknown decision: the waived REQ has no TST and the DEC-
               id of its waiver is absent from .gse/decisions.md.
      - MEDIUM TST → unknown REQ: a TST validates an id absent from every reqs.md.
      - LOW    TST of retired REQ: every REQ a TST validates is retired.
    """
    findings = []
    sprint_dirs = _all_sprint_dirs()
    req_files = []  # [(sprint number, path, parsed)]
    for d in sprint_dirs:
        f = d / "reqs.md"
        if f.is_file():
            req_files.append((_sprint_number(d), f, _parse_reqs(f)))
    if not req_files:
        return findings

    latest_num, latest_path, latest = req_files[-1]
    known = {}  # id -> last status seen (in sprint order), latest file wins
    last_seen = {}  # id -> (sprint number, path) of the last reqs.md holding it
    for num, f, parsed in req_files:
        for rid, r in parsed.items():
            known[rid] = r
            last_seen[rid] = (num, f)
    for rid, r in latest.items():
        known[rid] = r

    tsts = {}  # TST id -> (set of REQ ids, sprint number, path)
    sprints_with_tst = set()
    for d in sprint_dirs:
        for f in _sprint_test_files(d):
            for tid, rids in _parse_tsts(f).items():
                entry = tsts.setdefault(tid, (set(), _sprint_number(d), f))
                entry[0].update(rids)
                sprints_with_tst.add(_sprint_number(d))
    validated = {}
    for tid, (rids, _, _) in tsts.items():
        for rid in rids:
            validated.setdefault(rid, []).append(tid)

    def rel(p):
        try:
            return str(p.relative_to(ROOT))
        except ValueError:
            return str(p)

    # HIGH — REQ id lost (carry-over format only)
    if any(r["since"] is not None for r in latest.values()):
        lost = sorted(rid for rid in last_seen if rid not in latest)
        for rid in lost:
            num, f = last_seen[rid]
            findings.append(Finding(
                id=next_id(id_counter), severity="HIGH", category="traceability",
                title=f"REQ id lost: {rid}",
                detail=f"{rid} appears in {rel(f)} (sprint {num}) but not in the latest {rel(latest_path)}. "
                       "The latest reqs.md must hold every REQ, active and retired (carry-over rule); a REQ "
                       "that no longer applies is retired, never deleted.",
                evidence=f"{rid} last seen in {rel(f)}; absent from {rel(latest_path)}",
                recommendation=f"Restore {rid} in {rel(latest_path)} (with **Status:** retired if it no longer applies).",
            ))

    # MEDIUM — must REQ without TST
    current = _current_sprint_number(sprint_dirs)
    current_has_tst = current in sprints_with_tst
    decisions = None  # read lazily, only when a waiver needs it
    for rid in sorted(latest):
        r = latest[rid]
        if r["status"] == "retired" or validated.get(rid):
            continue
        if r["tests_waived"] and r["waiver_dec"]:
            if decisions is None:
                decisions = _known_decisions()
            if r["waiver_dec"] not in decisions:
                findings.append(Finding(
                    id=next_id(id_counter), severity="LOW", category="traceability",
                    title=f"Test waiver cites unknown decision: {rid} → {r['waiver_dec']}",
                    detail=f"{rid} in {rel(latest_path)} is waived from testing by {r['waiver_dec']}, "
                           "but that decision is not recorded in .gse/decisions.md.",
                    evidence=f"**Tests:** waived — {r['waiver_dec']}; no {r['waiver_dec']} heading in .gse/decisions.md",
                    recommendation=f"Record {r['waiver_dec']} in .gse/decisions.md, fix the DEC id, "
                                   f"or add a TST with **Validates:** {rid}.",
                ))
            continue
        if r["priority"] != "must":
            continue
        if current is not None and not current_has_tst and current in (r["since"], _sprint_of(r["changed"])):
            continue  # current sprint ignored before its tests are written
        findings.append(Finding(
            id=next_id(id_counter), severity="MEDIUM", category="traceability",
            title=f"Must REQ without TST: {rid}",
            detail=f"{rid} (priority Must, status {r['status'] or 'unset'}) in {rel(latest_path)} is not validated "
                   "by any TST in docs/sprints/ or docs/archive/ (per spec §P6 — Traceability).",
            evidence=f"no **Validates:** / **Implements:** / frontmatter validates: link to {rid}",
            recommendation=f"Add a TST with **Validates:** {rid} via /gse:tests, or lower its priority. If a "
                           "recorded decision says it is verified without a test, add the bullet "
                           "`**Tests:** waived — DEC-NNN (reason)` to the REQ.",
        ))

    # MEDIUM — TST → unknown REQ ; LOW — TST of retired REQ
    for tid in sorted(tsts):
        rids, num, f = tsts[tid]
        if not rids:
            continue
        unknown = sorted(rid for rid in rids if rid not in known)
        if unknown:
            findings.append(Finding(
                id=next_id(id_counter), severity="MEDIUM", category="traceability",
                title=f"TST → unknown REQ: {tid}",
                detail=f"{tid} ({rel(f)}, sprint {num}) validates {', '.join(unknown)}, absent from every reqs.md "
                       "in docs/sprints/ and docs/archive/.",
                evidence=f"{tid} → {', '.join(unknown)}",
                recommendation=f"Fix the REQ id in {tid}, or restore the missing REQ.",
            ))
        elif all(known[rid]["status"] == "retired" for rid in rids):
            succ = sorted({s for rid in rids for s in known[rid]["superseded_by"]})
            findings.append(Finding(
                id=next_id(id_counter), severity="LOW", category="traceability",
                title=f"TST of retired REQ: {tid}",
                detail=f"{tid} ({rel(f)}, sprint {num}) validates only retired REQs: {', '.join(sorted(rids))}."
                       + (f" Superseded by {', '.join(succ)}." if succ else ""),
                evidence=f"{tid} → {', '.join(sorted(rids))} (all retired)",
                recommendation=(f"Point {tid} at {', '.join(succ)} or retire the test." if succ
                                else f"Retire {tid} or point it at an active REQ."),
            ))
    return findings


# ---------------------------------------------------------------------------
# Main audit runner
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Check 17 — Evidence references resolve (campaign file, fix commit)
# ---------------------------------------------------------------------------

def check_evidence_references(id_counter):
    """Delegates to evidence.py `check` (same folder): a `campaign_ref` must be a
    file, a `fixed_by_commit` must be a commit (spec §6.3 — Test Execution and Evidence)."""
    findings = []
    tool = Path(__file__).resolve().parent / "evidence.py"
    if not tool.is_file():
        return findings
    spec = importlib.util.spec_from_file_location("gse_evidence", tool)
    evidence = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(evidence)
    result = evidence.check(ROOT)

    def add(severity, title, detail, proof, recommendation):
        findings.append(Finding(
            id=next_id(id_counter), severity=severity, category="evidence-references",
            title=title, detail=detail, evidence=proof, recommendation=recommendation,
            auto_fixable=False, fix_command=None,
        ))

    for c in result["unresolved_campaigns"]:
        add("HIGH", f"{c['task']} cites a test campaign that does not exist",
            "test_evidence.campaign_ref names a file that is not in the project: the test result is not backed by a run.",
            f"backlog.yaml {c['task']} campaign_ref={c['campaign_ref']}",
            f"Run /gse:tests --run, then evidence.py test --task {c['task']}.")
    for c in result["unresolved_commits"]:
        add("HIGH", f"{c['finding']} is marked fixed by a commit that does not exist",
            "fixed_by_commit does not resolve in this git repository: the fix cannot be traced.",
            f"{c['file']} {c['finding']} fixed_by_commit={c['commit']}",
            f"Find the fixing commit, then evidence.py fixed --finding {c['finding']} --commit <rev>.")
    hand = result["evidence_not_written_by_tool"]
    if hand:
        add("LOW", f"{len(hand)} TASK(s) carry test evidence that evidence.py did not write",
            "The block has no `written_by: evidence.py`: its values were not computed from a campaign report.",
            "backlog.yaml " + ", ".join(hand),
            "Rewrite each one with evidence.py test --task TASK-NNN.")
    return findings


# ---------------------------------------------------------------------------
# Check 18 — Who answered the Gates (decision journal: author, delegation, review, pending)
# ---------------------------------------------------------------------------

_DEC_HEADING = re.compile(r'(?m)^#{2,4}\s+\**(DEC-\d+)\b[^\n]*$')
_DEC_FIELD = re.compile(
    r'(?im)^\s*[-*]?\s*\**\s*(tier|status|sprint|decided by|reviewed)\s*:?\**\s*:?\s*(.*)$')
_AUTHORS = ("user", "agent", "agent (delegated)")


def _parse_decisions():
    """One record per `DEC-NNN` heading of .gse/decisions.md (canonical format:
    templates/decisions.md): {id, tier, status, sprint, decided_by, reviewed}.
    HTML comments are dropped; bold markers and case are ignored; a missing field is ''.
    The template's own `DEC-NNN` placeholder has no digits and is not matched."""
    try:
        text = (GSE_DIR / "decisions.md").read_text(encoding="utf-8")
    except OSError:
        return []
    text = re.sub(r'<!--.*?-->', '', text, flags=re.S)
    heads = list(_DEC_HEADING.finditer(text))
    records = []
    for i, h in enumerate(heads):
        body = text[h.end():heads[i + 1].start() if i + 1 < len(heads) else len(text)]
        rec = {"id": h.group(1), "tier": "", "status": "", "sprint": None, "decided_by": "", "reviewed": ""}
        for name, value in _DEC_FIELD.findall(body):
            key = name.lower().replace(" ", "_")
            value = re.sub(r'\s+', ' ', value.replace("*", "").replace("`", "")).strip()
            if key == "sprint":
                m = re.search(r'\d+', value)
                rec["sprint"] = int(m.group(0)) if m else None
            elif not rec[key]:
                rec[key] = value if key == "reviewed" else value.lower()
        if rec["decided_by"] in ("agent-delegated", "agent delegated", "agent(delegated)"):
            rec["decided_by"] = "agent (delegated)"
        records.append(rec)
    return records


def check_decision_authorship(id_counter):
    """A Gate is answered by the user, or by the agent under a delegation the user set
    (spec §P7 — Level of automation). Reads what the decision journal records:
      - HIGH    a Gate-tier entry, not pending, decided by plain `agent`;
      - MEDIUM  entries (not pending, not draft) without a readable author;
      - MEDIUM  delegated entries of a delivered sprint that were never reviewed;
      - LOW     entries still pending from an earlier sprint.
    A decision that was never recorded is out of reach of this check."""
    findings = []
    records = _parse_decisions()
    if not records:
        return findings

    def add(severity, title, detail, proof, recommendation):
        findings.append(Finding(
            id=next_id(id_counter), severity=severity, category="decision-authorship",
            title=title, detail=detail, evidence=proof, recommendation=recommendation,
            auto_fixable=False, fix_command=None,
        ))

    def ids(recs):
        names = [r["id"] for r in recs]
        return ", ".join(names[:10]) + (f" (+{len(names) - 10} more)" if len(names) > 10 else "")

    status = parse_yaml_simple(GSE_DIR / "status.yaml")
    try:
        current = int(status.get("current_sprint") or 0)
    except (TypeError, ValueError):
        current = 0
    plan = parse_yaml_simple(GSE_DIR / "plan.yaml") if (GSE_DIR / "plan.yaml").exists() else {}
    current_delivered = plan.get("status") == "completed"

    def delivered(rec):
        s = rec["sprint"]
        return s is not None and (s < current or (s == current and current_delivered))

    for r in records:
        if r["tier"] == "gate" and r["status"] != "pending" and r["decided_by"] == "agent":
            add("HIGH", f"{r['id']}: a Gate decided by the agent without delegation",
                "The entry is Gate tier and names the plain `agent` as the one who decided: neither the user "
                "nor a delegation (`agent (delegated)`) answered it (spec §P4 — No implicit consent).",
                f".gse/decisions.md {r['id']} Tier=Gate, Decided by=agent",
                "Present this decision to the user now; record the answer (`Decided by: user`), "
                "or `agent (delegated)` if the user leaves it to the agent.")

    unreadable = [r for r in records if r["status"] not in ("pending", "draft")
                  and r["decided_by"] not in _AUTHORS]
    if unreadable:
        add("MEDIUM", f"{len(unreadable)} decision(s) without a readable author",
            "`Decided by` is missing or is not one of `user`, `agent`, `agent (delegated)`: "
            "the journal does not say who decided.",
            ".gse/decisions.md " + ids(unreadable),
            "Fill `Decided by` on each entry (format: templates/decisions.md).")

    unreviewed = [r for r in records if r["decided_by"] == "agent (delegated)"
                  and not r["reviewed"] and delivered(r)]
    if unreviewed:
        add("MEDIUM", f"{len(unreviewed)} delegated decision(s) of a delivered sprint never reviewed",
            "These Gates were answered by the agent under a delegation and the sprint was delivered "
            "without the user's review (/gse:deliver Step 1.7 — Delegated Decisions Review).",
            ".gse/decisions.md " + ids(unreviewed),
            "Run /gse:status --decisions and keep or reopen each one; the review writes the `Reviewed:` line.")

    stale = [r for r in records if r["status"] == "pending" and r["sprint"] is not None
             and current and r["sprint"] < current]
    if stale:
        add("LOW", f"{len(stale)} Gate(s) pending since an earlier sprint",
            "A Gate without an answer comes back at each session start; these are still waiting.",
            ".gse/decisions.md " + ids(stale),
            "Answer them at the next /gse:go, or run /gse:status --decisions.")
    return findings


# Ordered registry of checks: (selector name for --check, function).
CHECKS = [
    ("dashboard-freshness", check_dashboard_freshness),      # 1
    ("test-evidence", check_test_evidence),                  # 2
    ("required-files", check_required_files),                # 3
    ("req-format", check_req_format),                        # 4
    ("review-severity-format", check_review_severity_format),  # 5
    ("health-dimensions", check_health_dimensions_nested),   # 6
    ("test-reports", check_test_reports_non_empty),          # 7
    ("activity-history", check_activity_history_coherence),  # 8
    ("workflow-artefacts", check_workflow_completed_artefacts),  # 9
    ("git-state", check_git_state_consistency),              # 10
    ("sprint-freeze", check_sprint_freeze_honored),          # 11
    ("intent", check_intent_artefact_greenfield),            # 12
    ("backlog-traces", check_backlog_traces_populated),      # 13
    ("coach-observations", check_coach_observations),        # 14
    ("open-questions", check_open_questions_resolution),     # 15
    ("traceability", check_traceability),                    # 16
    ("evidence-references", check_evidence_references),      # 17
    ("decision-authorship", check_decision_authorship),      # 18
]


def run_audit(only=None):
    """Run the deterministic checks (all, or the names in `only`) and return the findings."""
    id_counter = [0]  # mutable box for allocation order (J.2.a.4.B)
    findings = []
    for name, check in CHECKS:
        if only and name not in only:
            continue
        findings.extend(check(id_counter))
    return findings


def format_human_readable(findings):
    """Format findings for human reading (CLI default output)."""
    if not findings:
        return "✅ All methodology checks passed. No drift detected.\n"
    lines = [f"Methodology audit — {len(findings)} finding(s) detected:"]
    by_sev = {"CRITICAL": [], "HIGH": [], "MEDIUM": [], "LOW": []}
    for f in findings:
        by_sev.setdefault(f.severity, []).append(f)
    for sev in ["CRITICAL", "HIGH", "MEDIUM", "LOW"]:
        items = by_sev.get(sev, [])
        if not items:
            continue
        lines.append(f"\n## {sev} ({len(items)})")
        for f in items:
            lines.append(f"\n{f.id} [{f.severity}] — {f.title}")
            lines.append(f"  category: {f.category}")
            lines.append(f"  detail: {f.detail}")
            lines.append(f"  evidence: {f.evidence}")
            lines.append(f"  recommendation: {f.recommendation}")
            lines.append(f"  auto_fixable: {f.auto_fixable}")
            if f.fix_command:
                lines.append(f"  fix_command: {f.fix_command}")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(
        description="GSE-One Project Audit — Deterministic methodology audit"
    )
    parser.add_argument("--json", action="store_true",
                        help="Output findings as JSON (consumed by /gse:audit activity)")
    parser.add_argument("--severity-filter",
                        choices=["CRITICAL", "HIGH", "MEDIUM", "LOW"],
                        default=None,
                        help="Only report findings at or above this severity")
    parser.add_argument("--check", action="append", default=None, metavar="NAME",
                        help="Run only this check (repeatable or comma-separated). Names: "
                             + ", ".join(n for n, _ in CHECKS))
    args = parser.parse_args()

    only = None
    if args.check:
        only = {n.strip() for item in args.check for n in item.split(",") if n.strip()}
        unknown = sorted(only - {n for n, _ in CHECKS})
        if unknown:
            sys.stderr.write(f"Unknown check name(s): {', '.join(unknown)}. "
                             f"Known: {', '.join(n for n, _ in CHECKS)}\n")
            sys.exit(2)

    if not GSE_DIR.exists():
        sys.stderr.write(f"No .gse/ directory found at {ROOT}. Run /gse:go to initialize.\n")
        sys.exit(1)

    findings = run_audit(only)

    if args.severity_filter:
        order = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1}
        threshold = order[args.severity_filter]
        findings = [f for f in findings if order.get(f.severity, 0) >= threshold]

    if args.json:
        output = {
            "audit_version": AUDIT_ENGINE_VERSION,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "project_root": str(ROOT),
            "phase": "Phase 1 deterministic (checks 1-18)",
            "checks": [n for n, _ in CHECKS if not only or n in only],
            "findings": [asdict(f) for f in findings],
        }
        print(json.dumps(output, indent=2))
    else:
        print(format_human_readable(findings))

    if not findings:
        sys.exit(0)
    order_val = {"LOW": 1, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}
    max_val = max(order_val.get(f.severity, 1) for f in findings)
    sys.exit(max_val)


if __name__ == "__main__":
    main()
