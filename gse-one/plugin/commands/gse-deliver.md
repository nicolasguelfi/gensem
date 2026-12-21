---
name: "gse-deliver"
description: "Merge feature branches, tag release, cleanup. Triggered by /gse:deliver."
---


# GSE-One Deliver — Delivery

Arguments: $ARGUMENTS

## Options

| Flag / Sub-command | Description |
|--------------------|-------------|
| (no args)          | Deliver all completed tasks for the current sprint |
| `--dry-run`        | Show merge plan without executing |
| `--skip-tag`       | Skip version tagging |
| `--skip-cleanup`   | Skip branch and worktree cleanup |
| `--help`           | Show this command's usage summary |

## Prerequisites

Before executing, read:
1. `.gse/status.yaml` — current sprint and lifecycle state
2. `.gse/config.yaml` — git strategy, `tag_on_deliver`, `cleanup_on_deliver`, `post_tag_hook`, `backup_retention_days`
3. `.gse/backlog.yaml` — all tasks and their statuses (must all be `done`, `reviewed`, or `delivered`)

## Workflow

### Step 0.0 — Delivery Map (pedagogical preview)

Before any check or Gate, display once a short map of what `/gse:deliver` will do, with each step's **default behaviour** drawn from `config.yaml`. Goal: the user knows what to expect, sees the defaults, and recognises each subsequent Gate as a documented step rather than an unexpected interruption.

```
DELIVERY MAP
  Step 1 — Pre-flight (review status, conflicts, uncommitted, REQ→TST coverage, open HIGH findings)
  Step 1.5 — Test evidence per TASK + declared test levels (spec §9.3.1)
  Step 1.7 — Review of the decisions the agent took under delegation (only if there are any)
  Step 2 — Merge features into integration branch — default: {merge_strategy_default}
  Step 3 — Merge integration into main — default: merge --no-ff
  Step 4 — Tag release — default: {tag_on_deliver}
  Step 4.5 — Post-tag hook — {post_tag_hook or "none configured"}
  Step 5 — Cleanup feature branches and worktrees — default: {cleanup_on_deliver}
  Step 6 — Release notes
  Step 8 — Cleanup backup tags older than {backup_retention_days}d
  Step 9 — Finalize (snapshot plan, refresh health, regenerate dashboard)

  Gates you may see: pre-flight blockers (uncommitted, missing tests),
  merge-strategy confirmations, conflict resolution. Each Gate has a
  default — pressing the recommended option moves forward.
```

For beginners (P9), substitute jargon with plain language: *"Delivery has 9 steps. I'll combine your work into the main branch, tag a version, and clean up. I'll ask you to confirm choices for merging and tagging — the suggested option is usually the right one."*

This map is **purely informational** — it asks nothing of the user, blocks nothing, and does not duplicate any later Gate. Skip the map only when `--dry-run` is set (the dry-run output is itself a delivery map). Rationale: in observed sessions, users perceived the 5-7 sequential Gates as chattiness because they had no upfront framing; this single block reframes the same Gates as steps in a known process.

### Step 0 — Safety: Backup Tags

Before any destructive operation, create **three classes of backup tags**, aligned with spec §10.6 and design §5.15:

**Tag class 1 — merge reversal** (created BEFORE the merge into the integration branch):

```bash
git tag gse-backup/sprint-{NN}-pre-merge-{type}-{name} $(git rev-parse gse/sprint-{NN}/integration)
```

This tags the **integration branch ref** at its state before each merge. To revert a problematic merge:
```bash
git checkout gse/sprint-{NN}/integration && git reset --hard gse-backup/sprint-{NN}-pre-merge-{type}-{name}
```

**Tag class 2 — branch recovery** (created BEFORE each feature branch is deleted in Step 5 cleanup):

```bash
git tag gse-backup/sprint-{NN}-{type}-{name}-deleted $(git rev-parse gse/sprint-{NN}/{type}/{name})
```

This tags the **feature branch ref** at its last commit. To recreate an accidentally-deleted feature branch:
```bash
git checkout -b gse/sprint-{NN}/{type}/{name} gse-backup/sprint-{NN}-{type}-{name}-deleted
```

**Tag class 3 — main-merge reversal** (created at the start of Step 3 — Merge Sprint into Main, BEFORE the merge into `main`):

```bash
git tag gse-backup/sprint-{NN}-pre-main-merge $(git rev-parse main)
```

This tags **`main`** at its state before the sprint delivery merge — the highest-stakes operation of the cycle. To undo the delivery merge:
```bash
git checkout main && git reset --hard gse-backup/sprint-{NN}-pre-main-merge
```

All three tag classes are retained for 30 days by default (configurable via `config.yaml → git.backup_retention_days`). Cleanup happens at the next `/gse:deliver` (see Step 8 — Cleanup Backup Tags).

This ensures rollback is always possible.

### Step 1 — Pre-flight Checks

Verify delivery readiness:

1. **Review status** — Check that all sprint TASKs are ready for delivery (`backlog.yaml` TASK `status: reviewed` or `status: done` — both are terminal "ready to merge" statuses per spec §12.3 Status lifecycle). If any task has `status: in-progress`, `status: planned`, `status: review`, or `status: fixing`:
   - Report: "Task TASK-{ID} is not complete (status: {status})."
   - Present Gate: **Wait** / **Deliver partial** / **Override — deliver anyway** (for `review` or `fixing` only: the user gives a one-sentence reason, recorded as a DEC- naming the guardrail; the unreviewed TASK is listed in the release notes — orchestrator — Blocks and their exits) / **Discuss**
   - **Deliver partial** — only the ready TASKs are delivered; every remaining TASK of the sprint is set to `status: deferred` in `backlog.yaml` (keeping `sprint: {NN}`), so `/gse:plan --strategic` Step 0.5 — Previous Sprint Analysis proposes it as carryover.
   - **Lightweight exception — `status: review` is expected, not incomplete.** Lightweight has no `/gse:review`, so a produced TASK can only be at `review` when it reaches DELIVER. In Lightweight mode, do NOT report or Gate a TASK at `status: review`: it is a delivery candidate, and Step 1.6 — Minimal Integrity Pass is what moves it to `reviewed`. The Gate above still applies in Lightweight to `in-progress`, `planned` and `fixing`.

2. **Merge conflict detection** — For each feature branch, check for conflicts:
   ```
   git merge-tree $(git merge-base gse/sprint-{NN}/integration gse/sprint-{NN}/{type}/{name}) gse/sprint-{NN}/integration gse/sprint-{NN}/{type}/{name}
   ```
   Report any conflicts found with affected files.

3. **Uncommitted changes** — For each active worktree, check for uncommitted work:
   - If uncommitted changes exist: report and present Gate: **Commit** / **Stash** / **Discard** / **Discuss**

4. **Requirements coverage (REQ→TST traceability)** — For each REQ- **added or changed in this sprint** in `docs/sprints/sprint-{NN}/reqs.md` (its `**Since:**` or `**Changed:**` bullet names sprint {NN}; `retired` REQs are skipped), verify that at least one TST- artefact validates it (`**Validates:**` bullet, or `**Implements:**` in older files). Look for TSTs in every sprint, not only this one: a TST stays in the sprint where it was written (`docs/sprints/sprint-*/test-strategy.md` and `tests/`, and `docs/archive/sprint-*/`). REQs carried over unchanged from earlier sprints are not checked here — the end-of-sprint check covers them (`/gse:compound` Step 4.5 — Sprint Consolidation). If the file has no `**Since:**` bullet at all (older format), check every active REQ it contains:
   - **Waived REQ** — a REQ carrying `- **Tests:** waived — DEC-NNN (<reason>)` (a recorded decision accepts it as verified without a dedicated test) is not "uncovered": skip it, no question.
   - **Uncovered REQ with priority `must`** → **Hard guardrail: block delivery.** Report: "Requirement REQ-{NNN} ({description}) has no test covering it. Tests must be written before delivery." For beginners: "One of the things the app should do hasn't been verified yet. I need to add a check for it first." Gate: **Add the test now** (default) / **Override — proceed anyway** (the user gives a one-sentence reason, recorded as a DEC- naming the guardrail; orchestrator — Blocks and their exits) — the requirement is delivered untested and listed as a known limit in the release notes / **Discuss**. When the override is taken, also write the waiver on the REQ in `reqs.md`, just before its `**Traces:**` bullet: `- **Tests:** waived — DEC-NNN (<the user's one-sentence reason>)`, citing the DEC- just recorded — no extra question. Later sprints (this item, and `/gse:compound` Step 4.5 — Sprint Consolidation, `project-audit.py` Check 16) then treat the REQ as covered by that decision instead of asking again.
   - **Uncovered REQ with priority `should` or `could`** → **Soft guardrail: warn.** Report: "Requirement REQ-{NNN} has no test. This is acceptable but noted." Add a RVW- finding.
   - **All must-priority REQs covered** → Proceed.

5. **Open HIGH findings (safety net)** — For each TASK about to be delivered, list the HIGH findings in the sprint `review.md` files that are still `status: open` and are NOT traced by an acceptance DEC (a Gate DEC in `.gse/decisions.md` whose `Traces:` cites that RVW and whose decision is to deliver with it open — see `/gse:fix` Step 6 — Finalize). Such a finding means the TASK reached `reviewed`/`done` without a human decision on a serious problem (e.g., a TASK closed by an older plugin version, or a manual status edit). For each one present a Gate:
   - **Fix first** — stop delivery for this TASK and recommend `/gse:fix --finding RVW-NNN`.
   - **Accept the risk** — record the acceptance DEC (same format as in `/gse:fix` Step 6 — Finalize), then continue.
   - **Discuss**
   Never deliver over an open HIGH finding without one of these explicit choices (P4 — Human-in-the-Loop: silence is not consent).

### Step 1.5 — Test Execution Evidence

For each TASK in the sprint that implements at least one must-priority REQ (via `traces.implements` in `backlog.yaml`), read `test_evidence.status` (per §12.3 Backlog schema):

**Guardrail 1 — Unexecuted tests before DELIVER** (per spec §9.3.1).

- **`test_evidence.status: pass`** → Proceed silently.
- **`test_evidence.status` in `{absent, fail, skipped}`** → **Hard guardrail: block delivery.** Present Gate with 4 options:
  1. **Run tests now** (recommended default) — invoke `/gse:tests --run` inline for the affected TASKs; re-read evidence; re-evaluate guardrail. If evidence becomes `pass` for all, Proceed.
  2. **Deliver partial** — deliver only the TASKs whose REQs have `test_evidence.status: pass`; the others stay in the sprint, move to `pool`, or get re-planned (user choice). Requires DEC- documenting the partial scope.
  3. **Reclassify as spike / deferred** — the TASK is reclassified (`artefact_type: spike` or moves to pool with `priority: could`), requires DEC- documenting the justification.
  4. **Discuss** — explain the implications at the user's expertise level (P9).

  For beginners: *"Before I can deliver, I need to verify that what you asked for actually works. Some tests haven't run yet. Should I run them now?"*

**Guardrail 2 — Unexecuted test strategy** (per spec §9.3.1).

Read `docs/sprints/sprint-{NN}/test-strategy.md` if it exists. Identify **declared test levels** by scanning H2 sections (`## Unit Tests`, `## Integration Tests`, `## E2E Tests`, `## Policy Tests`); a level is *declared* if its H2 section contains at least one `### TST-NNN` entry. Then list all `TCP-` campaign reports in `docs/sprints/sprint-{NN}/test-reports/` and determine **covered levels** — a level is *covered* if at least one `TCP-` campaign executed at least one TST- entry of that level (cross-reference each TST's declared level — the per-TST **Level** bullet in the single strategy document, or the `level:` frontmatter field for standalone TST files; see the `sprint/tests.md` ID-convention note).

- **All declared levels covered** → Proceed silently.
- **At least one declared level has no `TCP-` covering it** → **Hard guardrail: block delivery.** Present Gate with 4 options:
  1. **Run the missing level now** (recommended default) — invoke `/gse:tests --run --level <level>` for each uncovered level; re-evaluate guardrail. If all declared levels now have `TCP-` coverage, Proceed.
  2. **Deliver partial** — deliver the sprint without the uncovered level; the uncovered level becomes a backlog item for the next sprint via `/gse:backlog --add`. Requires DEC- documenting the deferred scope.
  3. **Reclassify the level as deferred** — update `test-strategy.md` to mark the level explicitly skipped for this sprint (add an Inform note inside the H2 section). Requires DEC- documenting the justification.
  4. **Discuss** — explain the implications (test-pyramid gap, residual risk of untested level) at the user's expertise level (P9).

  For beginners: *"Your test strategy says we'll also do {level} tests, but no {level} test has actually run this sprint. Should I run them now?"*

**Guardrail 3 — Stale test evidence** (per spec §9.3.1).

- **Stale evidence** (`test_evidence.timestamp` predates latest feature-branch commit) → Soft guardrail: warn, suggest re-running. Non-blocking.

**Sprint test summary (Inform, always shown).** When the three guardrails pass, show one block before going on — no question: *"Tests before delivery: {N} TASKs, {passed}/{total} tests passing in the latest runs, levels run: {levels}, acceptance tests: {n_acceptance} covering {n_req} REQs."* For beginners: *"Everything you asked for has been checked: {n_req} features, all tests pass."* This is the user's checkpoint on test results before the merge question of Step 3.

This step enforces the three canonical Test-Specific Guardrails defined in spec §9.3.1 and the contract of spec §6.3 — Test Execution and Evidence, canonical run step 5 — *"Write `test_evidence` on each covered TASK"*. It is the consumer of the `test_evidence` field and the test-strategy / test-reports coherence check.

### Step 1.6 — Minimal Integrity Pass (Lightweight mode only)

Runs only when the project lifecycle mode is **lightweight** (`.gse/config.yaml`). Full mode is already covered by the complete devil's advocate pass in `/gse:review`; Micro mode is excluded by design (Gate-only tier for throwaway experiments — see spec §13.2 mode comparison).

Lightweight has no REVIEW activity, so this is the only P16 integrity net before the code reaches `main`. Keep it minimal — this is NOT a review.

**Agent call:**
- **Agent and why** — `$([ -s .gse/registry ] && cat .gse/registry || cat ~/.gse-one)/agents/devil-advocate.md` in `delivery-integrity` mode, spawned in a fresh sub-agent context: it must not inherit the reasoning that produced the code.
- **Checks** — the restricted checklist of `## Mode: delivery-integrity` in `plugin/agents/devil-advocate.md` (nothing else).
- **Returns** — at most 5 RVW-NNN `[AI-INTEGRITY]` findings with `perspective: devil-advocate`, to the orchestrator; routed by item 4 below (MEDIUM/LOW land in the release notes).
- **If it cannot be spawned** — run the pass inline AND emit an Inform note (*"[Inform] Devil's advocate pass running inline — sub-agent spawn unavailable on this runtime."*), and record `DA execution: inline-degraded` (item 5), same pattern as `/gse:review` Step 3 — Devil's Advocate.

Steps:

1. **Spawn the devil-advocate in `delivery-integrity` mode** (`"$([ -s .gse/registry ] && cat .gse/registry || cat ~/.gse-one)/agents/devil-advocate.md"`) in a fresh sub-agent context (same isolation contract as review.md Step 3 — inline fallback allowed with the Inform note, execution mode traced).
2. Input: the sprint diff (`git diff main...HEAD --stat` + changed files) and the sprint artefacts.
3. The mode's restricted checklist (see agent file): referenced libraries/packages/APIs actually exist (`pip show` / `npm list` / docs URL), version compatibility, unverified critical assertions (P15 — claims tagged Verified without evidence, or untagged critical claims). Maximum 5 findings, most critical first.
4. **Routing:** HIGH findings → Gate before proceeding to Step 2 (*Fix now / Accept the risk — recorded as a DEC- / Discuss*). MEDIUM/LOW findings → Inform, appended to the release notes (Step 6).
5. Record `DA execution: isolated | inline-degraded` alongside the findings.
6. **Close the review status.** Once no HIGH finding is left undecided (none found, each fixed, or each accepted as a recorded DEC-), set every sprint TASK at `status: review` to `status: reviewed` with `completed_at: {timestamp}` in `backlog.yaml`, and commit. This is the Lightweight equivalent of the `review → reviewed` transition that `/gse:review` performs in Full mode; a TASK is never left at `review` when Step 2 — Merge Features into Sprint Branch starts.

### Step 1.7 — Delegated Decisions Review

A Gate that the agent answered under a delegation (`decisions.delegate_gates`, or a "you decide" of the user at that Gate — orchestrator — Gate Answer Invariant) returns to the user here, once per sprint, before any merge.

1. **Search** — in `.gse/decisions.md`, the DEC- entries with `Decided by: agent (delegated)` and no `Reviewed:` line — those of this sprint, and those of earlier sprints left unreviewed (`grep -n 'agent (delegated)' .gse/decisions.md`).
2. **None** — continue silently: no question, no Inform line.
3. **One or more** — list them (id, title, the option chosen, the options set aside in a few words), then **one grouped Gate**: **Keep all** (default) / **Reopen some** (the user names the ids) / **Discuss**. This Gate is never delegated.
4. **Record** —
   - a kept entry gets `- **Reviewed:** {date} — kept`;
   - a reopened entry gets `- **Reviewed:** {date} — reopened (DEC-MMM)`, and DEC-MMM is created with the same question and options, `Status: pending`, `Review trigger: opening of sprint {NN+1}` and `Traces: derives_from: [DEC-NNN]`. Nothing is undone in the sprint being delivered: `/gse:plan --strategic` Step 0.5 — Previous Sprint Analysis presents the reopened decision, and a change of option becomes work of the next sprint;
   - **no answer** — mark nothing. The review stays due: the list is shown again at the next `/gse:deliver` and under *Open Items* of `/gse:status`. It does not block the delivery by itself; the Gates that follow still apply.

Cost: no question when the sprint has no delegated decision; one grouped question per sprint otherwise. Its exit is **Keep all**.

### Step 2 — Merge Features into Sprint Branch

For each feature branch (in dependency order):

1. **Present merge strategy Gate** — Adaptive presentation by expertise level:
   - **beginner**: "How should I combine this work? **Clean summary** (one commit per feature) vs **Full history** (keep all commits)"
   - **intermediate**: "Merge strategy for `{branch}`: **squash** (clean history) / **merge** (preserve commits) / **rebase** (linear history)"
   - **expert**: "Strategy for `{branch}`: squash / merge --no-ff / rebase / discuss"

2. **Execute chosen merge**:
   - **squash**: `git checkout gse/sprint-{NN}/integration && git merge --squash gse/sprint-{NN}/{type}/{name} && git commit`
   - **merge**: `git checkout gse/sprint-{NN}/integration && git merge --no-ff gse/sprint-{NN}/{type}/{name}`
   - **rebase**: `git checkout gse/sprint-{NN}/{type}/{name} && git rebase gse/sprint-{NN}/integration && git checkout gse/sprint-{NN}/integration && git merge --ff-only gse/sprint-{NN}/{type}/{name}`

3. If merge fails due to conflicts:
   - Report conflicting files
   - Present Gate: **Resolve** (attempt auto-resolution) / **Manual** (pause for user) / **Abort** (undo merge) / **Discuss**

### Step 3 — Merge Sprint into Main

1. **Present merge strategy Gate**:
   - **merge** — `git merge --no-ff gse/sprint-{NN}/integration` (default, preserves sprint boundary)
   - **squash** — Collapse entire sprint into one commit
   - **defer** — Keep sprint branch, do not merge yet
   - **discuss** — Explore options

2. Execute the chosen strategy (the class-3 backup tag from Step 0 is created first):
   ```
   git checkout main
   git tag gse-backup/sprint-{NN}-pre-main-merge $(git rev-parse main)
   git merge --no-ff gse/sprint-{NN}/integration -m "gse(deliver): sprint S{NN} delivery"
   ```

### Step 4 — Tag Release

If `config.yaml` field `tag_on_deliver` is `true` (and `--skip-tag` was not specified):

1. Determine version by analyzing sprint content:
   - **major** — Breaking changes or major new features
   - **minor** — New features, non-breaking
   - **patch** — Bug fixes, documentation, refactoring only
2. Read last tag to compute next version
3. Create annotated tag:
   ```
   git tag -a v{version} -m "Release v{version} — Sprint {NN}"
   ```
4. **Remote backup prompt (first delivery only)** — If no git remote is configured (`git remote` returns empty) AND this is the project's first delivery (no earlier `docs/sprints/*/release.md`; this check runs even with `--skip-tag` or `tag_on_deliver: false`):
   ```
   Your project has no remote. Push to GitHub/GitLab to protect
   your work against local disk failure?
   1. Yes, help me set up a remote
   2. Not now
   3. Discuss
   ```
   It is a question, not a blocker, asked once per project. On later deliveries without a remote, show one Inform line instead: *"Reminder: no remote backup yet — `/gse:deliver` can set one up if you ask."*

### Step 4.5 — Post-Tag Hook

Run it now, right after tagging and **before** Step 5 — Cleanup (spec §3.6 — Engineering, `/gse:deliver`: "execute the deployment command after tagging"): while the feature branches and worktrees still exist, a failed hook can be rolled back completely.

If `config.yaml → git.post_tag_hook` is configured:

1. Execute the hook command
2. If hook **succeeds**: report success and continue with Step 5 — Cleanup
3. If hook **fails**: present Gate:
   - **Retry** — Re-execute the hook
   - **Rollback** — Remove the tag (`git tag -d v{version}`, if Step 4 created one) and put `main` back on the class-3 backup tag (`git checkout main && git reset --hard gse-backup/sprint-{NN}-pre-main-merge`). Nothing else is to undo: Step 5 — Cleanup has not run, so the branches, the worktrees and the TASK statuses are untouched. **Keep the decisions:** the reset also drops the record-only commits made on `main` during this attempt, so copy `.gse/decisions.md` aside before the reset, put it back after, and commit it (`gse(deliver): keep the decisions of the rolled-back delivery`) — a decision of the user is never lost to a rollback. Then stop — the sprint is not delivered; `/gse:deliver` can be run again once the cause is fixed.
   - **Investigate** — Examine hook output and diagnose
   - **Discuss** — Explore alternatives

### Step 5 — Cleanup

Applied when `config.yaml → git.cleanup_on_deliver` is `true` (default) and `--skip-cleanup` was not given; otherwise branches and worktrees are kept and one Inform line says so. No question is asked — only branches merged in Step 2 are deleted, each after its class-2 backup tag (Step 0), and the delivery tag keeps the history.

The order matters: git refuses to delete a branch still checked out in a worktree, so the worktree goes first.

1. **Remove worktree directories** (`worktree` strategy):
   ```
   git worktree remove .worktrees/sprint-{NN}-{type}-{name}
   ```

2. **Delete merged feature branches** — create the class-2 tag `gse-backup/sprint-{NN}-{type}-{name}-deleted` first (Step 0), then:
   - merged with **merge** or **rebase** in Step 2: `git branch -d gse/sprint-{NN}/{type}/{name}`
   - merged with **squash** in Step 2: `git branch -D gse/sprint-{NN}/{type}/{name}` — a squashed branch is never an ancestor of the sprint branch, so `-d` would refuse it as unmerged; the backup tag keeps its commits.

3. **Sprint branch cleanup** — Only if Step 3 — Merge Sprint into Main merged the sprint: `git branch -d gse/sprint-{NN}/integration` (after a **squash** into `main`: tag `gse-backup/sprint-{NN}-integration-deleted`, then `git branch -D`) and one Inform line *"Deleted the merged sprint branch (to keep sprint branches: set `git.cleanup_on_deliver: false`)."* If the merge was deferred, the branch is kept and the line says so.

4. **Update TASKs** in `backlog.yaml`:
   - `status: delivered`
   - `delivered_at: {timestamp}`
   - `git.branch_status: deleted`
   - `git.worktree_status: removed`

### Step 6 — Release Notes

Generate release notes at `docs/sprints/sprint-{NN}/release.md` using the **authoritative template** `plugin/templates/sprint/release.md` — instantiate its `gse:` frontmatter (`type: release`, `sprint`, `version`, `tag`, `commit`, `traces.implements: [all delivered TASK IDs]`, timestamps) and fill its sections from sprint data:

- **Overview** — one-paragraph summary of the sprint delivery
- **What's New** — delivered TASKs distributed across the template's Features / Improvements / Bug Fixes bullet subsections, each bullet citing the TASK/REQ ids it implements
- **Quality Summary** — fill the template table rows: test coverage, tests passed, review findings open, health score (from `status.yaml → health`), security findings
- **Known Issues** — unresolved findings or accepted risks (with their DEC- reference) and workarounds, TASKs delivered unreviewed through the Step 1 — Pre-flight Checks Override (with their DEC- reference), and the delegated decisions reopened at Step 1.7 — Delegated Decisions Review (with their DEC- reference)
- **Sprint History** — append the current sprint's goal and completed item count

Do not invent an ad-hoc skeleton — the template is the single authority for structure.

### Step 8 — Cleanup Backup Tags

> **Numbering note (Meta-2):** there is no Step 7. The post-tag hook, formerly Step 7, runs as Step 4.5 — Post-Tag Hook, before the cleanup; Steps 8 and 9 kept their numbers because other documents cite them.

Remove backup tags older than `backup_retention_days` (default: 30):

1. List tags matching `gse-backup/*` with `git tag -l "gse-backup/*"`
2. For each tag older than the retention period, delete it with `git tag -d <tag>` — **never** the tags of the sprint being delivered (`gse-backup/sprint-{NN}-*`), whatever their age.

Backup tags are lightweight tags and carry no date of their own: their age is approximated by the date of the commit they point to (`git log -1 --format=%cI <tag>`), so a tag on an old commit may look older than it is.

### Step 9 — Finalize

9.1 **Generate sprint plan snapshot** — Read `.gse/plan.yaml` and produce a read-only archive at `docs/sprints/sprint-{NN}/plan-summary.md` using the `plan-summary.md` template. **Inherit the artefact ID** from `plan.yaml.id` (typically `PLN-NNN`) into the snapshot's frontmatter `gse.id` field — this preserves P6 traceability across the live-plan → archive transition. The snapshot contains: goal, mode, budget (total/consumed/remaining), tasks delivered (from `backlog.yaml`), activity flow (from `workflow.completed` + `workflow.skipped` with reasons), scope changes (from `coherence.scope_changes`), coherence summary (alerts raised and whether resolved), risks, and **outcome metrics** (velocity, findings density, review/fix rounds, P16 counters at close — calibration data, per the template's `## Outcome Metrics` section). This file is **read-only after archiving** (mutated by no one); its consumers are `/gse:plan --strategic` (velocity calibration), `/gse:compound` Axe 2 (process-deviation analysis + calibration falsifiability review), coach trend axes, and human sprint history.
9.2 Set `plan.yaml.status: completed` and update `plan.yaml.updated` to the current timestamp.
9.3 Update `status.yaml` **activity-local state only**:
   - **Refresh all 8 health dimension scores** exactly as specified in `/gse:health` Step 2 — Calculate Dimensions (same canonical formulas as `/gse:review` Step 6; final snapshot for the delivered sprint), written under `health.dimensions.*` with `health.score` and `health.last_computed` updated. This ensures the dashboard health radar reflects the state at delivery time.
   - *(Cursor fields `last_activity`, `last_activity_timestamp`, and `current_phase` are maintained centrally by the orchestrator after the activity closes — see `plugin/agents/gse-orchestrator.md` — section "Sprint Plan Maintenance", and `gse-one-implementation-design.md` §10.1 — Sprint Plan Lifecycle (v0.53.0). The LC02→LC03 transition is determined by the orchestrator when `last_activity == deliver` AND `plan.yaml.status == completed` — both conditions are materialized by Step 9.2 above before Step 9.3 closes.)*
9.4 Report delivery summary:
   - Tasks delivered
   - Version tagged (if applicable)
   - Branches cleaned
   - Plan snapshot: `docs/sprints/sprint-{NN}/plan-summary.md`
   - Next step: propose `/gse:compound` — besides capturing lessons, it prepares the next sprint's starting files and checks that every requirement still has its tests (`/gse:compound` Step 4.5 — Sprint Consolidation)
9.5 **Answer advisor tickets** — for each TASK delivered in this sprint with `origin: advisor` and a `github_issue`: `gh issue comment <N> --body "Delivered in <tag> (TASK-NNN)"` then `gh issue close <N> --reason completed` (spec §12.3 — Unified Backlog, "External advisor tickets"). `gh` unavailable → one Inform line; the issue stays open and the next delivery retries.
9.6 **Regenerate dashboard** — Run `python3 "$([ -s .gse/registry ] && cat .gse/registry || cat ~/.gse-one)/tools/dashboard.py"` to update `docs/dashboard.html` with delivery status and release info.
