---
name: "gse-plan"
description: "Select backlog items for sprint, create/update sprint plan in `.gse/plan.yaml`. Cross-cutting — callable at any abstraction level."
---


# GSE-One Plan — Planning

Arguments: $ARGUMENTS

## Options

| Flag / Sub-command | Description |
|--------------------|-------------|
| (no args)          | Default to `--strategic` if no sprint exists, `--tactical` otherwise |
| `--strategic`      | Sprint-level planning: select items from pool, create `.gse/plan.yaml` |
| `--tactical`       | Task-level planning: reorder, adjust scope, refine within active plan |
| `--help`           | Show this command's usage summary |

## Prerequisites

Before executing, read:
1. `.gse/backlog.yaml` — all work items (pool and sprint-assigned)
2. `.gse/status.yaml` — current sprint number and lifecycle state
3. `.gse/profile.yaml` — user preferences (decision involvement, preferred verbosity)
4. `.gse/config.yaml` — project configuration (complexity budget, GitHub settings)
5. `.gse/plan.yaml` — existing living plan for the current sprint (if any)

## Workflow

> **Workflow structure note.** `/gse:plan` exposes two disjoint modes (Strategic Planning via `--strategic`, Tactical Planning via `--tactical`). Each mode defines its own Step sequence (`#### Step 0..N`), numbering resets per mode. The user invokes exactly one mode per call. This **multi-mode `### Mode → #### Step N` structure** is shared with `/gse:backlog`, `/gse:collect`, `/gse:learn`; see CLAUDE.md — §Activity structural conventions for the full catalog.

### Strategic Planning (`--strategic`)

Used to create a new sprint by selecting items from the backlog pool.

#### Step 0 — Open Questions Gate (activity-entry scan, spec P6)

Before selecting items or creating the plan, scan for pending Open Questions (`OQ-`) whose `resolves_in: PLAN`.

1. **Enumerate sources** — list `docs/intent.md` (always), `docs/sprints/sprint-{NN}/*.md` for the current sprint if it exists, and the seeded files of the next sprint (`docs/sprints/sprint-{NN+1}/*.md` with `gse.status: seeded`, written by `/gse:compound` Step 4.5 — Sprint Consolidation — they carry the still-pending questions).
2. **Parse `## Open Questions`** sections across those files. Extract entries where `status: pending` AND `resolves_in: PLAN`.
3. **If zero matches** → skip this step, proceed to Step 0.4 — Advisor Tickets.
4. **If ≥ 1 match** → enter the Open Questions Gate. Behavior depends on `profile.yaml → dimensions.decision_involvement`:

   - **`autonomous`**: the agent generates proposed answers using intent + project profile + GSE conventions. Low-impact questions (`impact: behavioral` | `cosmetic`) are applied as Inform-tier, resolutions recorded with `answered_by: agent`. High-impact questions (`impact: scope-shaping` | `architectural`) are escalated to a Gate for explicit user validation.

   - **`collaborative`** (default): per-question Gate — agent proposes answer + rationale + consequence horizons (P8). User validates or modifies. If ≥ 3 questions, batch by theme (e.g., *users & data / domain model / UX & output*) for readability. `answered_by: user` after confirmation.

   - **`supervised`**: each question is a neutral Gate — no pre-answer. User provides the answer directly. `answered_by: user`.

5. **Record resolutions** — for each resolved question:
   - Update the origin artefact's `## Open Questions` entry **in place**: set `status: resolved`, fill `resolved_at`, `resolved_in: PLAN`, `answer`, `answered_by`, `confidence` (P15 tag), `traces`.
   - If the resolution is substantial (`impact: scope-shaping` or `impact: architectural`), create a `DEC-NNN` in `.gse/decisions.md` with `traces.derives_from: [OQ-NNN]` and a short rationale.

6. **Scope-shaping propagation** — for any question resolved with `impact: scope-shaping`, refresh `backlog.yaml` task sizings affected by the resolution. If an assigned sprint exists and the change would push the plan over budget, raise a tactical replan notice (Inform-tier).

7. Proceed to Step 0.4 (Advisor Tickets), Step 0.5 (Previous Sprint Analysis, if applicable), Step 0.7 (Alignment Report, if any), then Step 1 (Present Pool).

#### Step 0.4 — Advisor Tickets (external advisor, once per sprint)

**Runs for every sprint, the first one included**, whatever the outcome of Step 0.

An **external advisor** — a trainer, a mentor, an expert reviewer — never writes in the project: they open GitHub issues labelled **`gse-advisor`** on the project's repository. They advise; the user decides. This step is where those tickets are studied, once per sprint, at the opening of the next sprint (spec §12.3 — Unified Backlog, "External advisor tickets").

1. **Fetch** — only when the `origin` remote is on GitHub and `gh auth status` succeeds:
   `gh issue list --label gse-advisor --state open --json number,title,body,url,author,createdAt --limit 50`.
   Otherwise (no GitHub remote, `gh` missing or signed out, offline): one Inform line — *"Advisor tickets not checked: <reason>."* — and go on. This step never blocks the activity.
2. **Keep the new ones** — drop the issues already linked to a backlog item (`github_issue` equal to the issue number, in `backlog.yaml` or `backlog-archive.yaml`). Zero new tickets → skip silently (no question).
3. **One grouped Gate for all of them** — whatever the number of tickets, a single question. For each ticket: number, title, advisor (author login), a one-line summary of the body, and the agent's recommendation with its consequence (P8). Options per ticket: **Accept into this sprint** / **Keep in the pool** / **Decline** (a one-line reason is required) — plus *Discuss* for the whole question. *"As recommended"* answers every ticket at once. With `profile.yaml → dimensions.decision_involvement: supervised`, present the tickets without a recommendation. Never decide on the user's behalf, even with `autonomous`: an advisor ticket is advice to the user, so the decision is always theirs. Cost: one question per sprint, only when the advisor left tickets.
4. **Apply** —
   - *Accept* → create a TASK (Add Mode rules of `/gse:backlog`): `origin: advisor`, `origin_ref: <issue URL>`, `github_issue: <number>`, title and description from the issue, `sprint: null` for now — Step 2 selects it into this sprint like any pool item (it counts against the budget). Record a `DEC-NNN` (*"Advisor ticket #N accepted into sprint NN"*).
   - *Keep in the pool* → the same TASK with `sprint: null`; it shows in the pool of later sprints and is not asked again.
   - *Decline* → no TASK; record a `DEC-NNN` with the reason.
5. **Answer the advisor on GitHub** — `gh issue comment <N> --body "<decision> — <reason or TASK id>, sprint NN (GSE-One)"`; for *Decline*, also `gh issue close <N> --reason "not planned"`. Accepted tickets are closed by `/gse:deliver` when their TASK is delivered. If a `gh` call fails, say so in one Inform line and keep the local decision.


#### Step 0.5 — Previous Sprint Analysis (Sprint N+1 only)

Runs only if a delivered sprint exists: `status.yaml.current_sprint >= 1` AND `plan.yaml.status == completed`. Until Step 5 increments the counter, `{NN}` is `current_sprint` — the sprint just closed (same reading as Step 0 and Step 0.7).

1. **Velocity calibration** — Read the closed sprint's archive from `docs/sprints/sprint-{NN}/plan-summary.md`:
   - How many complexity points were planned vs delivered?
   - Use actual velocity to calibrate this sprint's budget (Inform tier)
   - Example: "Last sprint you planned 10 points and delivered 8. I recommend a budget of 8 for this sprint."

2. **Carryover detection** — Check `backlog.yaml` for every TASK with `sprint: {NN}` whose status is not `delivered` (`deferred`, `in-progress`, `planned`, `review`, `fixing`, …):
   - Present unfinished tasks: "These tasks were not completed in sprint {NN}. Include them in this sprint?"
   - Gate decision per task: Include / Return to pool / Discard / Discuss

3. **Decisions waiting for this sprint** — search `.gse/decisions.md` for entries with `Status: pending` whose `Review trigger` names the opening of this sprint: the delegated decisions that the user reopened at `/gse:deliver` Step 1.7 — Delegated Decisions Review. Present them in one grouped Gate (per decision: the options, with the one that was applied marked; **Keep** / **Change to another option** / **Discuss**). *Keep* → `Status: accepted`, `Decided by: user`. *Change* → the same, plus `supersedes` on the new entry, `Status: superseded` on the delegated one, and a pool TASK for the rework, which Step 2 can select. None → no question.

#### Step 0.6 — Coach Sprint-Promotion Analysis (Sprint N+1 only)

Same gate as Step 0.5 (a delivered sprint exists). After the raw velocity and carryover signals are collected, the orchestrator invokes the **coach agent** with `moment: sprint promotion (/gse:plan --strategic)` (per coach.md Invocation contract, design §5.17). The coach activates axes 3, 4, 5, and 8 (`sprint_velocity`, `workflow_health`, `quality_trends`, `sustainability`) to produce retrospective cross-sprint analysis. This complements the velocity calibration of Step 0.5 by drawing on the `workflow_observations[]` ledger (summarized entries from previous sprints) for deeper trend detection. Coach outputs (bounded by `config.yaml → coach.max_advice_per_check`, default 3) are surfaced as Inform-tier recommendations to the user before the pool is presented. If nothing meaningful surfaces, this step is silent.

#### Step 0.7 — Alignment Report (Inform, Sprint N+1 only)

If the sprint just closed has an alignment report (`docs/sprints/sprint-{NN}/alignment.md`, written by `/gse:compound` Step 4.5 — Sprint Consolidation), display its `## Summary`, any problem listed under `## Requirements ↔ Tests`, and the `## REQ id guard` line — a few lines, in plain language for beginners (e.g., *"8 requirements are active; REQ-005 Export CSV has no test yet."*). Inform only — no Gate, no question; problems can be picked up as pool items in Step 1. No file (Lightweight mode, compound skipped) → silent.

#### Step 1 — Present Pool

Display all items in the pool (including any carryover from Step 0) with their metadata:

```
Backlog Pool — 8 items available
────────────────────────────────
  TASK-010 [code]        ◌  Add rate limiting middleware          complexity: ?
  TASK-011 [design]      ◌  Design notification system            complexity: ?
  TASK-012 [requirement] ◌  Define admin role permissions          complexity: ?
  TASK-013 [code]        ◌  Implement webhook handler              complexity: ?
  TASK-014 [test]        ◌  Write integration tests for auth       complexity: ?
  TASK-015 [doc]         ◌  Document API endpoints                 complexity: ?
  TASK-016 [code]        ◌  Add CSV export feature                 complexity: ?
  TASK-017 [design]      ◌  Design plugin architecture             complexity: ?
```

#### Step 2 — Complexity Assessment

For each candidate item, estimate its complexity in points (the P10 unit: one point ≈ one pair-session hour, indicative):

- **New work** — add the cost of each action the item involves, from the cost table of spec §8.1 — Concept (typically 1-6 points per item). Pick a value inside each range from the project context.
- **Maintenance work** (refactoring, tests, docs, renaming, bug fixes) — use the Cost Assessment Grid for Maintenance Work (spec Appendix B): 0 (trivial) to 5 (structural impact).

**S / M / L is a reading aid, not a second scale.** Show it next to the points when it helps the user: **S** = 0-1 point, **M** = 2-3 points, **L** = 4 points or more (consider splitting). The points are what is recorded and counted.

**Present the estimates as Inform** (spec §8.1 — Concept: the agent "presents the estimate as an Inform-tier decision"). Show one line per item with its points and the cost lines behind them, end with *"Tell me if an estimate looks wrong and I will change it."*, then continue to Step 3 — Select Sprint Items without waiting for an answer. Do not open a Gate on the estimates. If the user corrects an estimate, now or later in the planning, apply the new value and recompute the totals.

#### Step 3 — Select Sprint Items

Based on user's decision involvement preference:
- **Autonomous**: Agent selects items up to the complexity budget, presents for approval
- **Collaborative**: Agent proposes a selection, user adjusts
- **Supervised**: User selects items, agent validates feasibility

**Shared-file hint (Inform-tier, non-blocking).** When the selection is firmed up, scan the selected TASKs for shared primary files — sources include each TASK's `description`, `traces.implements` REQ summaries, and (if present) `primary_files` field. If two or more TASKs target the same primary file, surface a brief note before Step 4:

```
ℹ  TASK-{A} and TASK-{B} both touch `{file}`. Plan to integrate them sequentially
   (or merge their scope) to avoid conflicts at REVIEW / DELIVER time.
```

The note carries no PLN-NNN ID, blocks nothing, and does not force a reordering decision. It is purely an early-warning signal: integrate-time conflicts on shared files are predictable at PLAN-time, but only when the reader is prompted to look. The user remains free to ignore. If the scan returns no overlap, the step is silent.

#### Step 4 — Complexity Budget Check (Gate)

Read `config.yaml` → `complexity.budget_per_sprint` (default: 10 points).

Compute total complexity of selected items:
- If total <= budget: proceed
- If total > budget: **Gate** (a decision, not a Hard guardrail: complexity estimates are imprecise by nature — spec P10 — Complexity Budget) —
  ```
  Sprint is over budget ({total}/{budget} points).
  1. Defer lower-priority items to next sprint (recommended)
  2. Split the sprint into two smaller ones
  3. Accept over-budget (increases defect risk, review will flag it)
  4. Discuss
  ```
  The agent MUST NOT silently proceed with an over-budget sprint.

#### Step 5 — Promote to Sprint

For each selected item:
1. Set `sprint: {next_sprint_number}`
2. Set `status: planned`
3. Set `complexity: <integer>` — the points estimated in Step 2 — Complexity Assessment (P10 cost table, typically 1-6; Cost Assessment Grid for Maintenance Work of spec Appendix B for maintenance work, 0 to 5), with any correction the user gave.

Increment sprint number in `status.yaml`.

Reset the three integrity counters for the new sprint (orchestrator — Gate Bookkeeping Invariant): run `python3 "$([ -s .gse/registry ] && cat .gse/registry || cat ~/.gse-one)/tools/counters.py" reset consecutive_acceptances`, then the same command with `pushback_dismissed`, then with `fix_attempts_on_current_symptom`.

**Adopt the seeded folder.** If `docs/sprints/sprint-{NN}/` (the new sprint number) already exists with `gse.status: seeded` files, written by `/gse:compound` Step 4.5 — Sprint Consolidation, it IS this sprint's folder: keep it as-is (do not recreate or overwrite it). Each activity that opens one of its files sets that file's status to `draft`.

> **Note (Meta-2):** sprint promotion is the one activity-local `current_sprint` write — the increment IS the promotion act (all other cursor fields remain orchestrator-maintained, see the v0.53.0 state transition note below).

**Initialize workflow.expected based on project mode:**

| Mode | workflow.expected |
|------|-------------------|
| **Full** | `[collect, assess, plan, reqs, design, preview, tests, produce, review, deliver]` |
| **Lightweight** | `[plan, reqs, produce, deliver]` |
| **Micro** | (no plan.yaml is created in Micro mode) |

Conditional adjustments at PLAN-time:
- If `config.yaml → project.domain ∉ {web, mobile}`, move `preview` to `workflow.skipped` with reason `preview skipped — non-UI domain`. (PREVIEW stays in the baseline sequence per spec §14 but is explicitly skipped when not relevant.)
- `fix` is **not** in `workflow.expected` initially; it is inserted after `review` if review produces HIGH or MEDIUM findings (recorded when review completes — same threshold as spec §14 LC02 and design §10.1).
- An activity that does not apply (e.g., `design` for a trivial structure) is moved at runtime to `workflow.skipped` with a reason — the baseline sequences above are never forked into ad-hoc variants.

LC03 activities (`compound`, `integrate`) are tracked in `status.yaml`, not in this sprint's `plan.yaml`.

#### Step 6 — Git Integration

1. **Create sprint integration branch**: `gse/sprint-{NN}/integration` from `main`
2. **Assign branch names** to each task:

| Artefact Type | Branch Pattern |
|--------------|----------------|
| `code`       | `gse/sprint-{NN}/feat/{short-name}` |
| `test`       | `gse/sprint-{NN}/test/{short-name}` |
| `fix`        | `gse/sprint-{NN}/fix/{short-name}` |
| `design`     | `gse/sprint-{NN}/docs/{short-name}` |
| `doc`        | `gse/sprint-{NN}/docs/{short-name}` |
| `config`     | `gse/sprint-{NN}/chore/{short-name}` |

3. **Update TASK entries** in `backlog.yaml` with:
   ```yaml
   git:
     branch: "gse/sprint-02/feat/rate-limiting"
     branch_status: planned  # null | planned | active | merged | deleted
   ```

4. **Record branch name on each task** in `plan.yaml.tasks[].branch` for quick lookup during PRODUCE.

Note: Branches are NOT created yet — only named. They are created when production starts on each task.

#### Step 7 — Persist Plan

Initialize `.gse/plan.yaml` from the `plan.yaml` template (`plugin/templates/plan.yaml` — authoritative schema). Set the following fields from the planning session:

- `id`: next PLN-NNN artefact ID
- `sprint`: current sprint number (from `status.yaml.current_sprint`)
- `mode`: selected lifecycle mode
- `status`: `active` (set after user approval Gate)
- `goal`: user-provided sprint goal
- `tasks[]`: selected items with `id`, `order`, `complexity`, `branch` (from Step 6)
- `budget.total`: sum of selected task complexity (must not exceed `config.yaml complexity.budget_per_sprint`)
- `budget.consumed`: 0, `budget.remaining`: same as total
- `workflow.expected`: activity sequence for the mode (see spec §14 — Standard Activity Groups (Lifecycle Phases) for per-mode lists)
- `workflow.completed`: pre-populate with COLLECT, ASSESS if already ran in LC01 + current PLAN
- `workflow.active`: `reqs` (next activity after PLAN in both Full and Lightweight)
- `workflow.pending`: remaining activities from expected minus completed minus active
- `workflow.skipped`: conditional skips (e.g., preview if not web/mobile)
- `coherence`: initialize with `last_evaluated: {now}`, empty `scope_changes` and `alerts`
- `risks[]`: optional, from user input during planning
- `created`, `updated`: current ISO 8601 timestamp

**workflow.completed initialization:**
- Pre-populate with COLLECT and ASSESS if LC01 already ran. Read their timestamps from `status.yaml.activity_history` (authoritative source). Rule: Step 5 has already incremented `current_sprint`, so filter on the **pre-increment** value (`current_sprint - 1`, the sprint just closed, or `0` for the first sprint) and keep only entries completed after the last `deliver` entry — these are the LC01 activities of the new sprint. If the history is empty or the entry is missing (e.g., migrated project), fall back to `status.yaml.last_activity_timestamp` for the last recorded activity and leave older entries with `completed_at: null`.
- Always append the current PLAN activity as completed.
- Reset `status.yaml.activity_history` to `[]` for the new sprint (the prior sprint's history is archived in the previous `plan-summary.md`).

**workflow.active:** Set to the next expected activity after PLAN — `reqs` in both Full and Lightweight modes. (Micro mode does not use `plan.yaml`.)

Present the plan for user approval (Gate). Set `status: active` once confirmed.

> **State transition note (v0.53.0):** `status.yaml` cursor fields (`last_activity`, `last_activity_timestamp`, `current_phase`) are maintained **centrally by the orchestrator** after the activity closes — see `plugin/agents/gse-orchestrator.md` — section "Sprint Plan Maintenance", and `gse-one-implementation-design.md` §10.1 — Sprint Plan Lifecycle. Activities no longer write cursor fields directly, to avoid authority ambiguity with the central protocol. Activity-local state (backlog updates, activity_history reset, plan.yaml initialization) remains authored here.

### Tactical Planning (`--tactical`)

Used to adjust an existing sprint without changing its scope fundamentally. Operates on `.gse/plan.yaml`.

#### Step 1 — Show Current Sprint State

Read `.gse/plan.yaml` and display:
- Goal, mode, and budget (total / consumed / remaining)
- Tasks with their order, complexity, and current status (from `backlog.yaml`)
- Current workflow position: `active` activity, `pending` queue, `completed` history
- Active coherence alerts, if any

#### Step 2 — Available Actions

- **Reorder** — Change execution priority of planned items (`plan.yaml.tasks[].order`)
- **Split** — Break a large item into smaller sub-tasks (update both `backlog.yaml` and `plan.yaml.tasks`)
- **Defer** — Move an item back to pool (remove from `plan.yaml.tasks`; in `backlog.yaml` set `status: deferred` and `sprint: null`)
- **Add** — Pull an item from pool into the sprint (add to `plan.yaml.tasks`, with budget check)
- **Rename branch** — Update a task's `branch` field in both files

#### Step 3 — Apply Changes

Update `.gse/plan.yaml` (tasks, budget, `updated` timestamp) and `.gse/backlog.yaml` (TASK statuses).

If the change alters scope, append an entry to `plan.yaml.coherence.scope_changes`:

```yaml
scope_changes:
  - timestamp: "{iso8601}"
    trigger: tactical-replan
    description: "{what changed}"
    budget_impact: "{+/- N pts}"
```

Re-run the complexity budget check after any additions. If over budget, present the Gate of Strategic Step 4 — Complexity Budget Check (Gate).

### Notes

- `.gse/plan.yaml` is the **single source of truth** for sprint planning state. `backlog.yaml` remains the authority for TASK data.
- The orchestrator maintains `plan.yaml` (workflow, budget, coherence) at every activity transition — see the Plan Update Protocol in the orchestrator.
- At DELIVER, a read-only snapshot is archived to `docs/sprints/sprint-{NN}/plan-summary.md` and `plan.yaml.status` is set to `completed`.
