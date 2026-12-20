#!/usr/bin/env python3
# @gse-tool audit 1.0
"""GSE-One methodology repository auditor — deterministic checks only.

Usage:
    Registry commands (canonical /gse-meta-audit flow — single JSON registry):
        python3 gse-one/audit.py --emit-registry       # archive previous + seed _LOCAL/audit/audit.json
        python3 gse-one/audit.py --backlog-promote     # recommendations -> durable _LOCAL/audit/backlog.json
        python3 gse-one/audit.py --backlog-list        # list backlog items with age in audit runs
        python3 gse-one/audit.py --backlog-set BKL-xxxxxxxx=in_progress
        python3 gse-one/audit.py --merge <file>        # fold in LLM findings/recommendations/clusters
        python3 gse-one/audit.py --set-verdicts <file> # apply Phase 3.5 verdicts in place
        python3 gse-one/audit.py --render [--out PATH] # render registry to throwaway markdown (/tmp)

    CLI-standalone flow (deterministic report to stdout / auto-save):
        python3 gse-one/audit.py                       # full, markdown output + auto-save
        python3 gse-one/audit.py --format json         # for CI / scripting
        python3 gse-one/audit.py --category version    # only one category
        python3 gse-one/audit.py --cluster deploy-cluster  # only files in a cluster
        python3 gse-one/audit.py --list-clusters       # show catalog clusters
        python3 gse-one/audit.py --fail-on error       # exit 1 on errors
        python3 gse-one/audit.py --no-save             # stdout only, don't save
        python3 gse-one/audit.py --save-to <path>      # explicit output path

In the CLI-standalone flow, the report is saved by default to
`_LOCAL/audits/audit-<ISO-timestamp>.md` (and copied to
`_LOCAL/audits/latest.md` for convenience). The `_LOCAL/` directory is
gitignored, so saved reports never leak into git. Use `--no-save` to
disable the auto-save (stdout only).

For reasoning-based checks (LLM), use the `/gse-meta-audit` slash command in
Claude Code — it invokes this script for deterministic checks, then
performs semantic reasoning via the methodology-auditor agent across the
LLM audit jobs (Categories A-E) defined in .claude/audit-jobs.json — the
Category F jobs are covered here, deterministically. The slash command
persists its full augmented audit (deterministic + LLM findings) to the
single canonical registry `_LOCAL/audit/audit.json`, driven through the
registry commands above; markdown for that flow is only a throwaway
`--render` output.

This tool audits the gensem repo itself (not user projects). It lives in
gse-one/ alongside gse_generate.py (both are maintainer tools).

Dependencies:
    stdlib only for all core checks. PyYAML is an optional dependency used
    by audit_templates() to validate YAML schema files under src/templates/;
    when missing, template YAML validation is skipped and other checks are
    unaffected (see the try/except block below).
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

# Optional PyYAML for YAML schema validation
try:
    import yaml  # type: ignore[import-not-found]
    _HAS_YAML = True
except ImportError:
    _HAS_YAML = False


# ---------------------------------------------------------------------------
# Paths (relative to repo root, computed from this file's location)
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parents[1]
GSE_ONE = REPO_ROOT / "gse-one"
SRC = GSE_ONE / "src"
PLUGIN = GSE_ONE / "plugin"

CATEGORIES = [
    "version",
    "file_integrity",
    "plugin_parity",
    "cross_refs",
    "numeric",
    "links",
    "git",
    "python",
    "templates",
    "todos",
    "test_coverage",
    "freshness",
    "agent_activation",
    # Category F — Distribution hygiene (plugin-as-product invariants)
    "plugin_language",
    "plugin_secrets",
    "plugin_personal",
    "plugin_debug",
    "plugin_runtime_paths",
    # Audit-directory organization hygiene (registry/backlog/archive contract)
    "audit_layout",
]


# ---------------------------------------------------------------------------
# Finding + Report dataclasses
# ---------------------------------------------------------------------------


@dataclass
class Finding:
    category: str
    severity: str  # "error" | "warning" | "info" | "recommendation"
    title: str
    detail: str = ""
    fix_hint: str = ""
    location: str = ""
    file: str = ""  # canonical file path (relative to repo root) for cluster mapping
    job_id: str = "python-engine"  # which job produced this finding (for traceability)


@dataclass
class Report:
    version: str
    timestamp: str
    repo_root: str
    findings: list = field(default_factory=list)

    def errors(self) -> list:
        return [f for f in self.findings if f.severity == "error"]

    def warnings(self) -> list:
        return [f for f in self.findings if f.severity == "warning"]

    def info(self) -> list:
        return [f for f in self.findings if f.severity == "info"]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _read_text(p: Path) -> str:
    if not p.exists():
        return ""
    return p.read_text(encoding="utf-8", errors="replace")


def _read_json(p: Path) -> dict:
    try:
        data = json.loads(_read_text(p))
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def _extract_constants() -> dict:
    """Parse gse_generate.py to extract ACTIVITY_NAMES and SPECIALIZED_AGENTS."""
    gen = _read_text(GSE_ONE / "gse_generate.py")
    result = {"ACTIVITY_NAMES": [], "SPECIALIZED_AGENTS": []}
    for key in result:
        match = re.search(
            rf"^{key}\s*=\s*\[(.*?)\]",
            gen,
            re.DOTALL | re.MULTILINE,
        )
        if match:
            content = match.group(1)
            items = re.findall(r'"([^"]+)"', content)
            result[key] = items
    return result


def _strip_md_ext(names: list) -> list:
    return [n[:-3] if n.endswith(".md") else n for n in names]


# ---------------------------------------------------------------------------
# Category 1 — Version consistency
# ---------------------------------------------------------------------------


def audit_version() -> list:
    """Check VERSION file consistency across plugin manifests (Claude, Cursor) and generator."""
    findings: list = []
    version = _read_text(REPO_ROOT / "VERSION").strip()
    if not version:
        return [Finding("version", "error", "VERSION file missing or empty")]

    claude_v = _read_json(PLUGIN / ".claude-plugin" / "plugin.json").get("version", "")
    cursor_v = _read_json(PLUGIN / ".cursor-plugin" / "plugin.json").get("version", "")
    opencode_json = _read_json(PLUGIN / "opencode" / "opencode.json")
    opencode_v = ""
    if isinstance(opencode_json.get("gse"), dict):
        opencode_v = opencode_json["gse"].get("version", "")

    for name, v in [("Claude", claude_v), ("Cursor", cursor_v), ("opencode", opencode_v)]:
        if not v:
            findings.append(
                Finding(
                    "version",
                    "warning",
                    f"{name} manifest has no version field",
                    "",
                    "Check manifest generation in gse_generate.py",
                )
            )
        elif v != version:
            findings.append(
                Finding(
                    "version",
                    "error",
                    f"{name} manifest version mismatch",
                    f"VERSION={version}, manifest={v}",
                    "Regenerate: cd gse-one && python3 gse_generate.py --clean --verify",
                )
            )

    changelog = _read_text(REPO_ROOT / "CHANGELOG.md")
    m = re.search(r"##\s+\[(\d+\.\d+\.\d+)\]", changelog)
    if m:
        latest = m.group(1)
        if latest != version:
            findings.append(
                Finding(
                    "version",
                    "warning",
                    "CHANGELOG latest entry does not match VERSION",
                    f"VERSION={version}, latest CHANGELOG={latest}",
                    "Add a CHANGELOG entry for the current VERSION, or bump VERSION",
                )
            )

    if not findings:
        findings.append(
            Finding("version", "info", f"version consistency OK (all at {version})")
        )
    return findings


# ---------------------------------------------------------------------------
# Category 2 — File integrity
# ---------------------------------------------------------------------------


def audit_file_integrity() -> list:
    """Check spec / design / activity / agent file presence against generator constants."""
    findings: list = []
    consts = _extract_constants()
    activity_names = consts["ACTIVITY_NAMES"]
    agents = _strip_md_ext(consts["SPECIALIZED_AGENTS"])

    # Activities
    missing_act = []
    for name in activity_names:
        if not (SRC / "activities" / f"{name}.md").exists():
            missing_act.append(name)
    if missing_act:
        findings.append(
            Finding(
                "file_integrity",
                "error",
                f"{len(missing_act)} activity sources missing in src/activities/",
                ", ".join(missing_act),
                "Create the missing .md files or remove from ACTIVITY_NAMES",
            )
        )

    # Orphan activities
    if (SRC / "activities").exists():
        files = {p.stem for p in (SRC / "activities").glob("*.md")}
        orphans = files - set(activity_names)
        if orphans:
            findings.append(
                Finding(
                    "file_integrity",
                    "warning",
                    f"{len(orphans)} orphan activity file(s) not in ACTIVITY_NAMES",
                    ", ".join(sorted(orphans)),
                    "Add to ACTIVITY_NAMES or delete the file",
                )
            )

    # Agents
    missing_ag = []
    for name in agents:
        if not (SRC / "agents" / f"{name}.md").exists():
            missing_ag.append(name)
    if missing_ag:
        findings.append(
            Finding(
                "file_integrity",
                "error",
                f"{len(missing_ag)} specialized agent sources missing in src/agents/",
                ", ".join(missing_ag),
                "Create the missing .md files or remove from SPECIALIZED_AGENTS",
            )
        )

    # Orphan agents
    if (SRC / "agents").exists():
        files = {p.stem for p in (SRC / "agents").glob("*.md")}
        # gse-orchestrator-lite is a deliberate condensed Codex-only derivative
        # (generated target, see CLAUDE.md "Files to keep in sync") — not an orphan.
        known = set(agents) | {"gse-orchestrator", "gse-orchestrator-lite"}
        orphans = files - known
        if orphans:
            findings.append(
                Finding(
                    "file_integrity",
                    "warning",
                    f"{len(orphans)} orphan agent file(s) in src/agents/",
                    ", ".join(sorted(orphans)),
                    "Add to SPECIALIZED_AGENTS or delete the file",
                )
            )

    if not findings:
        findings.append(
            Finding(
                "file_integrity",
                "info",
                f"all {len(activity_names)} activities + {len(agents)} agents + orchestrator present",
            )
        )
    return findings


# ---------------------------------------------------------------------------
# Category 3 — Plugin parity
# ---------------------------------------------------------------------------


def audit_plugin_parity() -> list:
    """Check Claude / Cursor / opencode plugin deployment has matching skill / agent / template counts."""
    findings: list = []
    consts = _extract_constants()
    n_act = len(consts["ACTIVITY_NAMES"])
    n_ag = len(consts["SPECIALIZED_AGENTS"])

    checks = [
        (
            "Claude skills count",
            len(list((PLUGIN / "skills").glob("*/SKILL.md"))) if (PLUGIN / "skills").exists() else 0,
            n_act,
        ),
        (
            "Cursor commands count",
            len(list((PLUGIN / "commands").glob("gse-*.md"))) if (PLUGIN / "commands").exists() else 0,
            n_act,
        ),
        (
            "opencode skills count",
            len(list((PLUGIN / "opencode" / "skills").glob("*/SKILL.md"))) if (PLUGIN / "opencode" / "skills").exists() else 0,
            n_act,
        ),
        (
            "opencode commands count",
            len(list((PLUGIN / "opencode" / "commands").glob("gse-*.md"))) if (PLUGIN / "opencode" / "commands").exists() else 0,
            n_act,
        ),
        (
            "Claude specialized agents count",
            len([p for p in (PLUGIN / "agents").glob("*.md") if p.stem != "gse-orchestrator"]) if (PLUGIN / "agents").exists() else 0,
            n_ag,
        ),
        (
            "opencode specialized agents count",
            len(list((PLUGIN / "opencode" / "agents").glob("*.md"))) if (PLUGIN / "opencode" / "agents").exists() else 0,
            n_ag,
        ),
    ]

    for name, actual, expected in checks:
        if actual != expected:
            findings.append(
                Finding(
                    "plugin_parity",
                    "error",
                    name,
                    f"expected {expected}, got {actual}",
                    "Regenerate plugin: cd gse-one && python3 gse_generate.py --clean --verify",
                )
            )

    if not findings:
        findings.append(
            Finding(
                "plugin_parity",
                "info",
                "plugin parity OK (Claude / Cursor / opencode all match expected counts)",
            )
        )
    return findings


# ---------------------------------------------------------------------------
# Category 4 — Cross-file references
# ---------------------------------------------------------------------------


def audit_cross_refs() -> list:
    """Check section and activity references across spec, design, activities, and agents resolve."""
    findings: list = []
    consts = _extract_constants()
    activity_names = set(consts["ACTIVITY_NAMES"])
    agent_names = set(_strip_md_ext(consts["SPECIALIZED_AGENTS"]))

    # Grep spec + design for /gse:X mentions
    for doc_path in [REPO_ROOT / "gse-one-spec.md", REPO_ROOT / "gse-one-implementation-design.md"]:
        text = _read_text(doc_path)
        mentioned = set(re.findall(r"/gse:([a-z-]+)", text))
        # Filter out known sub-options (e.g., /gse:plan --strategic)
        unknown = mentioned - activity_names
        # Also ignore any that's a prefix (like "deliver" in "/gse:deliver")
        if unknown:
            findings.append(
                Finding(
                    "cross_refs",
                    "warning",
                    f"{doc_path.name} mentions /gse:X not in ACTIVITY_NAMES",
                    ", ".join(sorted(unknown)),
                    "Either add to ACTIVITY_NAMES, or correct the reference",
                )
            )

    # Check agent references in activities
    unknown_agents = set()
    if (SRC / "activities").exists():
        for act_file in (SRC / "activities").glob("*.md"):
            text = _read_text(act_file)
            # Match patterns like "agents/X.md" or "X agent"
            for m in re.findall(r"agents/([a-z][a-z-]+)\.md", text):
                if m not in agent_names and m != "gse-orchestrator":
                    unknown_agents.add(f"{act_file.stem}.md → {m}")
    if unknown_agents:
        findings.append(
            Finding(
                "cross_refs",
                "warning",
                f"{len(unknown_agents)} activity references to unknown agents",
                ", ".join(sorted(unknown_agents)[:5]),
                "Fix the reference or add the agent to SPECIALIZED_AGENTS",
            )
        )

    if not findings:
        findings.append(
            Finding("cross_refs", "info", "cross-file references resolve correctly")
        )
    return findings


# ---------------------------------------------------------------------------
# Category 5 — Numeric consistency
# ---------------------------------------------------------------------------


def audit_numeric() -> list:
    """Scan all relevant markdown and Python files for numeric claims that
    drift from reality (commands, agents, principles, modes).

    Extended in v0.47.0 to scan gse_generate.py, activities, agents, and
    repo-level docs (previously only spec + design).
    """
    findings: list = []
    consts = _extract_constants()
    n_act = len(consts["ACTIVITY_NAMES"])
    n_ag = len(consts["SPECIALIZED_AGENTS"])
    n_principles = 16  # P1-P16
    n_modes = 3  # Micro, Lightweight, Full

    # Files to scan for numeric claims.
    # CHANGELOG.md is intentionally excluded — its entries are historical
    # records of past states, not claims about the current state. Scanning it
    # flags every commit-level change as a drift, which is wrong by design.
    files_to_scan = []
    for name in ("gse-one-spec.md", "gse-one-implementation-design.md",
                 "README.md", "CLAUDE.md"):
        p = REPO_ROOT / name
        if p.exists():
            files_to_scan.append(p)

    gen_py = GSE_ONE / "gse_generate.py"
    if gen_py.exists():
        files_to_scan.append(gen_py)

    if (SRC / "activities").exists():
        files_to_scan.extend(sorted((SRC / "activities").glob("*.md")))
    if (SRC / "agents").exists():
        files_to_scan.extend(sorted((SRC / "agents").glob("*.md")))

    # Patterns: (regex, expected value, human label)
    # - Prefix `(?:^|\s)` (whitespace or start-of-line before the digit) avoids
    #   matching section numbers like "3.10 Commands" (digit after a dot) or
    #   principle identifiers like "P10 principle" (digit after a letter).
    # - "specialized" has a negative lookahead to exclude non-agent contexts
    #   like "4 specialized templates" (Dockerfile count, not agent count).
    patterns = [
        (re.compile(
            r"(?:^|\s)(\d+)\s+specialized\b(?!\s+(?:templates?|files?|Dockerfiles?|rules?|settings?|categories?))",
            re.IGNORECASE), n_ag, "specialized"),
        # Negative lookahead skips partitive phrasing like "the other 20 commands up front".
        (re.compile(r"(?:^|\s)(\d+)\s+commands?\b(?!\s+up\s+front)", re.IGNORECASE), n_act,
         "commands"),
        # Negative lookahead skips partitive phrasing like "10 principle titles"
        # (a partition — 10 out of 16 titles — not a claim of 10 principles total).
        # Flagged as false positive class by audit v0.50 WC6 on CLAUDE.md:205.
        (re.compile(r"(?:^|\s)(\d+)\s+principles?\b(?!\s+(?:titles?|IDs?|names?|headers?|bullets?|entries?|of\s+\d+))", re.IGNORECASE),
         n_principles, "principles"),
    ]

    # Scan each file; aggregate by (file, pattern, claimed_value) to list
    # all line numbers
    for f in files_to_scan:
        text = _read_text(f)
        try:
            rel = f.relative_to(REPO_ROOT)
        except ValueError:
            rel = f
        lines = text.split("\n")
        for pattern, expected, what in patterns:
            # Key: claimed value; Value: (severity, line_numbers)
            # severity is "info" for ±1 drift (acceptable — often includes/excludes orchestrator),
            # "warning" for ≥2 drift (likely a real stale claim)
            claims_by_value: dict = {}
            for i, line in enumerate(lines, 1):
                for m in pattern.finditer(line):
                    claimed = int(m.group(1))
                    diff = abs(claimed - expected)
                    if diff == 0:
                        continue
                    severity = "info" if diff == 1 else "warning"
                    claims_by_value.setdefault((claimed, severity), []).append(i)
            for (claimed, severity), line_nums in claims_by_value.items():
                lines_summary = (
                    ", ".join(str(n) for n in line_nums[:6])
                    + (" ..." if len(line_nums) > 6 else "")
                )
                if severity == "info":
                    title = f"{rel.name} claims '{claimed} {what}' — expected {expected} (±1 drift, often includes/excludes orchestrator)"
                else:
                    title = f"{rel.name} claims '{claimed} {what}' — actual is {expected}"
                findings.append(
                    Finding(
                        "numeric",
                        severity,
                        title,
                        f"{len(line_nums)} occurrence(s) at lines: {lines_summary}",
                        f"Update to '{expected} {what}'" if severity == "warning" else "Verify: ±1 drift may be intentional (e.g., specialized vs total agent count)",
                        location=str(rel),
                        file=str(rel),
                    )
                )

    if not findings:
        findings.append(
            Finding(
                "numeric",
                "info",
                f"numeric claims consistent across {len(files_to_scan)} files "
                f"({n_act} commands, {n_ag} specialized agents, "
                f"{n_principles} principles)",
            )
        )
    return findings


# ---------------------------------------------------------------------------
# Category 6 — Link integrity
# ---------------------------------------------------------------------------


def audit_links() -> list:
    """Check internal documentation link targets resolve (relative paths, anchors)."""
    findings: list = []
    broken = []

    # Scan .md files under repo for gse-one/ paths
    md_files = []
    for base in [REPO_ROOT, GSE_ONE]:
        if base.exists():
            md_files.extend(base.rglob("*.md"))

    # De-duplicate and exclude _LOCAL/, plugin/ regenerated dirs
    seen = set()
    unique_md = []
    for f in md_files:
        if "_LOCAL" in f.parts or "_ARCHIVED" in f.parts:
            continue
        # Worktree copies duplicate root-level findings — skip them
        if "worktrees" in f.parts:
            continue
        if f in seen:
            continue
        seen.add(f)
        unique_md.append(f)

    for f in unique_md:
        # CHANGELOG.md is intentionally excluded — its entries are historical
        # records of past release states (Keep-a-Changelog convention), NOT
        # claims about the current repo state. A reference to a removed file
        # inside a past release block is correct historical narrative, not a
        # broken link. (False positive class flagged by audit v0.50 WC7.)
        if f.name == "CHANGELOG.md":
            continue
        text = _read_text(f)
        # Match `gse-one/...` paths (simple heuristic)
        for m in re.finditer(r"`(gse-one/[a-zA-Z0-9_./-]+)`", text):
            path = m.group(1)
            # Skip placeholder/convention paths, not real link targets
            # (e.g. `gse-one/...`, `gse-one/src/X/...` in CLAUDE.md conventions)
            if "..." in path or "/X/" in path or path.endswith("/X"):
                continue
            target = REPO_ROOT / path
            if not target.exists():
                broken.append(f"{f.relative_to(REPO_ROOT)} → {path}")

    if broken:
        findings.append(
            Finding(
                "links",
                "warning",
                f"{len(broken)} broken documentation link(s)",
                "; ".join(broken[:5]) + ("..." if len(broken) > 5 else ""),
                "Fix the path or remove the reference",
            )
        )
    else:
        findings.append(
            Finding("links", "info", "all gse-one/ documentation links resolve")
        )
    return findings


# ---------------------------------------------------------------------------
# Category 7 — Git hygiene
# ---------------------------------------------------------------------------


def audit_git() -> list:
    """Check git working tree state relative to the main branch."""
    findings: list = []
    try:
        r = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if r.returncode != 0:
            return [Finding("git", "info", "not a git repository or git not available")]
        lines = [line for line in r.stdout.splitlines() if line.strip()]
        if not lines:
            findings.append(Finding("git", "info", "working tree clean"))
        else:
            plugin_dirty = [l for l in lines if "gse-one/plugin/" in l]
            if plugin_dirty:
                findings.append(
                    Finding(
                        "git",
                        "warning",
                        f"{len(plugin_dirty)} uncommitted plugin/ file(s) — should be regenerated and committed",
                        "\n".join(plugin_dirty[:5]),
                        "Run `python3 gse_generate.py --clean --verify` and commit",
                    )
                )
            else:
                findings.append(
                    Finding(
                        "git",
                        "info",
                        f"{len(lines)} uncommitted source file(s) (plugin/ is clean)",
                    )
                )
    except FileNotFoundError:
        findings.append(Finding("git", "info", "git not available"))
    except subprocess.TimeoutExpired:
        findings.append(Finding("git", "warning", "git status timed out"))
    return findings


# ---------------------------------------------------------------------------
# Category 8 — Python quality
# ---------------------------------------------------------------------------


def audit_python() -> list:
    """Check Python syntax and @gse-tool headers on plugin/tools/*.py and maintainer scripts."""
    findings: list = []
    py_files = []
    for base in [GSE_ONE, REPO_ROOT / ".claude"]:
        if base.exists():
            py_files.extend(base.rglob("*.py"))

    # Skip __pycache__ and venvs
    py_files = [
        f
        for f in py_files
        if "__pycache__" not in f.parts and ".venv" not in f.parts
    ]

    syntax_errors = []
    for f in py_files:
        try:
            ast.parse(_read_text(f))
        except SyntaxError as e:
            syntax_errors.append(f"{f.relative_to(REPO_ROOT)}: {e}")
    if syntax_errors:
        findings.append(
            Finding(
                "python",
                "error",
                f"{len(syntax_errors)} Python file(s) with syntax errors",
                "\n".join(syntax_errors[:3]),
                "Fix the syntax errors",
            )
        )

    # Check @gse-tool header on plugin/tools/*.py
    tools_dir = PLUGIN / "tools"
    missing_header = []
    if tools_dir.exists():
        for f in tools_dir.glob("*.py"):
            if f.name.startswith("__"):
                continue
            text = _read_text(f)
            lines = text.split("\n", 3)
            header_present = any("# @gse-tool" in l for l in lines[:3])
            if not header_present:
                missing_header.append(f.name)
    if missing_header:
        findings.append(
            Finding(
                "python",
                "warning",
                f"{len(missing_header)} tool(s) missing @gse-tool header",
                ", ".join(missing_header),
                "Add `# @gse-tool <name> <version>` on line 2 of the file",
            )
        )

    if not findings:
        findings.append(
            Finding(
                "python",
                "info",
                f"{len(py_files)} Python files: syntax OK, headers present",
            )
        )
    return findings


# ---------------------------------------------------------------------------
# Category 9 — Template schema
# ---------------------------------------------------------------------------


def audit_templates() -> list:
    """Check template YAML schemas validate (requires optional PyYAML — skipped gracefully if absent)."""
    findings: list = []
    templates_dir = SRC / "templates"
    if not templates_dir.exists():
        return [Finding("templates", "info", "no src/templates/ directory")]

    # JSON templates: parse
    json_errors = []
    for f in templates_dir.rglob("*.json"):
        try:
            json.loads(_read_text(f))
        except json.JSONDecodeError as e:
            json_errors.append(f"{f.relative_to(templates_dir)}: {e}")
    if json_errors:
        findings.append(
            Finding(
                "templates",
                "error",
                f"{len(json_errors)} JSON template(s) invalid",
                "\n".join(json_errors),
                "Fix the JSON syntax",
            )
        )

    # YAML templates
    if _HAS_YAML:
        yaml_errors = []
        for f in templates_dir.rglob("*.yaml"):
            try:
                yaml.safe_load(_read_text(f))
            except yaml.YAMLError as e:  # type: ignore[attr-defined]
                yaml_errors.append(f"{f.relative_to(templates_dir)}: {str(e)[:100]}")
        if yaml_errors:
            findings.append(
                Finding(
                    "templates",
                    "error",
                    f"{len(yaml_errors)} YAML template(s) invalid",
                    "\n".join(yaml_errors),
                    "Fix the YAML syntax",
                )
            )
        else:
            yaml_count = len(list(templates_dir.rglob("*.yaml")))
            if yaml_count:
                findings.append(
                    Finding(
                        "templates",
                        "info",
                        f"{yaml_count} YAML template(s) parse correctly (PyYAML available)",
                    )
                )
    else:
        yaml_count = len(list(templates_dir.rglob("*.yaml")))
        if yaml_count:
            findings.append(
                Finding(
                    "templates",
                    "info",
                    f"{yaml_count} YAML template(s) not validated (PyYAML not installed)",
                    "Install with: pip install pyyaml",
                    "Optional dependency for deeper YAML validation",
                )
            )

    # Dockerfile.* have ARG SOURCE_COMMIT
    missing_arg = []
    for f in templates_dir.glob("Dockerfile.*"):
        text = _read_text(f)
        if "ARG SOURCE_COMMIT" not in text:
            missing_arg.append(f.name)
    if missing_arg:
        findings.append(
            Finding(
                "templates",
                "warning",
                f"{len(missing_arg)} Dockerfile template(s) missing ARG SOURCE_COMMIT",
                ", ".join(missing_arg),
                "Add `ARG SOURCE_COMMIT=unknown` after FROM (see references/hetzner-infrastructure.md §7)",
            )
        )

    # Checkpoint schema round-trip coherence (v0.66.1, backlog R2 — recovery-
    # critical). The authoritative template checkpoint.yaml must keep its
    # fields, and the distinctive structured fields must stay referenced by
    # BOTH the writer (pause.md) and the reader (resume.md); same for the
    # pause-state pair in status.yaml. Generic tokens (timestamp/user/note)
    # are template-presence-checked only (too common for reference checks).
    # Placement rationale (CLAUDE.md Meta-3): prose/template coherence lives
    # in this engine — not in a dedicated unittest file per property.
    checkpoint = templates_dir / "checkpoint.yaml"
    pause_md = SRC / "activities" / "pause.md"
    resume_md = SRC / "activities" / "resume.md"
    status_tpl = templates_dir / "status.yaml"
    if checkpoint.exists() and pause_md.exists() and resume_md.exists():
        ckpt_text = _read_text(checkpoint)
        pause_text = _read_text(pause_md)
        resume_text = _read_text(resume_md)
        status_text = _read_text(status_tpl) if status_tpl.exists() else ""
        drift = []
        for field in ("timestamp", "user", "last_task", "note",
                      "status_snapshot", "backlog_sprint_snapshot",
                      "git_state"):
            if f"{field}:" not in ckpt_text:
                drift.append(
                    f"checkpoint.yaml lost authoritative field `{field}`"
                )
        for field in ("status_snapshot", "backlog_sprint_snapshot",
                      "git_state", "last_task"):
            for label, text in (("pause.md", pause_text),
                                ("resume.md", resume_text)):
                if field not in text:
                    drift.append(
                        f"`{field}` (checkpoint.yaml) not referenced by {label}"
                    )
        for field in ("session_paused", "pause_checkpoint"):
            if f"{field}:" not in status_text:
                drift.append(
                    f"status.yaml template lost pause-state field `{field}`"
                )
            for label, text in (("pause.md", pause_text),
                                ("resume.md", resume_text)):
                if field not in text:
                    drift.append(
                        f"`{field}` (status.yaml) not referenced by {label}"
                    )
        if drift:
            findings.append(
                Finding(
                    "templates",
                    "warning",
                    f"{len(drift)} checkpoint schema coherence issue(s) "
                    "(pause/resume round-trip)",
                    "\n".join(drift),
                    "Realign src/templates/checkpoint.yaml with pause.md "
                    "(writer) and resume.md (reader)",
                    file="gse-one/src/templates/checkpoint.yaml",
                )
            )

    if not findings or all(f.severity == "info" for f in findings):
        findings.append(
            Finding("templates", "info", "template schemas OK"),
        )
    return findings


# ---------------------------------------------------------------------------
# Category 10 — TODO/FIXME scan
# ---------------------------------------------------------------------------


def audit_todos() -> list:
    """Scan for TODO / FIXME / XXX / HACK markers across the corpus (excluding CHANGELOG historical narrative)."""
    findings: list = []
    hits: list = []
    pattern = re.compile(r"\b(TODO|FIXME|XXX|HACK)\b")

    scan_roots = [REPO_ROOT, GSE_ONE]
    seen = set()
    for base in scan_roots:
        for ext in ("*.md", "*.py", "*.yaml"):
            for f in base.rglob(ext):
                if "_LOCAL" in f.parts or "_ARCHIVED" in f.parts:
                    continue
                if "__pycache__" in f.parts or ".venv" in f.parts:
                    continue
                if f in seen:
                    continue
                seen.add(f)
                text = _read_text(f)
                for i, line in enumerate(text.split("\n"), start=1):
                    if pattern.search(line):
                        hits.append(f"{f.relative_to(REPO_ROOT)}:{i}: {line.strip()[:80]}")

    if hits:
        findings.append(
            Finding(
                "todos",
                "info",
                f"{len(hits)} TODO/FIXME/XXX/HACK occurrence(s) found",
                "\n".join(hits[:10]) + ("\n..." if len(hits) > 10 else ""),
                "Review and resolve when possible",
            )
        )
    else:
        findings.append(Finding("todos", "info", "no TODO/FIXME/XXX/HACK markers"))
    return findings


# ---------------------------------------------------------------------------
# Category 11 — Test coverage (structural heuristic)
# ---------------------------------------------------------------------------


def audit_test_coverage() -> list:
    """Check deploy.py test coverage — public functions in deploy.py should have matching tests in test_deploy.py."""
    findings: list = []
    deploy_py = PLUGIN / "tools" / "deploy.py"
    test_deploy = REPO_ROOT / "gse-one" / "tests" / "test_deploy.py"

    if not deploy_py.exists() or not test_deploy.exists():
        return [Finding("test_coverage", "info", "deploy.py or test_deploy.py missing (skip)")]

    # Extract public functions from deploy.py
    try:
        tree = ast.parse(_read_text(deploy_py))
    except SyntaxError:
        return [Finding("test_coverage", "warning", "deploy.py has syntax errors, skip coverage")]

    public_funcs = [
        node.name
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and not node.name.startswith("_")
    ]

    test_text = _read_text(test_deploy)

    uncovered = []
    for fn in public_funcs:
        # Heuristic: either function name or TestClassName(Tests) mentions fn
        if fn in test_text or fn.replace("_", "") in test_text.replace("_", ""):
            continue
        uncovered.append(fn)

    if uncovered:
        findings.append(
            Finding(
                "test_coverage",
                "info",  # coverage observation, not a defect (audit v0.74.0 LOT 8)
                f"{len(uncovered)}/{len(public_funcs)} public function(s) in deploy.py without matching test",
                ", ".join(uncovered),
                "Add tests or document why no test is needed (e.g., infra-dependent)",
            )
        )
    else:
        findings.append(
            Finding(
                "test_coverage",
                "info",
                f"all {len(public_funcs)} public functions in deploy.py have a matching test heuristic",
            )
        )
    return findings


# ---------------------------------------------------------------------------
# Category 12 — Last-verified freshness
# ---------------------------------------------------------------------------


def audit_freshness() -> list:
    """Check 'Last verified: YYYY-MM-DD' markers against a 180-day freshness budget (references/ volatile data).

    Both written forms count: with and without the colon after "verified".
    Each file is read once. The generated copies under gse-one/plugin/ are
    skipped — their source carries the marker — except gse-one/plugin/tools/,
    which is maintained by hand.
    """
    findings: list = []
    pattern = re.compile(r"last\s+verified:?\s+(\d{4}-\d{2}-\d{2})", re.IGNORECASE)
    today = datetime.now(timezone.utc).date()
    stale_days = 180
    hits = []

    files = sorted({f for ext in ("*.md", "*.py") for f in REPO_ROOT.rglob(ext)})
    for f in files:
        if "_LOCAL" in f.parts or "_ARCHIVED" in f.parts:
            continue
        rel = f.relative_to(REPO_ROOT)
        if rel.parts[:2] == ("gse-one", "plugin") and rel.parts[2:3] != ("tools",):
            continue
        text = _read_text(f)
        for m in pattern.finditer(text):
            try:
                date_str = m.group(1)
                verified = datetime.strptime(date_str, "%Y-%m-%d").date()
                age = (today - verified).days
                hits.append(
                    {
                        "file": rel,
                        "date": date_str,
                        "age": age,
                    }
                )
            except ValueError:
                continue

    stale = [h for h in hits if h["age"] > stale_days]
    if stale:
        findings.append(
            Finding(
                "freshness",
                "warning",
                f"{len(stale)} 'last verified' marker(s) older than {stale_days} days",
                "; ".join(f"{h['file']}: {h['date']} ({h['age']}d ago)" for h in stale[:5]),
                "Re-verify the referenced content and update the date",
            )
        )
    elif hits:
        findings.append(
            Finding(
                "freshness",
                "info",
                f"{len(hits)} 'last verified' marker(s), all recent (< {stale_days} days)",
            )
        )
    else:
        findings.append(
            Finding("freshness", "info", "no 'last verified' markers found")
        )
    return findings


# ---------------------------------------------------------------------------
# Categories 13-17 — Distribution hygiene (plugin as distributed product)
# These checks treat gse-one/plugin/ as a finished product with stricter
# invariants than the source tree (no French residuals, no secrets, no
# maintainer leaks, no debug residue, intact runtime-path references).
# ---------------------------------------------------------------------------


_PLUGIN_TEXT_EXTS = (".md", ".mdc", ".py", ".ts", ".json", ".yaml", ".yml")


def _iter_plugin_files(exts: tuple = _PLUGIN_TEXT_EXTS):
    for f in PLUGIN.rglob("*"):
        if not f.is_file() or f.suffix not in exts:
            continue
        if "__pycache__" in f.parts or ".venv" in f.parts:
            continue
        yield f


def audit_plugin_language() -> list:
    """Detect residual non-English prose in the distributed plugin.

    Rule: all content under gse-one/plugin/ must be English, except zones
    explicitly marked with `<!-- multilingual by design: <reason> -->`
    and language-selection UI labels (Français, Español, 日本語, etc.).

    Exclusion-zone semantics:
      - Opened by  `<!-- multilingual by design: <reason> -->`
      - Closed by  `<!-- /multilingual by design -->`  (explicit)
                   OR by the next markdown header (`### `, `## `, `# ` …)
                   (implicit; useful when the zone is an entire subsection).
    """
    findings: list = []
    accent_re = re.compile(r"[àâäçéèêëîïôöùûüÿœæÀÂÄÇÉÈÊËÎÏÔÖÙÛÜŸŒÆ]")
    marker_start_re = re.compile(
        r"<!--\s*multilingual by design", re.IGNORECASE
    )
    marker_end_re = re.compile(
        r"<!--\s*/\s*multilingual by design", re.IGNORECASE
    )
    header_re = re.compile(r"^#{1,6}\s")
    label_re = re.compile(
        r'label:\s*"(Français|Español|日本語|Deutsch|English)"'
    )
    prompt_re = re.compile(
        r"(Quelle langue|¿Qué idioma|どの言語|Welche Sprache)"
    )
    hits: list = []
    for f in _iter_plugin_files():
        text = _read_text(f)
        in_exclusion = False
        for i, line in enumerate(text.split("\n"), start=1):
            # Start has priority over end: a start-marker line may contain a
            # textual mention of the end-marker (documentation of the protocol).
            if marker_start_re.search(line):
                in_exclusion = True
                continue
            if marker_end_re.search(line):
                in_exclusion = False
                continue
            if header_re.match(line) and in_exclusion:
                in_exclusion = False
                # fall through — the header line itself is still audited
            if label_re.search(line) or prompt_re.search(line):
                continue
            if in_exclusion:
                continue
            if accent_re.search(line):
                hits.append(
                    f"{f.relative_to(REPO_ROOT)}:{i}: {line.strip()[:100]}"
                )

    if hits:
        findings.append(
            Finding(
                "plugin_language",
                "error",
                f"{len(hits)} residual non-English character(s) in distributed plugin",
                "\n".join(hits[:15]) + ("\n..." if len(hits) > 15 else ""),
                "Translate to English or protect the block with "
                "`<!-- multilingual by design: <reason> -->`",
            )
        )
    else:
        findings.append(
            Finding(
                "plugin_language",
                "info",
                "plugin/ is English-monolingual (excluded zones respected)",
            )
        )
    return findings


def audit_plugin_secrets() -> list:
    """Scan plugin/ for patterns that look like leaked secrets or credentials.

    Allow-lists:
      - Explicit placeholders: placeholder, example, dummy, fake, YOUR_, <tag>
      - Example strings: abc<digits>, test<digits>, live-abc<...>, sample-,
        changeme, xyz<digits>
      - Path-level: plugin/agents/security-auditor.md and its opencode
        mirror document secret detection patterns by role — their
        example strings are content, not leaks.
    """
    findings: list = []
    patterns = [
        (
            r"-----BEGIN\s+(RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----",
            "PEM private key",
        ),
        (r"\bsk-[a-zA-Z0-9]{20,}", "OpenAI-style API key"),
        (r"\bghp_[a-zA-Z0-9]{36}\b", "GitHub personal access token"),
        (r"\bxox[baprs]-[0-9]{10,}-", "Slack token"),
        (r"\bAKIA[0-9A-Z]{16}\b", "AWS access key ID"),
        (r"\bAIza[0-9A-Za-z\-_]{35}\b", "Google API key"),
        (r"\bBearer\s+[A-Za-z0-9._\-]{30,}", "Bearer token"),
        (
            r'(?i)\b(api_key|apikey|secret_key|auth_token|password)\s*[:=]\s*["\']([^"\']{16,})["\']',
            "assigned secret",
        ),
    ]
    placeholder_re = re.compile(
        r"(?i)(placeholder|example|dummy|fake|your[-_]|YOUR_|<[a-z]+>|"
        r"\babc[0-9a-z]+\b|\btest[0-9a-z]+\b|\bxyz[0-9a-z]*\b|"
        r"\blive[-_]abc|\bsample[-_]|changeme)"
    )
    path_allowlist = {
        "gse-one/plugin/agents/security-auditor.md",
        "gse-one/plugin/opencode/agents/security-auditor.md",
    }
    hits: list = []
    for f in _iter_plugin_files():
        rel = str(f.relative_to(REPO_ROOT))
        if rel in path_allowlist:
            continue
        text = _read_text(f)
        for i, line in enumerate(text.split("\n"), start=1):
            if placeholder_re.search(line):
                continue
            for pat, label in patterns:
                if re.search(pat, line):
                    hits.append(
                        f"{rel}:{i}: [{label}] {line.strip()[:80]}"
                    )
                    break

    for ext in (".env", ".pem", ".key", ".pfx", ".p12"):
        for f in PLUGIN.rglob(f"*{ext}"):
            hits.append(
                f"{f.relative_to(REPO_ROOT)}: forbidden file extension '{ext}'"
            )

    if hits:
        findings.append(
            Finding(
                "plugin_secrets",
                "error",
                f"{len(hits)} potential secret/credential leak(s) in plugin/",
                "\n".join(hits[:10]) + ("\n..." if len(hits) > 10 else ""),
                "Remove the secret or replace with an explicit placeholder "
                "(e.g., 'your-api-key-here')",
            )
        )
    else:
        findings.append(
            Finding(
                "plugin_secrets",
                "info",
                "no secret/credential patterns detected in plugin/",
            )
        )
    return findings


def audit_plugin_personal() -> list:
    """Scan plugin/ for maintainer-specific personal information leaks.

    Allow-list: standard Linux service-user home paths (deploy, root,
    ubuntu, admin, www-data, app, user, ec2-user, debian, pi, git,
    docker, jenkins, postgres, mysql) do NOT count as personal leaks —
    they are generic infrastructure conventions.
    """
    findings: list = []
    service_users = (
        "deploy|root|ubuntu|admin|www-data|app|user|ec2-user|debian|"
        "pi|git|docker|jenkins|postgres|mysql|redis|nginx|apache"
    )
    patterns = [
        (r"/Users/[a-z][a-z0-9._\-]*", "macOS personal path"),
        (
            rf"/home/(?!({service_users})\b)[a-z][a-z0-9._\-]*",
            "Linux personal path (non-service user)",
        ),
        (r"/Volumes/[A-Z][A-Za-z0-9_\-]*", "macOS volume path"),
        (r"\bnicolas\.guelfi\b", "maintainer email local-part"),
        (r"\bmessir\s+Dropbox\b", "Dropbox workspace hint"),
        (r"\bDropbox-[a-z0-9._\-]+\b", "Dropbox-account path"),
        (
            r"\b[a-zA-Z0-9._%+\-]+@(laposte\.net|uni\.lu)\b",
            "maintainer personal email",
        ),
    ]
    hits: list = []
    for f in _iter_plugin_files():
        text = _read_text(f)
        for i, line in enumerate(text.split("\n"), start=1):
            for pat, label in patterns:
                if re.search(pat, line):
                    hits.append(
                        f"{f.relative_to(REPO_ROOT)}:{i}: [{label}] "
                        f"{line.strip()[:80]}"
                    )
                    break

    if hits:
        findings.append(
            Finding(
                "plugin_personal",
                "error",
                f"{len(hits)} maintainer-identity leak(s) in plugin/",
                "\n".join(hits[:10]) + ("\n..." if len(hits) > 10 else ""),
                "Replace with generic placeholders: <user>, <project>, "
                "/path/to/...",
            )
        )
    else:
        findings.append(
            Finding(
                "plugin_personal",
                "info",
                "no maintainer-personal paths/identities in plugin/",
            )
        )
    return findings


def audit_plugin_debug() -> list:
    """Scan plugin/ for debug residue (prints, dead branches, commented-out code)."""
    findings: list = []
    cli_tools = {"dashboard.py", "deploy.py", "project-audit.py", "counters.py",
                 "evidence.py"}
    hits: list = []

    for f in PLUGIN.rglob("*.py"):
        if "__pycache__" in f.parts:
            continue
        is_cli_tool = f.name in cli_tools and f.parent.name == "tools"
        text = _read_text(f)
        for i, line in enumerate(text.split("\n"), start=1):
            stripped = line.strip()
            # `print(json.dumps(...))` is a tool stdout contract, not debug residue.
            if (not is_cli_tool and re.match(r"(print|pprint)\s*\(", stripped)
                    and not re.match(r"print\s*\(\s*json\.dumps", stripped)):
                hits.append(
                    f"{f.relative_to(REPO_ROOT)}:{i}: debug print — "
                    f"{stripped[:80]}"
                )
            if re.match(
                r'if\s+(False|0|__name__\s*==\s*["\']debug["\'])\s*:', stripped
            ):
                hits.append(
                    f"{f.relative_to(REPO_ROOT)}:{i}: dead branch — "
                    f"{stripped[:80]}"
                )

    for f in PLUGIN.rglob("*.ts"):
        text = _read_text(f)
        for i, line in enumerate(text.split("\n"), start=1):
            if re.search(r"\bconsole\.(log|debug|info)\s*\(", line):
                hits.append(
                    f"{f.relative_to(REPO_ROOT)}:{i}: console.log — "
                    f"{line.strip()[:80]}"
                )

    code_comment_re = re.compile(r"^\s*(#|//)\s+.*[=(){};]")
    for f in list(PLUGIN.rglob("*.py")) + list(PLUGIN.rglob("*.ts")):
        if "__pycache__" in f.parts:
            continue
        text = _read_text(f)
        lines = text.split("\n")
        run = 0
        start = 0
        for i, line in enumerate(lines, start=1):
            if code_comment_re.match(line):
                if run == 0:
                    start = i
                run += 1
            else:
                if run >= 4:
                    hits.append(
                        f"{f.relative_to(REPO_ROOT)}:{start}: "
                        f"commented-out code block ({run} lines)"
                    )
                run = 0
        if run >= 4:
            hits.append(
                f"{f.relative_to(REPO_ROOT)}:{start}: "
                f"commented-out code block ({run} lines)"
            )

    if hits:
        findings.append(
            Finding(
                "plugin_debug",
                "warning",
                f"{len(hits)} debug residue occurrence(s) in plugin/",
                "\n".join(hits[:15]) + ("\n..." if len(hits) > 15 else ""),
                "Remove debug prints / dead branches / commented-out code. "
                "CLI tools (dashboard.py, deploy.py, project-audit.py) are "
                "allow-listed for print().",
            )
        )
    else:
        findings.append(
            Finding("plugin_debug", "info", "no debug residue in plugin/")
        )
    return findings


def audit_plugin_runtime_paths() -> list:
    """Verify that every `$(cat ~/.gse-one)/<subpath>` in plugin/ points to a
    subpath distributed by install.py in at least one install mode.
    """
    findings: list = []
    allowed_subpaths = {
        "tools",
        "templates",
        "references",
        "VERSION",
        "skills",
        "commands",
        "agents",
        "rules",
        "hooks",
        "opencode",
    }
    ref_re = re.compile(r"\$\(cat\s+~/\.gse-one\)/([A-Za-z0-9_\-]+)")
    hits_unknown: list = []
    seen_paths: dict = {}
    for f in _iter_plugin_files((".md", ".mdc", ".py", ".ts")):
        text = _read_text(f)
        for i, line in enumerate(text.split("\n"), start=1):
            for m in ref_re.finditer(line):
                top = m.group(1)
                seen_paths[top] = seen_paths.get(top, 0) + 1
                if top not in allowed_subpaths:
                    hits_unknown.append(
                        f"{f.relative_to(REPO_ROOT)}:{i}: "
                        f"unknown subpath '{top}' — {line.strip()[:80]}"
                    )

    if hits_unknown:
        findings.append(
            Finding(
                "plugin_runtime_paths",
                "error",
                f"{len(hits_unknown)} runtime path reference(s) to unknown subpath(s)",
                "\n".join(hits_unknown[:10])
                + ("\n..." if len(hits_unknown) > 10 else ""),
                f"Either add the subpath to install.py distribution or fix "
                f"the reference. Allowed roots: {sorted(allowed_subpaths)}",
            )
        )
    else:
        findings.append(
            Finding(
                "plugin_runtime_paths",
                "info",
                f"all $(cat ~/.gse-one)/X references valid "
                f"({len(seen_paths)} distinct roots used)",
            )
        )
    return findings


# ---------------------------------------------------------------------------
# Agent activation coherence (issue #18 — "Activated by" <-> command call sites)
# ---------------------------------------------------------------------------

# Agents NOT checked against "/gse:<cmd>" call sites, on purpose:
# - gse-orchestrator / gse-orchestrator-lite: the default session agent, never
#   spawned by an activity;
# - coach: invoked by the orchestrator at documented moments (its Activated by
#   line names the orchestrator, not commands);
# - guardrail-enforcer: cross-cutting rule reference (Compliance archetype),
#   never spawned at runtime.
AGENT_ACTIVATION_EXCLUDED = frozenset({
    "gse-orchestrator", "gse-orchestrator-lite", "coach", "guardrail-enforcer",
})

# Call-context keywords: a bare mention of the agent name on a line counts as a
# call only when the same line also carries one of these.
_AGENT_CALL_KEYWORDS = re.compile(
    r"sub-?agent|adopt this role|\bspawn|\binvoke|perspective:", re.IGNORECASE,
)


def _agent_call_lines(text: str, name: str) -> list:
    """Return the 1-based line numbers of `text` where agent `name` is really
    called. Matcher (line-based — the corpus writes one paragraph per line):
      1. the runtime/plugin path of the agent file, `.../agents/<name>.md`,
         except the maintainer-source form `src/agents/<name>.md` (a citation
         of the source tree, e.g. an output-format pointer, is not a call); or
      2. the name as a whole token — not preceded/followed by a word char or
         '-' (so "architecture"/"architectural" never match "architect"), and
         not a path segment —
         either directly followed by "agent"/"sub-agent" ("(architect agent)",
         "`ux-advocate` sub-agent"), or on a line carrying a call keyword
         (sub-agent, adopt this role, spawn, invoke, perspective:).
    A bare mention in prose ("zero devil-advocate escalation") is not a call."""
    esc = re.escape(name)
    path_re = re.compile(r"(?<!src/)agents/" + esc + r"\.md")
    # Whole token, and not a path segment ("/architect", "architect.md" are
    # left to rule 1, so a src/agents/ citation never sneaks in via rule 2).
    tok = r"(?<![\w/-])" + esc + r"(?![\w-]|\.md)"
    token_re = re.compile(tok)
    direct_re = re.compile(tok + r"[`*]*\s+(?:sub-?)?agent\b", re.IGNORECASE)
    hits = []
    for i, line in enumerate(text.splitlines(), 1):
        if path_re.search(line) or direct_re.search(line):
            hits.append(i)
        elif token_re.search(line) and _AGENT_CALL_KEYWORDS.search(line):
            hits.append(i)
    return hits


def audit_agent_activation(src: Optional[Path] = None) -> list:
    """Agent activation coherence (issue #18, item 2):
    (1) forward — every `/gse:<cmd>` on a specialised agent's `**Activated by:**`
        line must name an activity whose file really calls the agent (error);
    (2) reverse — every activity that really calls an agent must be listed on
        that agent's Activated by line (warning: the call site is authoritative,
        the Activated by line is documentation that lags);
    (3) the orchestrator's review row "(N agents)" must equal the number of
        distinct specialised agents really called in activities/review.md
        (the 6 parallel perspectives of Step 2 + the devil-advocate of Step 3,
        derived with the same matcher, so a rename/addition is caught) (error)."""
    src = src or SRC
    agents_dir = src / "agents"
    acts_dir = src / "activities"
    findings = []
    if not agents_dir.is_dir() or not acts_dir.is_dir():
        return findings
    activities = {p.stem: _read_text(p) for p in sorted(acts_dir.glob("*.md"))}
    agents = sorted(p.stem for p in agents_dir.glob("*.md")
                    if p.stem not in AGENT_ACTIVATION_EXCLUDED)

    def rel(p: Path) -> str:
        return _rel_or_abs(p)

    for name in agents:
        apath = agents_dir / f"{name}.md"
        m = re.search(r"^\*\*Activated by:\*\*(.*)$", _read_text(apath), re.MULTILINE)
        listed = list(dict.fromkeys(re.findall(r"/gse:([a-z][a-z0-9-]*)", m.group(1)))) if m else []
        if not listed:
            findings.append(Finding(
                "agent_activation", "warning",
                f"agent {name} has no /gse:<cmd> on its Activated by line",
                "A specialised agent must name the commands that spawn it.",
                "List the commands, or add the agent to AGENT_ACTIVATION_EXCLUDED with a reason.",
                location=rel(apath), file=rel(apath),
            ))
        for cmd in listed:
            act = acts_dir / f"{cmd}.md"
            if cmd not in activities:
                findings.append(Finding(
                    "agent_activation", "error",
                    f"agent {name} lists /gse:{cmd} but {act.name} does not exist",
                    f"Activated by line of {name}.md names an unknown command.",
                    "Fix the Activated by line.",
                    location=rel(apath), file=rel(apath),
                ))
            elif not _agent_call_lines(activities[cmd], name):
                findings.append(Finding(
                    "agent_activation", "error",
                    f"/gse:{cmd} is listed as activating {name} but does not call it",
                    f"{name}.md Activated by names /gse:{cmd}, yet {act.name} has no call "
                    f"(agents/{name}.md path, or `{name}` in a sub-agent/spawn/adopt-this-role context).",
                    f"Add the call site in {act.name}, or drop /gse:{cmd} from the Activated by line.",
                    location=rel(act), file=rel(act),
                ))
        for cmd, text in activities.items():
            if cmd in listed:
                continue
            lines = _agent_call_lines(text, name)
            if lines:
                act = acts_dir / f"{cmd}.md"
                findings.append(Finding(
                    "agent_activation", "warning",
                    f"/gse:{cmd} calls {name} but is not on its Activated by line",
                    f"{act.name} line(s) {', '.join(map(str, lines[:5]))} call {name}; "
                    f"{name}.md Activated by does not list /gse:{cmd}.",
                    f"Add /gse:{cmd} to the Activated by line of {name}.md.",
                    location=f"{rel(act)}:{lines[0]}", file=rel(apath),
                ))

    # (3) Review perspective count.
    orch = agents_dir / "gse-orchestrator.md"
    review = activities.get("review")
    if orch.exists() and review is not None:
        m = re.search(r"`review`[^\n]*?\((\d+)\s+(?:agents|perspectives)\)", _read_text(orch))
        if not m:
            findings.append(Finding(
                "agent_activation", "warning",
                "orchestrator review row announces no agent count",
                "Expected a `review` row with '(N agents)' in gse-orchestrator.md.",
                location=rel(orch), file=rel(orch),
            ))
        else:
            announced = int(m.group(1))
            spawned = sorted(n for n in agents if _agent_call_lines(review, n))
            if announced != len(spawned):
                findings.append(Finding(
                    "agent_activation", "error",
                    f"orchestrator announces {announced} review agents, review.md calls {len(spawned)}",
                    f"Agents called in review.md: {', '.join(spawned) or 'none'}.",
                    "Align the '(N agents)' count in gse-orchestrator.md with review.md.",
                    location=rel(orch), file=rel(orch),
                ))

    if not findings:
        findings.append(Finding(
            "agent_activation", "info",
            "agent Activated by lines match command call sites",
            f"{len(agents)} specialised agents checked both ways; review agent count consistent.",
        ))
    return findings


# ---------------------------------------------------------------------------
# Aggregator
# ---------------------------------------------------------------------------


def _rel_or_abs(p: Path) -> str:
    try:
        return str(p.relative_to(REPO_ROOT))
    except ValueError:
        return str(p)


def audit_layout() -> list:
    """Audit-directory organization hygiene: _LOCAL/audit/ must contain only
    the canonical artifacts — audit.json (working registry, in-place lifecycle),
    backlog.json (durable work registry, never archived/relocated), and
    archive/ (tool-managed flat audit-<ts>-v<version>.json snapshots).
    Manual relocation of the working registry into ad-hoc dated folders breaks
    the in-place fix-session lifecycle and steals the regression-diff baseline."""
    findings = []
    if not AUDIT_DIR.exists():
        return findings
    expected_files = {"audit.json", "backlog.json"}
    expected_dirs = {"archive"}
    for entry in sorted(AUDIT_DIR.iterdir()):
        name = entry.name
        if name.startswith("."):
            continue
        if (entry.is_file() and name in expected_files) or (entry.is_dir() and name in expected_dirs):
            continue
        relocated = (entry.is_dir() and (entry / "audit.json").exists()) or name.startswith("audit")
        findings.append(Finding(
            "audit_layout",
            "warning" if relocated else "info",
            f"unexpected entry in _LOCAL/audit/: {name}{'/' if entry.is_dir() else ''}",
            "The audit directory contract expects only audit.json (working registry), "
            "backlog.json (durable backlog) and archive/ (tool-managed snapshots)."
            + (" This looks like a manually relocated registry — manual moves break the "
               "in-place lifecycle and the regression-diff baseline."
               if relocated else " Stray artifacts drift from the audit-output contract."),
            "Keep per-run history in archive/ (written automatically by --emit-registry); "
            "never relocate audit.json or backlog.json.",
            location=_rel_or_abs(entry),
        ))
    if ARCHIVE_DIR.exists():
        for entry in sorted(ARCHIVE_DIR.iterdir()):
            if entry.name.startswith("."):
                continue
            if entry.is_file() and entry.name.startswith("audit-") and entry.name.endswith(".json"):
                continue
            findings.append(Finding(
                "audit_layout", "info",
                f"unexpected entry in _LOCAL/audit/archive/: {entry.name}",
                "archive/ holds only tool-written audit-<ts>-v<version>.json snapshots.",
                "Relocate or delete the stray entry.",
                location=_rel_or_abs(entry),
            ))
    if not findings:
        findings.append(Finding(
            "audit_layout", "info",
            "audit directory layout conforms to the contract",
            "_LOCAL/audit/ contains only audit.json / backlog.json / archive/.",
        ))
    return findings


_CATEGORY_FUNCS = {
    "version": audit_version,
    "file_integrity": audit_file_integrity,
    "plugin_parity": audit_plugin_parity,
    "cross_refs": audit_cross_refs,
    "numeric": audit_numeric,
    "links": audit_links,
    "git": audit_git,
    "python": audit_python,
    "templates": audit_templates,
    "todos": audit_todos,
    "test_coverage": audit_test_coverage,
    "freshness": audit_freshness,
    "agent_activation": audit_agent_activation,
    "plugin_language": audit_plugin_language,
    "plugin_secrets": audit_plugin_secrets,
    "plugin_personal": audit_plugin_personal,
    "plugin_debug": audit_plugin_debug,
    "plugin_runtime_paths": audit_plugin_runtime_paths,
    "audit_layout": audit_layout,
}


def run_audit(categories: Optional[list] = None) -> Report:
    cats = categories or CATEGORIES
    version = _read_text(REPO_ROOT / "VERSION").strip() or "unknown"
    report = Report(
        version=version,
        timestamp=datetime.now(timezone.utc).isoformat(),
        repo_root=str(REPO_ROOT),
    )
    for cat in cats:
        fn = _CATEGORY_FUNCS.get(cat)
        if fn is None:
            continue
        try:
            report.findings.extend(fn())
        except Exception as e:  # noqa: BLE001
            report.findings.append(
                Finding(
                    cat,
                    "error",
                    f"audit of category '{cat}' failed with exception",
                    str(e),
                    "Report this as a bug in audit.py",
                )
            )
    return report


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def render_markdown(report: Report) -> str:
    lines = []
    lines.append("# GSE-One Methodology Audit")
    lines.append("")
    lines.append(f"**Repository:** `{report.repo_root}`")
    lines.append(f"**VERSION:** {report.version}")
    lines.append(f"**Timestamp:** {report.timestamp}")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append(f"- 🔴 **Errors:** {len(report.errors())}")
    lines.append(f"- 🟡 **Warnings:** {len(report.warnings())}")
    lines.append(f"- 🔵 **Info:** {len(report.info())}")
    lines.append("")

    if report.errors():
        lines.append("## 🔴 Errors")
        lines.append("")
        for i, f in enumerate(report.errors(), 1):
            lines.append(f"### E{i:02d} — [{f.category}] {f.title}")
            if f.detail:
                lines.append(f"**Detail:** {f.detail}")
            if f.location:
                lines.append(f"**Location:** `{f.location}`")
            if f.fix_hint:
                lines.append(f"**Fix hint:** {f.fix_hint}")
            lines.append("")

    if report.warnings():
        lines.append("## 🟡 Warnings")
        lines.append("")
        for i, f in enumerate(report.warnings(), 1):
            lines.append(f"### W{i:02d} — [{f.category}] {f.title}")
            if f.detail:
                lines.append(f"**Detail:** {f.detail}")
            if f.location:
                lines.append(f"**Location:** `{f.location}`")
            if f.fix_hint:
                lines.append(f"**Fix hint:** {f.fix_hint}")
            lines.append("")

    if report.info():
        lines.append("## 🔵 Info")
        lines.append("")
        for i, f in enumerate(report.info(), 1):
            title = f"I{i:02d} — [{f.category}] {f.title}"
            if f.detail:
                lines.append(f"- **{title}** — {f.detail}")
            else:
                lines.append(f"- **{title}**")
        lines.append("")

    # Conclusion
    lines.append("## Conclusion")
    lines.append("")
    if report.errors():
        lines.append("❌ **Errors found** — fix before release.")
    elif report.warnings():
        lines.append("🟡 **Warnings** — review and address when possible.")
    else:
        lines.append("✅ **Pass** — all checks clean.")
    lines.append("")

    return "\n".join(lines)


def render_json(report: Report) -> str:
    data = {
        "version": report.version,
        "timestamp": report.timestamp,
        "repo_root": report.repo_root,
        "summary": {
            "errors": len(report.errors()),
            "warnings": len(report.warnings()),
            "info": len(report.info()),
        },
        "findings": [asdict(f) for f in report.findings],
    }
    return json.dumps(data, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Audit registry (single canonical living artifact) — redesign v0.75.0
#
# One JSON registry per audit at _LOCAL/audit/audit.json is the SINGLE source
# of truth: detection writes it, verification updates verdicts in place, the
# fix session updates status/resolution in place. Markdown is rendered on
# demand to /tmp (never persisted in-repo). On each new emit the previous
# registry is auto-archived to _LOCAL/audit/archive/.
# See _LOCAL/maintenance/2026-06-13-audit-output-redesign.md for the contract.
# ---------------------------------------------------------------------------

REGISTRY_SCHEMA_VERSION = "1.0"
AUDIT_DIR = REPO_ROOT / "_LOCAL" / "audit"
REGISTRY_PATH = AUDIT_DIR / "audit.json"
ARCHIVE_DIR = AUDIT_DIR / "archive"

# Durable work registry (split from audit.json — 2026-07-10 contract amendment):
# audit.json is a per-run photograph (archived wholesale on each --emit-registry);
# backlog.json is the durable cross-run work registry, updated IN PLACE and
# never archived or relocated. Items carry solution proposals + provenance.
BACKLOG_SCHEMA_VERSION = "1.0"
BACKLOG_PATH = AUDIT_DIR / "backlog.json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _norm(s: str) -> str:
    import re as _re
    return _re.sub(r"\s+", " ", str(s)).strip().lower()


def finding_id(category: str, file: str, title: str) -> str:
    """Stable id: AUD-<8 hex of sha1(category|file|normalized title)>.
    Stable across runs → enables new/resolved/persisting diff and commit refs."""
    import hashlib
    h = hashlib.sha1(f"{category}|{file or ''}|{_norm(title)}".encode("utf-8")).hexdigest()[:8]
    return f"AUD-{h}"


def rec_id(job: str, title: str) -> str:
    import hashlib
    return "REC-" + hashlib.sha1(f"{job}|{_norm(title)}".encode("utf-8")).hexdigest()[:8]


def bkl_id(title: str) -> str:
    """Stable backlog-item id from the normalized title (dedups re-discoveries)."""
    import hashlib
    return "BKL-" + hashlib.sha1(_norm(title).encode("utf-8")).hexdigest()[:8]


def _load_backlog() -> dict:
    if BACKLOG_PATH.exists():
        return json.loads(BACKLOG_PATH.read_text(encoding="utf-8"))
    return {"schema_version": BACKLOG_SCHEMA_VERSION, "updated_at": None, "items": []}


def _save_backlog(bl: dict) -> None:
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    bl["updated_at"] = _now_iso()
    BACKLOG_PATH.write_text(json.dumps(bl, indent=2, ensure_ascii=False) + "\n",
                            encoding="utf-8")


def _coerce_finding(d: dict) -> dict:
    """Normalize a raw finding dict (engine or LLM) into the registry shape,
    filling stable id + lifecycle fields. Idempotent (keeps existing values)."""
    cat = d.get("category", "")
    file = d.get("file", "") or ""
    loc = d.get("location", "") or ""
    title = d.get("title", "")
    out = {
        "id": d.get("id") or finding_id(cat, file or loc, title),
        "source": d.get("source") or d.get("job_id", "python-engine"),
        "category": cat,
        "severity": d.get("severity", "info"),
        "title": title,
        "location": loc,
        "file": file,
        "detail": d.get("detail", ""),
        "fix_hint": d.get("fix_hint", ""),
        "direction": d.get("direction", "none"),
        "impact": d.get("impact", "none"),
        "cluster": d.get("cluster"),
        "verdict": d.get("verdict", "detected"),
        "verdict_rationale": d.get("verdict_rationale", ""),
        "current_state": d.get("current_state", ""),
        "refined_fix": d.get("refined_fix", ""),
        "status": d.get("status", "open"),
        "resolution": d.get("resolution") or {"commit": None, "changelog": None, "release": None},
    }
    return out


def _coerce_rec(d: dict) -> dict:
    return {
        "id": d.get("id") or rec_id(d.get("job", ""), d.get("title", "")),
        "job": d.get("job", ""),
        "category": "E",
        "title": d.get("title", ""),
        "detail": d.get("detail", ""),
        "impact": d.get("impact", "none"),
        "direction": d.get("direction", "none"),
        "status": d.get("status", "proposed"),
    }


def _recompute_summary(reg: dict) -> None:
    import collections as _c
    fs = reg.get("findings", [])
    recs = reg.get("recommendations", [])
    sev = _c.Counter(f.get("severity") for f in fs)
    verd = _c.Counter(f.get("verdict") for f in fs
                      if f.get("verdict") and f.get("verdict") != "detected")
    stat = _c.Counter(f.get("status") for f in fs)
    n_ver = sum(verd.values())
    reg["summary"] = {
        "errors": sev.get("error", 0),
        "warnings": sev.get("warning", 0),
        "info": sev.get("info", 0),
        "recommendations": len(recs),
        "verdicts": dict(verd),
        "false_positive_rate": (round(verd.get("FALSE_POSITIVE", 0) / n_ver, 3)
                                if n_ver else None),
        "status_counts": dict(stat),
    }


def _load_registry() -> dict:
    if not REGISTRY_PATH.exists():
        raise SystemExit(f"error: no registry at {REGISTRY_PATH} — run --emit-registry first")
    return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))


def _save_registry(reg: dict) -> None:
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    REGISTRY_PATH.write_text(json.dumps(reg, indent=2, ensure_ascii=False) + "\n",
                             encoding="utf-8")


def _archive_existing_registry() -> Optional[Path]:
    """Move an existing audit.json into archive/ (auto, systematic — C2)."""
    if not REGISTRY_PATH.exists():
        return None
    import re as _re
    try:
        old = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        meta = old.get("meta", {})
        raw = meta.get("audit_run_at") or ""
        ts = _re.sub(r"[^0-9]", "", raw)[:14] or datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        ver = meta.get("version", "unknown")
    except Exception:  # noqa: BLE001
        ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        ver = "unknown"
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    dest = ARCHIVE_DIR / f"audit-{ts}-v{ver}.json"
    i = 1
    while dest.exists():
        dest = ARCHIVE_DIR / f"audit-{ts}-v{ver}.{i}.json"
        i += 1
    REGISTRY_PATH.rename(dest)
    return dest


def cmd_emit_registry(categories: Optional[list]) -> int:
    """Archive any existing registry, run the deterministic engine, and write a
    fresh canonical registry seeded with the engine findings (Phase 1 / Phase 6
    seed). The skill merges LLM findings/recommendations via --merge."""
    archived = _archive_existing_registry()
    report = run_audit(categories)
    findings = [_coerce_finding({
        "category": f.category, "severity": f.severity, "title": f.title,
        "detail": f.detail, "fix_hint": f.fix_hint, "location": f.location,
        "file": f.file, "job_id": f.job_id,
    }) for f in report.findings]
    version = (REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip() or "unknown"
    reg = {
        "schema_version": REGISTRY_SCHEMA_VERSION,
        "meta": {
            "repo_root": str(REPO_ROOT),
            "version": version,
            "audit_run_at": _now_iso(),
            "verify_run_at": None,
            "model": None,
            "scope": "deterministic-engine (seed; merge LLM findings via --merge)",
            "jobs": {"llm_completed": 0, "llm_total": 0, "f_jobs": 5, "failed": []},
            "lifecycle_state": "detected",
        },
        "summary": {}, "clusters": [], "findings": findings,
        "recommendations": [], "detector_issues": [],
    }
    _recompute_summary(reg)
    _save_registry(reg)
    if archived:
        print(f"archived previous registry → {archived.relative_to(REPO_ROOT)}", file=sys.stderr)
    print(f"wrote {REGISTRY_PATH.relative_to(REPO_ROOT)} "
          f"({len(findings)} engine findings)", file=sys.stderr)
    return 0


def cmd_merge(path: str) -> int:
    """Merge additions (findings / recommendations / clusters / meta) into the
    registry; dedup by id; recompute summary. Used by the skill to fold in the
    LLM sub-agent findings + Category E recommendations + cluster grouping."""
    reg = _load_registry()
    add = json.loads(Path(path).read_text(encoding="utf-8"))
    by_id = {f["id"]: f for f in reg["findings"]}
    for d in add.get("findings", []):
        f = _coerce_finding(d)
        if f["id"] in by_id:
            by_id[f["id"]].update({k: v for k, v in f.items() if v not in (None, "", [])})
        else:
            reg["findings"].append(f)
            by_id[f["id"]] = f
    rby = {r["id"]: r for r in reg["recommendations"]}
    for d in add.get("recommendations", []):
        r = _coerce_rec(d)
        if r["id"] not in rby:
            reg["recommendations"].append(r)
            rby[r["id"]] = r
    # Cross-reference against the durable backlog: a re-discovered
    # recommendation whose normalized title matches an existing backlog item
    # is linked (backlog_id), not duplicated as new work.
    if BACKLOG_PATH.exists():
        bl_ids = {it["id"] for it in _load_backlog().get("items", [])}
        for r in reg["recommendations"]:
            bid = bkl_id(r.get("title", ""))
            if bid in bl_ids and not r.get("backlog_id"):
                r["backlog_id"] = bid
    if add.get("clusters"):
        reg["clusters"] = add["clusters"]
    if add.get("meta"):
        reg["meta"].update(add["meta"])
    _recompute_summary(reg)
    _save_registry(reg)
    print(f"merged: {len(reg['findings'])} findings, "
          f"{len(reg['recommendations'])} recommendations", file=sys.stderr)
    return 0


def cmd_backlog_promote() -> int:
    """Promote the current registry's recommendations into the durable backlog
    (backlog.json). Dedup by stable BKL id (normalized title); each promoted
    registry rec gets status 'backlog' + a backlog_id pointer. Rejected recs
    are skipped."""
    reg = _load_registry()
    bl = _load_backlog()
    by_id = {it["id"]: it for it in bl["items"]}
    promoted = linked = 0
    run_at = reg.get("meta", {}).get("audit_run_at")
    for rec in reg.get("recommendations", []):
        if rec.get("status") == "rejected":
            continue
        bid = bkl_id(rec.get("title", ""))
        if bid in by_id:
            linked += 1
        else:
            by_id[bid] = {
                "id": bid,
                "title": rec.get("title", ""),
                "proposal": rec.get("detail", ""),
                # Decision-ready dossier (maintainer format): filled at
                # instruction time — problem recap, options with advantages/
                # drawbacks, recommended solution (validated in session).
                "problem": "",
                "options": [],
                "recommended": None,
                "impact": rec.get("impact", "none"),
                "status": "backlog",
                "origin": {"audit_run_at": run_at, "rec_id": rec.get("id"),
                           "job": rec.get("job", "")},
                "created_at": _now_iso(),
                "decided_at": None,
                "resolution": {"commit": None, "release": None},
            }
            bl["items"].append(by_id[bid])
            promoted += 1
        rec["status"] = "backlog"
        rec["backlog_id"] = bid
    _save_backlog(bl)
    _recompute_summary(reg)
    _save_registry(reg)
    print(f"backlog: {promoted} promoted, {linked} already tracked; "
          f"total {len(bl['items'])} items", file=sys.stderr)
    return 0


def cmd_backlog_list() -> int:
    """List durable backlog items with their age in audit runs (how many
    archived registries postdate the item's creation)."""
    import re as _re
    bl = _load_backlog()
    archives = sorted(ARCHIVE_DIR.glob("audit-*.json")) if ARCHIVE_DIR.exists() else []

    def _age(created: str) -> int:
        ts = _re.sub(r"[^0-9]", "", created or "")[:14]
        if not ts:
            return 0
        n = 0
        for a in archives:
            m = _re.match(r"audit-(\d+)", a.name)
            if m and m.group(1)[:14] > ts:
                n += 1
        return n

    if not bl["items"]:
        print("backlog is empty")
        return 0
    print(f"{'id':12s} {'status':12s} {'impact':8s} {'age':>3s}  title")
    for it in bl["items"]:
        print(f"{it['id']:12s} {it.get('status', '?'):12s} "
              f"{it.get('impact', '—'):8s} {_age(it.get('created_at')):>3d}  "
              f"{it.get('title', '')[:90]}")
    return 0


def cmd_backlog_set(spec: str) -> int:
    """Update a backlog item's status: --backlog-set BKL-xxxxxxxx=in_progress
    (statuses: proposed | backlog | accepted | in_progress | done | rejected)."""
    if "=" not in spec:
        print("error: expected BKL-<id>=<status>", file=sys.stderr)
        return 2
    bid, status = spec.split("=", 1)
    allowed = {"proposed", "backlog", "accepted", "in_progress", "done", "rejected"}
    if status not in allowed:
        print(f"error: status must be one of {sorted(allowed)}", file=sys.stderr)
        return 2
    bl = _load_backlog()
    for it in bl["items"]:
        if it["id"] == bid:
            it["status"] = status
            it["decided_at"] = _now_iso()
            _save_backlog(bl)
            print(f"{bid} -> {status}", file=sys.stderr)
            return 0
    print(f"error: no backlog item {bid}", file=sys.stderr)
    return 2


def cmd_set_verdicts(path: str) -> int:
    """Apply Phase 3.5 verdicts into the registry in place (match by finding id
    or normalized title). FALSE_POSITIVE → status=wontfix + detector_issues
    entry; SCOPE_CHANGE → status=deferred. Sets meta.verify_run_at."""
    reg = _load_registry()
    verdicts = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(verdicts, dict):
        verdicts = verdicts.get("verdicts", [])
    by_id = {f["id"]: f for f in reg["findings"]}
    by_title = {_norm(f["title"]): f for f in reg["findings"]}
    applied = 0
    for v in verdicts:
        f = by_id.get(v.get("finding_id")) or by_title.get(_norm(v.get("finding_title", "")))
        if not f:
            continue
        f["verdict"] = v.get("verdict", f.get("verdict"))
        f["verdict_rationale"] = v.get("verdict_rationale", "")
        f["current_state"] = v.get("current_state", "")
        f["refined_fix"] = v.get("proposed_fix") or v.get("refined_fix", "")
        if f["verdict"] == "FALSE_POSITIVE":
            f["status"] = "wontfix"
            reg.setdefault("detector_issues", []).append({
                "finding_id": f["id"],
                "detector": v.get("detector", ""),
                "fix": v.get("detector_fix") or v.get("proposed_fix", ""),
            })
        elif f["verdict"] == "SCOPE_CHANGE":
            f["status"] = "deferred"
        applied += 1
    reg["meta"]["verify_run_at"] = _now_iso()
    reg["meta"]["lifecycle_state"] = "verified"
    _recompute_summary(reg)
    _save_registry(reg)
    print(f"applied {applied} verdicts; "
          f"verdicts={reg['summary'].get('verdicts')}", file=sys.stderr)
    return 0


def render_registry_markdown(reg: dict) -> str:
    """Render the canonical registry to a human markdown view (on-demand, /tmp)."""
    m = reg.get("meta", {})
    s = reg.get("summary", {})
    fs = reg.get("findings", [])
    recs = reg.get("recommendations", [])
    verified = m.get("verify_run_at") is not None
    L = []
    a = L.append
    a("# GSE-One Methodology Audit (rendered from registry)")
    a("")
    a(f"**Repository:** {m.get('repo_root')}")
    a(f"**VERSION:** {m.get('version')}")
    a(f"**Audit run:** {m.get('audit_run_at')}  ·  **Verified:** {m.get('verify_run_at') or '—'}")
    a(f"**Lifecycle:** {m.get('lifecycle_state')}  ·  **Scope:** {m.get('scope')}")
    a("")
    a("## Summary")
    a("")
    a(f"- Errors {s.get('errors',0)} · Warnings {s.get('warnings',0)} · "
      f"Info {s.get('info',0)} · Recommendations {s.get('recommendations',0)}")
    if verified:
        a(f"- Verdicts: {s.get('verdicts',{})}  ·  FP-rate: {s.get('false_positive_rate')}")
    a(f"- Status: {s.get('status_counts',{})}")
    a("")
    clusters = {c["id"]: c for c in reg.get("clusters", [])}
    a("---")
    a("")
    a("## Part 1 — Findings")
    a("")
    def emit(f):
        a(f"- **[{f.get('severity')}] {f.get('title')}**  ")
        a(f"  `{f.get('location') or f.get('file')}` · id={f.get('id')} · "
          f"verdict={f.get('verdict')} · status={f.get('status')} · cluster={f.get('cluster')}")
        if f.get("detail"):
            a(f"  {_norm(f['detail'])[:300]}")
        fix = f.get("refined_fix") or f.get("fix_hint")
        if fix:
            a(f"  *Fix:* {_norm(fix)[:240]}")
        a("")
    if verified:
        for grp in ("CONFIRMED", "NEEDS_REFINEMENT", "SCOPE_CHANGE", "FALSE_POSITIVE", "detected"):
            g = [f for f in fs if f.get("verdict") == grp and f.get("severity") in ("error", "warning")]
            if g:
                a(f"### {grp} ({len(g)})")
                a("")
                for f in g:
                    emit(f)
    else:
        for sevlvl in ("error", "warning"):
            g = [f for f in fs if f.get("severity") == sevlvl]
            if g:
                a(f"### {sevlvl.upper()} ({len(g)})")
                a("")
                for f in g:
                    emit(f)
    info = [f for f in fs if f.get("severity") == "info"]
    a(f"### Info / passes ({len(info)})")
    a("")
    for f in info:
        a(f"- [{f.get('source')}] {f.get('title')}")
    a("")
    a("---")
    a("")
    a(f"## Part 2 — Strategic recommendations ({len(recs)})")
    a("")
    if recs:
        a("| # | Job | Recommendation | Impact | Dir | Status |")
        a("|:-:|---|---|:-:|:-:|:-:|")
        for i, r in enumerate(recs, 1):
            a(f"| {i} | {r.get('job')} | {_norm(r.get('title'))} | "
              f"{r.get('impact')} | {r.get('direction')} | {r.get('status')} |")
    a("")
    di = reg.get("detector_issues", [])
    if di:
        a("## Detector issues (false-positive root causes → audit.py work items)")
        a("")
        for d in di:
            a(f"- {d.get('finding_id')}: {d.get('fix')}")
        a("")
    # Durable backlog view (cross-run work registry — see BACKLOG_PATH)
    if BACKLOG_PATH.exists():
        import re as _re
        bl = _load_backlog()
        archives = sorted(ARCHIVE_DIR.glob("audit-*.json")) if ARCHIVE_DIR.exists() else []

        def _bl_age(created: str) -> int:
            ts = _re.sub(r"[^0-9]", "", created or "")[:14]
            if not ts:
                return 0
            n = 0
            for arc in archives:
                mm = _re.match(r"audit-(\d+)", arc.name)
                if mm and mm.group(1)[:14] > ts:
                    n += 1
            return n

        open_items = [i for i in bl.get("items", [])
                      if i.get("status") in ("proposed", "backlog", "accepted", "in_progress")]
        a("")
        a("---")
        a("")
        a(f"## Backlog (durable — {len(open_items)} open of {len(bl.get('items', []))} items)")
        a("")
        for it in open_items:
            age = _bl_age(it.get("created_at"))
            age_note = f" · carried across {age} audit run(s)" if age else ""
            a(f"- **[{it.get('status')}] {it['id']}** ({it.get('impact', '—')}){age_note} — {it.get('title', '')}")
        if not open_items:
            a("(no open backlog items)")
        a("")
    return "\n".join(L) + "\n"


def cmd_render(path: Optional[str], out: Optional[str]) -> int:
    reg_path = Path(path) if (path and path != "__DEFAULT__") else REGISTRY_PATH
    if not reg_path.exists():
        print(f"error: registry not found: {reg_path}", file=sys.stderr)
        return 2
    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    md = render_registry_markdown(reg)
    if out:
        Path(out).write_text(md, encoding="utf-8")
        print(out)
    else:
        # default: a throwaway /tmp file (never persisted in-repo)
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%d-%H%M%S")
        tmp = Path("/tmp") / f"gse-audit-{ts}.md"
        tmp.write_text(md, encoding="utf-8")
        print(str(tmp))
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="audit.py",
        description="GSE-One methodology repository auditor (deterministic checks).",
    )
    p.add_argument(
        "--format",
        choices=["md", "json"],
        default="md",
        help="Output format (default: md)",
    )
    p.add_argument(
        "--category",
        choices=CATEGORIES,
        action="append",
        help="Run only specified categories (can be repeated)",
    )
    p.add_argument(
        "--cluster",
        metavar="JOB_ID",
        help="Filter findings to files within the named catalog job (e.g. deploy-cluster)",
    )
    p.add_argument(
        "--list-clusters",
        action="store_true",
        help="List all catalog jobs with their IDs and file counts, then exit",
    )
    p.add_argument(
        "--fail-on",
        choices=["error", "warning"],
        default=None,
        help="Exit non-zero if findings at this severity or higher",
    )
    p.add_argument(
        "--no-save",
        action="store_true",
        help="Do not save the report to _LOCAL/audits/ (stdout only)",
    )
    p.add_argument(
        "--save-to",
        metavar="PATH",
        default=None,
        help="Explicit output file path (overrides default _LOCAL/audits/audit-<ts>.md)",
    )
    # --- Registry modes (redesign v0.75.0) — single canonical _LOCAL/audit/audit.json ---
    p.add_argument(
        "--emit-registry",
        action="store_true",
        help="Archive any existing registry, run the engine, and write a fresh "
             "_LOCAL/audit/audit.json seeded with engine findings (the skill merges LLM findings).",
    )
    p.add_argument(
        "--merge",
        metavar="FILE",
        default=None,
        help="Merge additions (findings/recommendations/clusters/meta JSON) into the registry.",
    )
    p.add_argument(
        "--backlog-promote",
        action="store_true",
        help="Promote the registry's recommendations into the durable backlog "
             "(_LOCAL/audit/backlog.json), dedup by stable BKL id.",
    )
    p.add_argument(
        "--backlog-list",
        action="store_true",
        help="List durable backlog items with age in audit runs.",
    )
    p.add_argument(
        "--backlog-set",
        metavar="BKL-ID=STATUS",
        help="Update a backlog item status (proposed|backlog|accepted|in_progress|done|rejected).",
    )
    p.add_argument(
        "--set-verdicts",
        metavar="FILE",
        default=None,
        help="Apply Phase 3.5 verdicts (JSON) into the registry in place.",
    )
    p.add_argument(
        "--render",
        nargs="?",
        const="__DEFAULT__",
        metavar="REGISTRY",
        default=None,
        help="Render the registry (default _LOCAL/audit/audit.json) to markdown "
             "(default: a throwaway /tmp file; use --out to target a path).",
    )
    p.add_argument(
        "--out",
        metavar="PATH",
        default=None,
        help="Target path for --render (default: /tmp/gse-audit-<ts>.md).",
    )
    return p


def _save_report(rendered: str, fmt: str, save_to: Optional[Path] = None) -> Path:
    """Write the rendered report to disk. Returns the saved path.

    Default filename format (v0.47.0+): `audit-YYYY-MM-DD-HHMMSS-vX.Y.Z.<ext>`
    The date + version combo is readable and uniquely identifies each run.
    A convenience copy is also written as `latest.<ext>`.

    With save_to explicitly set: that exact path (no latest copy).
    """
    ext = "json" if fmt == "json" else "md"
    if save_to:
        save_to.parent.mkdir(parents=True, exist_ok=True)
        save_to.write_text(rendered, encoding="utf-8")
        return save_to

    audits_dir = REPO_ROOT / "_LOCAL" / "audits"
    audits_dir.mkdir(parents=True, exist_ok=True)
    # Date + time + version: readable and unique across same-day runs
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d-%H%M%S")
    version = (REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip() or "unknown"
    main_path = audits_dir / f"audit-{ts}-v{version}.{ext}"
    main_path.write_text(rendered, encoding="utf-8")

    # Convenience copy — always overwritten
    latest_path = audits_dir / f"latest.{ext}"
    latest_path.write_text(rendered, encoding="utf-8")

    return main_path


def _filter_by_cluster(report: Report, job_id: str) -> Report:
    """Return a new Report with findings filtered to files in the named job.

    Findings without a file attribution (global checks like 'version',
    'plugin_parity', 'git') are retained as context; only file-scoped
    findings are filtered.

    Contract: --cluster is an explicit user request — if the catalog cannot
    be loaded or the job id is unknown, abort with exit code 2 rather than
    silently returning the unfiltered report (which would masquerade as a
    successful filtered run).
    """
    # Import locally to avoid hard dependency at module load
    try:
        from audit_catalog import load_catalog, files_in_cluster, CatalogError
    except ImportError:
        print(
            "error: --cluster requested but audit_catalog module is not "
            "importable (expected alongside audit.py)",
            file=sys.stderr,
        )
        raise SystemExit(2)
    try:
        jobs = load_catalog(REPO_ROOT)
    except CatalogError as e:
        print(f"error: --cluster requested but catalog load failed: {e}", file=sys.stderr)
        raise SystemExit(2)

    target = next((j for j in jobs if j.id == job_id), None)
    if not target:
        print(
            f"error: cluster '{job_id}' not found in catalog. Available: "
            + ", ".join(j.id for j in jobs),
            file=sys.stderr,
        )
        raise SystemExit(2)

    cluster_files = files_in_cluster(target, REPO_ROOT)
    kept = []
    for f in report.findings:
        # Keep findings without a file attribution (global checks)
        if not f.file:
            kept.append(f)
            continue
        # Keep findings whose file is in the cluster
        abs_path = str((REPO_ROOT / f.file).resolve())
        if abs_path in cluster_files:
            kept.append(f)
    report.findings = kept
    return report


def _list_clusters() -> int:
    try:
        from audit_catalog import load_catalog, CatalogError
    except ImportError:
        print("error: audit_catalog module not available", file=sys.stderr)
        return 2
    try:
        jobs = load_catalog(REPO_ROOT)
    except CatalogError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    by_cat = {}
    for job in jobs:
        by_cat.setdefault(job.category, []).append(job)
    for cat in sorted(by_cat):
        print(f"\nCategory {cat}:")
        for job in by_cat[cat]:
            file_count = len(job.files)
            print(
                f"  {job.id:40s} [{job.type:22s}] files={file_count}"
            )
    return 0


def main(argv: Optional[list] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    # Sidebar: --list-clusters is a standalone mode
    if args.list_clusters:
        return _list_clusters()

    # Registry modes (redesign v0.75.0) — standalone, mutually exclusive with the
    # legacy stdout/save flow. --render works without repo markers; the others
    # need them (checked below for emit which runs the engine).
    if args.render is not None:
        return cmd_render(args.render, args.out)
    if args.merge:
        return cmd_merge(args.merge)
    if args.set_verdicts:
        return cmd_set_verdicts(args.set_verdicts)
    if args.backlog_promote:
        return cmd_backlog_promote()
    if args.backlog_list:
        return cmd_backlog_list()
    if args.backlog_set:
        return cmd_backlog_set(args.backlog_set)

    # Context detection: must be in a gensem-like repo
    if not (REPO_ROOT / "gse-one-spec.md").exists():
        print(
            "error: this command audits a GSE-One methodology repository.\n"
            f"Missing marker: {REPO_ROOT / 'gse-one-spec.md'}",
            file=sys.stderr,
        )
        return 3
    if not (GSE_ONE / "gse_generate.py").exists():
        print(
            "error: this command audits a GSE-One methodology repository.\n"
            f"Missing marker: {GSE_ONE / 'gse_generate.py'}",
            file=sys.stderr,
        )
        return 3

    # Registry seed mode (runs the engine, needs the repo markers above)
    if args.emit_registry:
        return cmd_emit_registry(args.category)

    report = run_audit(args.category)

    if args.cluster:
        report = _filter_by_cluster(report, args.cluster)

    rendered = render_json(report) if args.format == "json" else render_markdown(report)
    print(rendered)

    # Auto-save to _LOCAL/audits/ unless --no-save
    if not args.no_save:
        try:
            save_to = Path(args.save_to) if args.save_to else None
            saved_path = _save_report(rendered, args.format, save_to)
            rel = saved_path.relative_to(REPO_ROOT) if saved_path.is_absolute() else saved_path
            print(f"\n(saved to: {rel})", file=sys.stderr)
        except Exception as e:  # noqa: BLE001
            print(f"\nwarning: could not save report: {e}", file=sys.stderr)

    if args.fail_on == "error" and report.errors():
        return 1
    if args.fail_on == "warning" and (report.errors() or report.warnings()):
        return 2

    return 0


if __name__ == "__main__":
    sys.exit(main())
