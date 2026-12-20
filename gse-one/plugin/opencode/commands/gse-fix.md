---
name: "gse-fix"
description: "Apply fixes from review findings in isolated branch. Triggered by /gse:fix."
---


# GSE-One Fix — Fix

Arguments: $ARGUMENTS

## Options

| Flag / Sub-command | Description |
|--------------------|-------------|
| (no args)          | Fix all pending review findings for the current sprint |
| `--finding RVW-NNN` | Fix a specific finding |
| `--severity HIGH`  | Fix only findings at or above the given severity |
| `--task TASK-ID`   | Fix all findings for a specific task |
| `--dry-run`        | Show fix plan without executing |
| `--help`           | Show this command's usage summary |

## Prerequisites

Before executing, read:
1. `.gse/status.yaml` — current sprint and lifecycle state
2. `.gse/config.yaml` — git strategy (worktree/branch-only/none)
3. `.gse/backlog.yaml` — tasks with review findings
4. `docs/sprints/sprint-{NN}/review.md` — review findings (RVW-NNN entries)
5. `.gse/profile.yaml` — user profile (apply P9 Adaptive Communication to all output)

## Workflow

### Step 0 — Sprint Freeze Check (Hard guardrail)

Before applying any fix, verify the current sprint is writeable. This preflight implements the **Sprint Freeze** invariant defined in the orchestrator and the spec.

1. Read `.gse/plan.yaml`. If absent (Micro mode or pre-v0.20 projects), **skip this step** — proceed to Step 1.
2. If `plan.yaml.status == active`, proceed to Step 1.
3. If `plan.yaml.status ∈ {completed, abandoned}`, the current sprint is **frozen**. Do NOT transition any TASK forward and do NOT write to `backlog.yaml`. Present the Sprint Freeze Gate:

   > **Question:** The current sprint (S{NN}) plan status is `{completed|abandoned}` — it is frozen. Fixes cannot be applied to a frozen sprint.
   >
   > **Options:**
   > 1. **Start next sprint now** (recommended, default) — I'll run the next-sprint opening sequence: in Lightweight mode `/gse:plan --strategic`; in Full mode `/gse:collect` > `/gse:assess` > `/gse:plan --strategic`. Once Sprint S{NN+1} is active, I'll carry the fix there.
   > 2. **Cancel** — Abort this `/gse:fix` invocation. No changes will be made.
   > 3. **Discuss** — Explore the trade-offs.

4. On option 1: invoke the mode-appropriate opening sequence inline; after promotion, re-read `.gse/status.yaml → current_sprint` and proceed to Step 1 in the new sprint context.
5. On option 2: stop execution.
6. On option 3: explain the Sprint Freeze invariant, then re-present the Gate.

### Step 1 — Identify Findings to Fix

1. Read `docs/sprints/sprint-{NN}/review.md` for all RVW-NNN findings
2. Filter by arguments (severity, task, specific finding)
3. Sort by severity (HIGH first), then by task
4. **Verify TASK status** — Each TASK with findings should have `status: fixing` (set by REVIEW). If a TASK still has `status: review` (REVIEW not yet run) or `status: reviewed` (clean first-pass but user invokes `/gse:fix --severity LOW` to address non-blocking findings), set it to `fixing` now.
5. **Deferred-decision sweep** — run the search and evaluation of `/gse:produce` Step 1.5 — Deferred-Decision Sweep for the TASKs concerned by the fixes. Items that are due are not asked separately: they are added to the fix plan of the next item, each with its source id and the options Decide now / Defer again (with a new explicit target) / Discuss.
6. Present fix plan: list of findings to address with estimated effort, followed by the deferred decisions that are due, if any
7. Wait for user confirmation (Gate)

### Step 2 — Git Setup (Per Task)

Group findings by their originating task/branch. For each group:

#### Strategy: `worktree`

1. Create fix branch from the reviewed feature branch:
   ```
   git branch gse/sprint-{NN}/fix/rvw-{ID} gse/sprint-{NN}/{type}/{name}
   ```
2. Create worktree for the fix branch:
   ```
   git worktree add .worktrees/sprint-{NN}-fix-rvw-{ID} gse/sprint-{NN}/fix/rvw-{ID}
   ```
3. All fix operations happen inside the fix worktree directory

#### Strategy: `branch-only`

1. Create fix branch from the reviewed feature branch:
   ```
   git branch gse/sprint-{NN}/fix/rvw-{ID} gse/sprint-{NN}/{type}/{name}
   git checkout gse/sprint-{NN}/fix/rvw-{ID}
   ```

#### Strategy: `none`

1. Fix in-place on the current branch

### Step 3 — Apply Fixes (Root-Cause Discipline)

For each finding (RVW-NNN), apply the **Root-Cause Discipline** protocol (spec P16 "Root-Cause Discipline before patching") BEFORE modifying any file. This protects against unsystematic debugging — applying speculative patches in rapid succession without first identifying the actual root cause.

#### 3.1 Read — open the file(s) in the current turn

1. Read the finding details: location (file, line), description, suggestion.
2. Open the relevant source file(s) via the Read tool **in the current turn**. A patch on code the agent has not just read is forbidden. If the file is already read from a previous turn, re-read it (state may have evolved).

#### 3.2 Symptom — state the defect in observable terms

3. Re-state the defect using specific, observable terms (e.g., *"the toggle button's background color does not change when clicked"* — not *"the toggle does not work"*). For RVW findings, the finding description usually suffices. For user-reported bugs arriving outside the review cycle, request one concrete observable fact if the report is vague (console error, screenshot, specific interaction).

#### 3.3 Hypothesis + Evidence test

4. Write in the chat:
   - **Hypothesis:** the hypothesized root cause of the symptom.
   - **Evidence test:** a concrete test that would validate or invalidate the hypothesis (command to run, file to inspect, unit test to execute, or user action to perform).
   - **Confidence:** P15 tag (Verified / High / Moderate / Low).
   - **Regression test first (`testing.strategy` resolves to `atdd`, finding in code):** the evidence test IS an automated test that reproduces the defect — a **regression test** (it checks the reported behaviour, not an implementation detail). Write it, run it (not a canonical run: no TCP, no `test_evidence`), and confirm it fails for the reason stated in the symptom. It reproduces the symptom; it does not replace the hypothesis check — the hypothesis still needs its own evidence before 3.4. Commit it alone: `gse(sprint-{NN}/test): regression test for RVW-{NNN}` with `Sprint:` / `Traces: RVW-{NNN}` trailers. It stays in the suite, so the defect cannot come back unnoticed. Resolution of `auto` follows `/gse:produce` Step 3.1 — Acceptance Test First; with `test-after`, or when the defect cannot be reproduced by an automated test (visual glitch, environment), keep the free-form evidence test above.
5. Run the evidence test (execute the command, inspect the file, request the user to perform the action).
6. Evaluate the result:
   - **Confirms the hypothesis** → proceed to 3.4.
   - **Contradicts the hypothesis** → return to 3.3 with a new hypothesis. Do NOT patch.

#### 3.4 Patch — only after evidence confirms

7. Apply the fix according to the finding's suggestion (or the hypothesis-informed fix for ad-hoc bugs).
8. Commit with traceability — the trailer MUST include `Root cause:` and `Evidence:` lines:
   ```
   gse(sprint-{NN}/fix): fix RVW-{NNN} — {short description}

   Sprint: S{NN}
   Traces: RVW-{NNN}
   Finding: {finding summary}
   Root cause: {one-line summary of the confirmed root cause}
   Evidence: {what confirmed the hypothesis — command output, test result, etc.}
   ```
9. Verify the fix resolves the finding (re-run the relevant check if possible; ask the user if no automated check exists). With a regression test from 3.3, it must now pass, and the test file must be unchanged since its `test` commit (`git diff --quiet <test-commit> -- <test file>`).

#### 3.5 Failed-patch counter and devil-advocate escalation

After applying a patch, if the symptom persists (user reports it again, or the evidence re-run still fails):

1. **Increment** the counter via `python3 "$([ -s .gse/registry ] && cat .gse/registry || cat ~/.gse-one)/tools/counters.py" incr fix_attempts_on_current_symptom` (returns the new value — use it for the threshold check below; never hand-edit status.yaml).
2. Read `profile.yaml → dimensions.it_expertise` to determine the threshold:
   - `beginner` → threshold = 2
   - `intermediate` → threshold = 3
   - `expert` → threshold = 4
3. **At threshold:** STOP patching. Spawn the **devil-advocate** sub-agent in *focused-review* mode with the following input:
   ```yaml
   mode: focused-review
   symptom: "<precise observable>"
   hypotheses_tried:
     - hypothesis: "<text>"
       evidence: "<result that contradicted>"
       confidence: <tag>
   patches_applied:
     - file: "<path>"
       summary: "<what was changed>"
       commit: "<hash>"
   files_under_suspicion:
     - "<path>"
   ```
   **Agent call:**
   - **Agent and why** — `$([ -s .gse/registry ] && cat .gse/registry || cat ~/.gse-one)/agents/devil-advocate.md` in `focused-review` mode, spawned in a fresh sub-agent context: repeated failed patches mean the current reasoning is stuck, so a reader without it looks for the root cause.
   - **Checks** — the focused checklist of `## Mode: focused-review` in `plugin/agents/devil-advocate.md`, on the input above.
   - **Returns** — RVW-NNN `[AI-INTEGRITY]` findings with `perspective: devil-advocate` (at least one external-cause suggestion when no code finding), to the orchestrator; handled by item 4 below.
   - **If it cannot be spawned** — run the pass inline AND emit an Inform note (*"[Inform] Devil's advocate pass running inline — sub-agent spawn unavailable on this runtime."*), same pattern as `/gse:review` Step 3 — Devil's Advocate.
4. The devil-advocate returns a list of findings. Display them to the user. **At least one finding MUST be addressed** (fixed, explicitly dismissed with a DEC-, or resolved via user input) before any further patch on this symptom is attempted.
5. **Reset** the counter (`python3 "$([ -s .gse/registry ] && cat .gse/registry || cat ~/.gse-one)/tools/counters.py" reset fix_attempts_on_current_symptom`) when:
   - The user confirms resolution ("it works now", "fixed", user moves on to a different topic).
   - The symptom explicitly changes (a different observable defect is reported).
   - A new sprint is promoted (`/gse:plan --strategic`).

### Step 4 — Merge Fix Back

#### Strategy: `worktree`

1. Merge fix branch into the original feature branch (fast-forward preferred):
   ```
   git checkout gse/sprint-{NN}/{type}/{name}
   git merge --ff-only gse/sprint-{NN}/fix/rvw-{ID}
   ```
   If fast-forward is not possible, use `--no-ff`.
2. Delete fix worktree:
   ```
   git worktree remove .worktrees/sprint-{NN}-fix-rvw-{ID}
   ```
3. Delete fix branch:
   ```
   git branch -d gse/sprint-{NN}/fix/rvw-{ID}
   ```

#### Strategy: `branch-only`

1. Merge fix branch into the original feature branch:
   ```
   git checkout gse/sprint-{NN}/{type}/{name}
   git merge --ff-only gse/sprint-{NN}/fix/rvw-{ID}
   git branch -d gse/sprint-{NN}/fix/rvw-{ID}
   ```

#### Strategy: `none`

1. Fixes are already applied in-place; no merge needed.

### Step 5 — Update Findings

Mark each fixed finding as resolved **with the tool, never by hand**, from the project root:

```
python3 "$([ -s .gse/registry ] && cat .gse/registry || cat ~/.gse-one)/tools/evidence.py" fixed --finding RVW-{NNN} --commit {hash of the commit that fixes it}
```

It writes `status: fixed` and `fixed_by_commit` on the finding in `docs/sprints/sprint-{NN}/review.md`, and refuses a commit that git does not know. Add `--file PATH` when the same RVW id exists in several sprints.

### Step 6 — Finalize

1. **HIGH-finding gate (before any status change).** List the HIGH findings of this TASK in `review.md` that are still `status: open` after Step 5 (a partial pass via `--finding` / `--severity`, or a fix that failed, can leave some open). If none remain, go to item 2. Otherwise present a Gate for each remaining HIGH finding:
   - **Fix now** — run another fix pass on it; the TASK stays `status: fixing`.
   - **Accept the risk** — the user explicitly accepts delivering with this finding open. Record a Gate DEC in `.gse/decisions.md` (type `methodology-deviation`, decision "deliver with RVW-NNN open", rationale in the user's words, `Traces: RVW-NNN`). The finding keeps `status: open` in `review.md`, so the push hook keeps warning about it; the DEC that traces it is the acceptance record (no new finding field).
   - **Discuss**
   The TASK moves to `done` only when every HIGH finding is either `fixed` or traced by such an acceptance DEC. Silence is not acceptance (P4 — Human-in-the-Loop): without an explicit choice, the TASK stays `fixing`. For beginners: *"One serious problem found by the review is still there. Do you want me to fix it now, or do you knowingly accept to deliver with it?"*
2. Update TASK in `backlog.yaml`:
   - `status: done` (ready to merge) — only when item 1 is satisfied
   - `completed_at: {timestamp}` (per the backlog.yaml schema — set when status → `done` or `reviewed`)
   - `review_findings_fixed: {count}`
3. **Decrement `status.yaml.review_findings_open`** by the number of findings resolved in this fix pass (findings whose `status` transitioned to `fixed` in Step 5). If all findings across all sprint `review.md` files are now resolved, set the counter to 0. This counter is consumed by the git-push hook (spec §P13 — System hooks; design §7 — Hooks Design) to warn the user before pushing a branch with open findings.
4. *(Cursor fields `last_activity` / `last_activity_timestamp` in `status.yaml` are maintained centrally by the orchestrator after the activity closes — see `plugin/agents/gse-orchestrator.md` — section "Sprint Plan Maintenance", and `gse-one-implementation-design.md` §10.1 — Sprint Plan Lifecycle. FIX writes no cursor fields directly, per v0.53.0.)*
5. Report fix summary:
   - Findings fixed: {count}
   - Findings remaining: {count} (of which HIGH accepted by decision: {count})
   - If the TASK reached `done`: recommend `/gse:deliver`
   - If the TASK stays `fixing`: recommend another `/gse:fix` pass
