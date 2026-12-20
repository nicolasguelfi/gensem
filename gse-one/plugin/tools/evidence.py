#!/usr/bin/env python3
# @gse-tool evidence 1.0
"""
GSE-One evidence helper: write test evidence and fix references from the
artefacts, never by hand.

Two fields of the project state report work as done: `test_evidence` on a TASK
of `.gse/backlog.yaml`, and `fixed_by_commit` on a finding of a sprint
`review.md`. Written by hand by the agent, they can name a campaign that has
no file, a test count from an older run, or a commit that does not exist
(spec P15 — Agent Fallibility). This tool derives them from what exists:

  test    read a test campaign report, compute status / pass rate / coverage,
          and write the `test_evidence` block of the TASK. Refuses when the
          report is missing, unreadable, or does not trace to the TASK.
  fixed   resolve a commit in git and write `status: fixed` +
          `fixed_by_commit` on a finding. Refuses when the commit does not
          resolve.
  check   list every `campaign_ref` that resolves to no file and every
          `fixed_by_commit` that resolves to no commit (also run by
          project-audit.py).

All outputs are status-wrapped JSON: {"status": "ok"|"error", ...}.
Exit code 0 on ok, 2 on error. Run from the project root.

Usage:
  python3 evidence.py test  --task TASK-003 [--campaign PATH]
  python3 evidence.py fixed --finding RVW-012 [--commit REV] [--file PATH]
  python3 evidence.py check

See docs: gse-one-implementation-design.md §5.18 — /gse:deploy — Application
Deployment Activity, paragraph "Evidence helper"
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

BACKLOG_PATH = Path(".gse/backlog.yaml")
SPRINTS_DIR = Path("docs/sprints")
WRITER = "evidence.py"


def _fail(msg: str) -> dict:
    return {"status": "error", "error": msg}


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


# ---------------------------------------------------------------------------
# Campaign report
# ---------------------------------------------------------------------------

def read_campaign(path: Path) -> dict:
    """Parse a test campaign report (template: templates/test-campaign.md).

    Returns status-wrapped: id, tasks traced, executed, passed, failed,
    coverage, created. Never guesses: an unreadable summary is an error."""
    if not path.is_file():
        return _fail(f"campaign report not found: {path}")
    text = path.read_text(encoding="utf-8")
    front = ""
    m = re.match(r"\s*---\n(.*?)\n---", text, re.S)
    if m:
        front = m.group(1)
    cid = re.search(r"^\s*id:\s*[\"']?(TCP-\d+)", front, re.M)
    created = re.search(r"^\s*created:\s*[\"']?([0-9T:\-+.Z]{10,})", front, re.M)
    tasks = sorted(set(re.findall(r"TASK-\d+", front)))
    executed = re.search(r"Executed:\s*\**\s*(\d+)", text)
    passed = re.search(r"Passed:\s*\**\s*(\d+)", text)
    failed = re.search(r"Failed:\s*\**\s*(\d+)", text)
    coverage = re.search(r"[Cc]ode coverage:\s*\**\s*(\d+(?:\.\d+)?)\s*%", text)
    if not executed or not passed:
        return _fail(f"campaign summary unreadable in {path}: "
                     "expected 'Executed: N' and 'Passed: N' lines")
    n_exec, n_pass = int(executed.group(1)), int(passed.group(1))
    n_fail = int(failed.group(1)) if failed else n_exec - n_pass
    if n_exec == 0:
        return _fail(f"campaign {path} reports 0 executed tests: nothing to record")
    if n_pass > n_exec:
        return _fail(f"campaign {path} reports more passed ({n_pass}) than executed ({n_exec})")
    if n_pass + n_fail > n_exec:
        return _fail(f"campaign {path} is inconsistent: {n_pass} passed + {n_fail} failed "
                     f"> {n_exec} executed")
    return {"status": "ok", "path": str(path), "id": cid.group(1) if cid else None,
            "tasks": tasks, "executed": n_exec, "passed": n_pass, "failed": n_fail,
            "coverage": float(coverage.group(1)) if coverage else None,
            "created": created.group(1) if created else _iso(path.stat().st_mtime)}


def last_campaign_for(task: str) -> Path | None:
    """Most recent campaign report whose text names the TASK."""
    best = None
    for p in SPRINTS_DIR.glob("sprint-*/test-reports/campaign-*.md"):
        try:
            if re.search(re.escape(task) + r"\b", p.read_text(encoding="utf-8")):
                if best is None or p.stat().st_mtime > best.stat().st_mtime:
                    best = p
        except OSError:
            continue
    return best


# ---------------------------------------------------------------------------
# backlog.yaml — line-based, comment-preserving
# ---------------------------------------------------------------------------

_ITEM_RE = re.compile(r"^(\s*)-\s+id:\s*[\"']?(TASK-\d+)[\"']?\s*(#.*)?$")


def _find_item(lines: list[str], task: str):
    """Return (start, end, field_indent) of the TASK item, or None."""
    for i, line in enumerate(lines):
        m = _ITEM_RE.match(line)
        if not m or m.group(2) != task:
            continue
        dash = len(m.group(1))
        end = len(lines)
        for j in range(i + 1, len(lines)):
            s = lines[j]
            if not s.strip() or s.lstrip().startswith("#"):
                continue
            if _indent(s) <= dash:
                end = j
                break
        return i, end, dash + 2
    return None


def write_test_evidence(task: str, campaign: str | None = None) -> dict:
    if not re.fullmatch(r"TASK-\d+", task or ""):
        return _fail(f"invalid task id {task!r} — expected TASK-NNN")
    if not BACKLOG_PATH.is_file():
        return _fail(f"{BACKLOG_PATH} not found — run from the project root")
    path = Path(campaign) if campaign else last_campaign_for(task)
    if path is None:
        return _fail(f"no campaign report names {task} under {SPRINTS_DIR}/sprint-*/test-reports/ — "
                     "run the tests and write the campaign report first")
    c = read_campaign(path)
    if c["status"] != "ok":
        return c
    if c["tasks"] and task not in c["tasks"]:
        return _fail(f"campaign {path} traces to {c['tasks']}, not to {task}")
    status = "pass" if c["failed"] == 0 and c["passed"] == c["executed"] else "fail"
    rate = (1000 * c["passed"] // c["executed"]) / 10  # floor to 0.1: 9999/10000 is not 100 %
    rate = int(rate) if rate == int(rate) else rate
    cov = c["coverage"]
    cov_txt = "null" if cov is None else (str(int(cov)) if cov == int(cov) else str(cov))
    summary = f"{c['passed']}/{c['executed']} tests passed"
    if cov is not None:
        summary += f", coverage {cov_txt}%"
    if c["id"]:
        summary += f" ({c['id']})"

    lines = BACKLOG_PATH.read_text(encoding="utf-8").split("\n")
    found = _find_item(lines, task)
    if found is None:
        return _fail(f"{task} not found as a block item ('- id: {task}') in {BACKLOG_PATH}")
    start, end, fi = found
    # Drop an existing test_evidence field (block or flow form) of this item.
    i = start + 1
    insert_at = None
    while i < end:
        if _indent(lines[i]) == fi and lines[i].strip().startswith("test_evidence:"):
            j = i + 1
            while j < end and (not lines[j].strip() or _indent(lines[j]) > fi):
                if not lines[j].strip():
                    break
                j += 1
            del lines[i:j]
            end -= (j - i)
            insert_at = i
            break
        i += 1
    if insert_at is None:
        insert_at = end
        while insert_at > start + 1 and not lines[insert_at - 1].strip():
            insert_at -= 1
    pad, sub = " " * fi, " " * (fi + 2)
    block = [f"{pad}test_evidence:",
             f"{sub}status: {status}",
             f"{sub}campaign_ref: {path.as_posix()}",
             f"{sub}timestamp: \"{c['created']}\"",
             f"{sub}pass_rate: {rate}",
             f"{sub}code_coverage: {cov_txt}",
             f"{sub}summary: \"{summary}\"",
             f"{sub}written_by: {WRITER}"]
    lines[insert_at:insert_at] = block
    BACKLOG_PATH.write_text("\n".join(lines), encoding="utf-8")
    return {"status": "ok", "task": task, "test_evidence": {
        "status": status, "campaign_ref": path.as_posix(), "timestamp": c["created"],
        "pass_rate": rate, "code_coverage": cov, "summary": summary}}


# ---------------------------------------------------------------------------
# review.md — findings
# ---------------------------------------------------------------------------

def _git(*args: str, root: Path = Path(".")) -> tuple[int, str]:
    try:
        r = subprocess.run(["git", *args], capture_output=True, text=True, cwd=str(root))
    except OSError:
        return 127, ""
    return r.returncode, r.stdout.strip()


def resolve_commit(rev: str) -> str | None:
    rc, out = _git("rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}")
    if rc != 0 or not out:
        return None
    rc, short = _git("rev-parse", "--short=12", out)
    return short if rc == 0 and short else out[:12]


_FIELD_RE = re.compile(
    r"^(?P<pre>\s*(?:-\s+)?(?:\*\*)?)(?P<name>status|fixed_by_commit)(?P<mid>(?:\*\*)?:(?:\*\*)?[ \t]*)(?P<val>.*)$",
    re.I)


def _finding_block(lines: list[str], finding: str):
    head = re.compile(r"^\s*(?:#+\s*)?(?:\*\*)?" + re.escape(finding) + r"\b")
    other = re.compile(r"^\s*(?:#+\s*)?(?:\*\*)?RVW-\d+\b")
    for i, line in enumerate(lines):
        if not head.match(line):
            continue
        end = len(lines)
        for j in range(i + 1, len(lines)):
            if other.match(lines[j]) or re.match(r"^##?\s", lines[j]) or lines[j].strip() == "```":
                end = j
                break
        return i, end
    return None


def mark_fixed(finding: str, commit: str | None = None, file: str | None = None) -> dict:
    if not re.fullmatch(r"RVW-\d+", finding or ""):
        return _fail(f"invalid finding id {finding!r} — expected RVW-NNN")
    sha = resolve_commit(commit or "HEAD")
    if sha is None:
        return _fail(f"commit {commit or 'HEAD'!r} does not resolve in this git repository")
    candidates = [Path(file)] if file else sorted(SPRINTS_DIR.glob("sprint-*/review.md"))
    hits = []
    for p in candidates:
        if not p.is_file():
            continue
        lines = p.read_text(encoding="utf-8").split("\n")
        blk = _finding_block(lines, finding)
        if blk:
            hits.append((p, lines, blk))
    if not hits:
        return _fail(f"{finding} not found in " + (file or f"{SPRINTS_DIR}/sprint-*/review.md"))
    if len(hits) > 1:
        return _fail(f"{finding} found in several files ({', '.join(str(h[0]) for h in hits)}) — pass --file")
    p, lines, (start, end) = hits[0]
    seen = {}
    field_pre = None
    for i in range(start + 1, end):
        m = _FIELD_RE.match(lines[i])
        if not m:
            if field_pre is None and re.match(r"^\s+(?:-\s+)?(?:\*\*)?\w[\w ]*(?:\*\*)?:", lines[i]):
                field_pre = re.match(r"^(\s*(?:-\s+)?)", lines[i]).group(1)
            continue
        name = m.group("name").lower()
        field_pre = field_pre or re.match(r"^(\s*(?:-\s+)?)", lines[i]).group(1)
        value = "fixed" if name == "status" else sha
        lines[i] = f"{m.group('pre')}{m.group('name')}{m.group('mid')}{value}"
        seen[name] = True
    tail = end
    while tail > start + 1 and not lines[tail - 1].strip():
        tail -= 1
    pre = field_pre if field_pre is not None else "  "
    extra = []
    if "status" not in seen:
        extra.append(f"{pre}status: fixed")
    if "fixed_by_commit" not in seen:
        extra.append(f"{pre}fixed_by_commit: {sha}")
    lines[tail:tail] = extra
    p.write_text("\n".join(lines), encoding="utf-8")
    return {"status": "ok", "finding": finding, "file": p.as_posix(), "fixed_by_commit": sha}


# ---------------------------------------------------------------------------
# check
# ---------------------------------------------------------------------------

def check(root: Path = Path(".")) -> dict:
    """Every campaign_ref must be a file; every fixed_by_commit must be a commit.

    Outside a git repository the commits are not judged (`git: false`)."""
    in_git = _git("rev-parse", "--git-dir", root=root)[0] == 0
    unresolved_campaigns, hand_written, n_ref = [], [], 0
    if (root / BACKLOG_PATH).is_file():
        lines = (root / BACKLOG_PATH).read_text(encoding="utf-8").split("\n")
        task, block, writer = None, False, False

        def close():
            if task and block and not writer:
                hand_written.append(task)

        for line in lines:
            if line.lstrip().startswith("#"):
                continue
            m = _ITEM_RE.match(line)
            if m:
                close()
                task, block, writer = m.group(2), False, False
                continue
            s = line.strip()
            if s.startswith("test_evidence:"):
                block = bool(re.search(r"status:\s*(pass|fail)\b", s)) or None  # None: block form, status below
            if s.startswith("written_by:") and WRITER in s:
                writer = True
            if block is None and s.startswith("status:"):
                block = bool(re.match(r"status:\s*[\"']?(pass|fail)\b", s))
            if re.match(r"origin_ref:\s*[\"']?quick\b", s):
                writer = True  # /gse:task --quick records its run without a campaign report
            r = re.search(r"campaign_ref:\s*[\"']?([^\"'#,}\s]+)", line)
            if r and r.group(1) not in ("null", "~", ""):
                n_ref += 1
                # /gse:compound moves closed sprints from docs/sprints/ to docs/archive/
                moved = r.group(1).replace("docs/sprints/", "docs/archive/", 1)
                if not (root / r.group(1)).is_file() and not (root / moved).is_file():
                    unresolved_campaigns.append({"task": task, "campaign_ref": r.group(1)})
        close()
    unresolved_commits, n_fix = [], 0
    for p in sorted((root / SPRINTS_DIR).glob("sprint-*/review.md")):
        current = None
        for line in p.read_text(encoding="utf-8").split("\n"):
            h = re.match(r"^\s*(?:#+\s*)?(?:\*\*)?(RVW-\d+)\b", line)
            if h:
                current = h.group(1)
            m = _FIELD_RE.match(line)
            if m and m.group("name").lower() == "fixed_by_commit":
                val = re.sub(r"\s+#.*$", "", m.group("val")).strip().strip("\"'`")
                if not val or val.startswith("{"):
                    continue
                n_fix += 1
                if in_git and _git("cat-file", "-e", f"{val}^{{commit}}", root=root)[0] != 0:
                    unresolved_commits.append({"finding": current, "commit": val,
                                               "file": p.relative_to(root).as_posix()})
    clean = not unresolved_campaigns and not unresolved_commits
    return {"status": "ok", "clean": clean, "git": in_git,
            "checked": {"campaign_refs": n_ref, "fixed_by_commit": n_fix},
            "unresolved_campaigns": unresolved_campaigns,
            "unresolved_commits": unresolved_commits,
            "evidence_not_written_by_tool": hand_written}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _opt(argv: list[str], name: str) -> str | None:
    if name in argv:
        i = argv.index(name)
        if i + 1 < len(argv):
            return argv[i + 1]
    return None


def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "test":
        out = write_test_evidence(_opt(argv, "--task") or "", _opt(argv, "--campaign"))
    elif cmd == "fixed":
        out = mark_fixed(_opt(argv, "--finding") or "", _opt(argv, "--commit"), _opt(argv, "--file"))
    elif cmd == "check":
        out = check()
    else:
        out = _fail("usage: evidence.py test --task TASK-NNN [--campaign PATH] | "
                    "fixed --finding RVW-NNN [--commit REV] [--file PATH] | check")
    print(json.dumps(out, indent=2))
    return 0 if out.get("status") == "ok" else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
