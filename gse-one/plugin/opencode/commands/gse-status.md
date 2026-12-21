---
name: "gse-status"
description: "Show lifecycle status, sprint state, artefact inventory, health, git state. Triggered by /gse:status."
---


# GSE-One Status — Project Status

Arguments: $ARGUMENTS

## Options

| Flag / Sub-command | Description |
|--------------------|-------------|
| (no args)          | Show full project status overview |
| `--branches`       | Show detailed git branch information |
| `--decisions`      | Show the Gates waiting for an answer, the decisions taken under delegation, recent decisions and the Auto-tier log |
| `--worktrees`      | Show detailed worktree status |
| `--compact`        | Show minimal one-line status |
| `--help`           | Show this command's usage summary |

## Prerequisites

Before executing, read:
1. `.gse/status.yaml` — current sprint and lifecycle state
2. `.gse/config.yaml` — project configuration
3. `.gse/backlog.yaml` — all tasks and their statuses
4. `.gse/profile.yaml` — user profile (for display preferences)
5. `.gse/plan.yaml` — sprint goal, budget, and workflow trajectory (when present; absent in Micro mode)

## Workflow

### Step 1 — Project Overview

Display high-level project state:

```
PROJECT: {project_name}
Sprint:  S{NN} ({current_phase})
Phase:   {current phase description}
Last:    {last_activity} on {last_activity_timestamp}
Health:  {health.score}/10
Gates:   delegation {decisions.delegate_gates} · {N} waiting for you · {M} delegated, not reviewed
```

The `Gates:` line is shown only when the delegation level is not `none`, or when N or M is not zero (counts as in Step 6.5 — Open Items).

#### `--compact` flag

If `--compact` is specified, display this single line instead of the block above, then stop (Steps 2 to 7 are skipped):

```
S{NN} {current_phase} | last: {last_activity} | health {score}/10 | {N} open TASKs | {M} open findings
```

`{N}` and `{M}` are counted with the TASKs and Findings sourcing rules of Step 6.5 — Open Items. In Micro mode (no health score), leave out the health part.

### Step 2 — Sprint State

Display current sprint backlog summary:

```
SPRINT S{NN} — {sprint_goal}
Budget: {used}/{total} complexity points ({remaining} remaining)

| Task       | Type     | Status      | Complexity | Branch           |
|------------|----------|-------------|------------|------------------|
| TASK-{ID}  | {type}   | {status}    | {N}        | {branch or —}    |
```

Status symbols (full 9-value lifecycle, per `backlog.yaml` — the authoritative schema):
- `open` — in the backlog pool, not part of a sprint
- `planned` — in the sprint, not started
- `in-progress` — actively being worked on
- `review` — produced, awaiting `/gse:review`
- `reviewed` — reviewed clean (no HIGH/MEDIUM findings) — ready to merge
- `fixing` — FIX in progress on review findings
- `done` — reviewed + fixed (FIX applied), or produced with `requires_review: false` — ready to merge
- `delivered` — merged by `/gse:deliver`
- `deferred` — pushed to a later sprint

### Step 3 — Artefact Inventory

List all tracked artefacts with their status:

```
ARTEFACTS
| Type          | Count | Latest           |
|---------------|-------|------------------|
| Requirements  | {N} active, {R} retired | REQ-{last} |
| Design        | {N}   | DES-{last}       |
| Code          | {N}   | {files changed}  |
| Tests         | {N}   | {pass/fail}      |
| Documentation | {N}   | {last updated}   |
```

**Requirements count.** Count from the **latest** `reqs.md` only (highest-numbered sprint folder that has one, in `docs/sprints/` or `docs/archive/`, a `status: seeded` file included) — it holds the complete current state, so adding up every sprint's copy would count the same REQ several times. Active = `**Status:**` not `retired`. Older projects without carried-over files: union of all `reqs.md`, each REQ id counted once.

**Last alignment report.** If a `docs/sprints/sprint-*/alignment.md` exists (written by `/gse:compound` Step 4.5 — Sprint Consolidation), show one line from the most recent one: *"Last requirements ↔ tests check (sprint {NN}): {N} problems found — `docs/sprints/sprint-{NN}/alignment.md`"* (or *"no problem found"*). Omit the line when no such file exists.

### Step 4 — Pending Reviews

If any tasks have `status: review` (produced and awaiting `/gse:review`):

```
PENDING REVIEW
- TASK-{ID}: {title} (complexity: {N})
```

### Step 5 — Health Score

Read `.gse/config.yaml → lifecycle.mode` and branch (mirrors `/gse:health` Step 1 — Compute Health Dimensions):

- **Micro mode** — Omit the health block entirely (optionally an Inform note: *"Health dashboard is disabled in Micro mode."*).
- **Lightweight mode** — Display only the 3 dimensions computed in Lightweight (spec §13.2): `test_pass_rate`, `review_findings`, `git_hygiene`.
- **Full mode** — Display all 8 dimensions.

If `config.yaml` specifies `health.disabled_dimensions`, also exclude those from the displayed set.

Display the active health dimensions as a compact dashboard (Full-mode example):

```
HEALTH {overall}/10
  requirements_coverage:  {score}
  test_pass_rate:         {score}
  design_debt:            {score}
  review_findings:        {score}
  complexity_budget:      {score}
  traceability:           {score}
  git_hygiene:            {score}
  ai_integrity:           {score}
```

Flag any dimension below 7/10 with a warning marker.

### Step 6 — Git State

Display git-related information:

```
GIT
  Current branch:   {branch}
  Sprint branch:    gse/sprint-{NN}/integration

  Active worktrees:
    ✓ sprint-{NN}-feat-{name}    active    0 uncommitted   TASK-{ID}
    ◉ sprint-{NN}-feat-{name}    paused    3 uncommitted   TASK-{ID}
    ★ sprint-{NN}-fix-rvw-{ID}   ready     0 uncommitted   TASK-{ID}

  Merge queue:
    gse/sprint-{NN}/feat/{name}  reviewed  no conflicts    ready
    gse/sprint-{NN}/fix/rvw-{ID} reviewed  no conflicts    ready

  Stale branches: {none | list of branches not touched in >2 sprints}
  Main status: clean, tagged v{X.Y.Z}
```

#### `--branches` flag

If `--branches` is specified, show all `gse/*` branches with detailed information:

```
BRANCHES
  Active feature branches:
    gse/sprint-{NN}/{type}/{name} — TASK-{ID} ({status})
  
  Stale branches (not touched in >2 sprints):
    {branch} — last commit: {date} ({N} sprints ago)
```

#### `--worktrees` flag

If `--worktrees` is specified, show detailed worktree information:

```
WORKTREES
  .worktrees/sprint-{NN}-{type}-{name}
    Branch:     gse/sprint-{NN}/{type}/{name}
    Task:       TASK-{ID} ({title})
    Status:     {clean/uncommitted changes}
    Uncommitted: {N} files
```

Run `git worktree list` and cross-reference with `backlog.yaml` TASK entries.

#### `--decisions` flag

If `--decisions` is specified, show, from `.gse/decisions.md`:

```
WAITING FOR YOU ({N})
  {DEC-id} | {Date} | {Decision} | recommended: {option} | ask again: {Review trigger, or "now"}

DECIDED BY THE AGENT UNDER DELEGATION ({N}) — delegation level: {decisions.delegate_gates}
  {DEC-id} | S{NN} | {Date} | {Decision} | chosen: {Chosen} | reviewed: {kept | reopened | not yet}

DECISIONS (last 10)
  {Date} | {Tier} | {Type} | {Decision} | {Decided by} | {Rationale}
```

*(columns mirror the authoritative DEC- fields of `gse-one/src/templates/decisions.md`)*

- **WAITING FOR YOU** — every entry with `Status: pending` (a Gate left without an answer, or reopened at the delivery review), oldest first. Hidden when there is none.
- **DECIDED BY THE AGENT UNDER DELEGATION** — every entry of the current sprint with `Decided by: agent (delegated)`, plus the entries of earlier sprints that carry no `Reviewed:` line. Hidden when there is none. They return to the user at `/gse:deliver` Step 1.7 — Delegated Decisions Review; the user can also ask to reopen one at any time.
- A Gate-tier entry with plain `Decided by: agent` is shown in the last block with the mark `⚠ no answer recorded` (neither the user nor a delegation answered it — orchestrator — Gate Answer Invariant).

Then, when `.gse/decisions-auto.log` exists, show its last 10 lines as they are, under the heading `AUTO-TIER (last 10)` (the compact log of the decisions the agent took alone — spec §11.3 — Auto Decisions). When the file does not exist, show nothing more.

### Step 6.5 — Open Items (pedagogical visibility)

Synthesize the project's **unresolved state** from sources that are already present. The goal is to answer two recurring user questions in one place: *"what's still open?"* and *"did I fix that issue?"* — observed verbatim in cross-session feedback. Display only the sections that contain at least one entry.

```
OPEN ITEMS
  Review findings unresolved
    docs/sprints/sprint-{NN}/review.md
      • RVW-{NNN} [HIGH]   {short title}   age: {N} day(s)
      • RVW-{NNN} [MEDIUM] {short title}   age: {N} day(s)

  TASKs not at a terminal status (in-progress / review / fixing / planned)
      • TASK-{NNN}  {status}    {short title}    sprint: S{NN}

  Open Questions awaiting resolution
    docs/intent.md, docs/sprints/sprint-{NN}/*.md (and sprint-{NN+1}/*.md when seeded)
      • OQ-{NNN}  resolves_in: {PLAN|REQS|DESIGN}  {short text}

  Decisions waiting for your answer
    .gse/decisions.md
      • DEC-{NNN}  {short title}   since: {Date}

  Decisions taken under delegation, not yet reviewed
      • DEC-{NNN}  {short title}   chosen: {option}   sprint: S{NN}

  Worktrees not aligned with current git state
      • {path}    {OK | CHANGED | DIRTY | MISSING | LOST}

  Hotfixes / patches applied since last DELIVER
    git log $(git describe --tags --abbrev=0 --match 'v*' main)..main --grep='^fix' --oneline
```

Sourcing rules (read-only, deterministic — no inference):
- **Findings**: parse `docs/sprints/sprint-{NN}/review.md` for RVW-NNN entries whose `status` is not `fixed`. A finding kept open by an acceptance DEC- stays listed, with its DEC- id when one cites it.
- **TASKs**: filter `backlog.yaml` items where `status ∈ {planned, in-progress, review, fixing}` AND `sprint == current_sprint`.
- **Open Questions**: scan `## Open Questions` blocks in `docs/intent.md`, the current sprint's artefacts, and the seeded files of the next sprint folder when one exists (`status: seeded` — pending questions carried over by `/gse:compound` Step 4.5 — Sprint Consolidation); report entries with `status: pending`. A question carried over keeps its OQ id: list it once.
- **Decisions waiting**: the DEC- entries of `.gse/decisions.md` with `Status: pending`.
- **Delegated, not reviewed**: the DEC- entries with `Decided by: agent (delegated)` and no `Reviewed:` line (same reading as the `--decisions` flag).
- **Worktrees**: cross-reference `git worktree list` with `backlog.yaml` TASK branches (same logic as `--worktrees` flag, but summarised to one line per worktree).
- **Hotfixes since deliver**: list the commits on `main` since the last `v*` tag whose subject starts with `fix`: `git log $(git describe --tags --abbrev=0 --match 'v*' main)..main --grep='^fix' --oneline`. When no `v*` tag exists, the section is empty.

When all seven sections are empty, display: `OPEN ITEMS — none. State is consistent.` This positive confirmation is itself pedagogically valuable: it tells the user there is nothing hidden in the corners.

This step is **purely a read of existing files** — it does not modify state, does not call other activities, and adds no Gate. It is the most reliable answer to *"where do I stand?"* and replaces ad-hoc "where are we?" exchanges with a single deterministic snapshot.

### Step 7 — Recommendations

Based on current state, suggest next actions:

- If tasks are in-progress: "Continue with `/gse:produce`"
- If tasks are in `review`: "Ready for `/gse:review`"
- If all tasks `done` or `reviewed`: "Ready for `/gse:deliver`"
- If stale sprint detected ({N} sessions without progress > `lifecycle.stale_sprint_sessions`): "Sprint has had {N} sessions without progress — consider `/gse:go`"
- If health score below 7/10: "Health is low — consider addressing {worst dimension}"
