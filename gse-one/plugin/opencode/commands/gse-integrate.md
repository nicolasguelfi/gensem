---
name: "gse-integrate"
description: "Route capitalized solutions to their targets. Triggered by /gse:integrate after compound."
---


# GSE-One Integrate — Integration

Arguments: $ARGUMENTS

## Options

| Flag / Sub-command | Description |
|--------------------|-------------|
| (no args)          | Route all capitalized solutions from the latest compound |
| `--axis project`   | Integrate project solutions only (Axe 1) |
| `--axis methodology` | Integrate methodology solutions only (Axe 2) |
| `--axis competencies` | Integrate competency solutions only (Axe 3) |
| `--dry-run`        | Show integration plan without executing |
| `--help`           | Show this command's usage summary |

> **Vocabulary note (Meta-2).** "Axe 1/2/3" (capitalized) is deliberate corpus-wide vocabulary naming the three **capitalization axes** (project learnings / methodology feedback / competencies) — distinct from the coach's 8 monitoring "axes" (lowercase English). The two systems are never interchangeable; do not "translate" one into the other. Convention documented in CLAUDE.md > Activity path reference conventions area.

**Why standalone:** this activity deliberately stays separate from `/gse:compound` — it must be replayable after the fact (e.g., retry the tickets left in the draft after a partial submission failure), support `--dry-run`, and route single axes. See spec §3.9 — Capitalization. (Meta-2 inline note, decision 2026-06-10.)

## Prerequisites

Before executing, read:
1. `.gse/status.yaml` — current sprint and lifecycle state
2. `.gse/config.yaml` — project configuration
3. `.gse/profile.yaml` — user profile, competency map
4. `docs/sprints/sprint-{NN}/compound.md` — capitalization output (source of solutions)
5. Upstream repository URL for methodology issues (Axe 2). **Pre-condition** `config.yaml → github.enabled`: if `false`, Axe 2 is skipped entirely (Inform note: *"GitHub ticket routing disabled — local methodology feedback preserved; no issues submitted upstream"*) and `.gse/compound-tickets-draft.yaml` is deleted if present (user's intent is "export only"). If `true` or unset, apply the **Resolution order:** (1) `config.yaml → github.upstream_repo` if set (user override — private forks, corporate trackers), (2) the installed metadata file — `cat "$([ -s .gse/registry ] && cat .gse/registry || cat ~/.gse-one)/gse.json"` → `repository` field (shipped next to `VERSION` in every install mode, uniform across all five platforms), (3) skip Axe 2 with an Inform note.

## Workflow

### Step 1 — Axe 1: Project Integration

Route project-level learnings into the project's own configuration. This is the feedback loop of the project: what a sprint taught changes the rules the next sprint runs under. A change of rules is a decision of the user (spec P7 — Risk-Based Decision Classification), so this step **proposes first and writes only what was accepted**.

1. **Build the proposal list (read-only).** From `docs/sprints/sprint-{NN}/compound.md`, derive at most one proposed change per learning:
   - **Lessons learned** with a prevention strategy → a new entry of `review.custom_checks` in `.gse/config.yaml`: one sentence a reviewer can verify on a diff. `/gse:review` reads this list at each run (Step 1 — Identify Review Scope), so the lesson is checked from the next sprint on.
   - **Patterns** worth enforcing → a rule of the project's linter or formatter when one is configured; otherwise a `review.custom_checks` entry. A pattern that is only worth knowing goes to the project documentation, not to the configuration.
   - **Constraints** → a change of an existing key of `.gse/config.yaml` (for example `decisions.always_gate`, `guardrails.sensitivity`, `testing.*`), shown as `key: before → after`.
   - Never propose a change under `hooks:`, nor a higher `decisions.delegate_gates` level — these settings belong to the human.
   - Skip a learning already covered by an existing entry (same intent): do not add a duplicate.

2. **Nothing to change** — say so in one line (Inform) and go to item 4: no question.

3. **One or more changes** — present them in **one grouped Gate** before writing anything. For each change: the file and key, the exact text to add (or `before → after`), and the learning it comes from. Options: **Apply all** / **Choose** (the user names the changes to keep) / **Skip** (nothing is written; the learnings stay in `compound.md`) / **Discuss**. Then:
   - write only the accepted changes; a `review.custom_checks` entry carries `check`, `since_sprint` (the next sprint number) and `decision` (the DEC- id below);
   - record the outcome as **one** DEC- in `.gse/decisions.md` (Tier: Gate, Type: behavioral, Activity: /gse:integrate) listing what was proposed, accepted and refused — also when the answer is Skip;
   - with `--dry-run`, show the list and stop: no Gate, no write.
   - **no answer can be obtained** (a run without a user, or a question that the runtime cancels): write nothing to the configuration and apply the orchestrator's Gate Answer Invariant — record this Gate as one DEC- with `Status: pending` listing the proposals, and report them in the summary as *pending — not applied*; the Gate is asked again at the next session start. The recommended option is never taken by default, and this Gate is never delegated, whatever `decisions.delegate_gates` says: a rule of the project changes only on the user's answer.

4. **Technical debt** — if debt items were flagged, create backlog entries in `.gse/backlog.yaml` (pool, not assigned to a sprint), with a priority based on the impact assessment. These are not rule changes: no Gate, reported in the summary.

5. Report what was written: each accepted configuration change with its DEC- id, and the backlog entries created.

Cost: no question when the sprint taught nothing to route into the configuration; one grouped question per sprint otherwise. Its exit is **Skip**.

### Step 2 — Axe 2: Methodology Integration

Route methodology feedback to the GSE-One repository. This step consumes the ticket draft prepared by `/gse:compound` Axe 2.

1. **Read the draft** — look for `.gse/compound-tickets-draft.yaml` prepared by the most recent `/gse:compound` Axe 2 run. Each entry was already validated by the user during COMPOUND's per-ticket Gate (approve / edit / skip) with quality filters applied (concrete, theme-grouped, deduplicated, capped).
   - **If the file is absent** (user chose option 1 "local export only" in COMPOUND, or COMPOUND was skipped): skip this step with an Inform note: *"No GitHub ticket proposals to process — Axe 2 handoff file absent."*
   - **If the file is present**: proceed.

2. **Final confirmation Gate (public submission — privacy acknowledgment).** List the approved tickets one last time (title + label + one-line body preview) and state explicitly that submission will create **public issues** on the resolved repository. Ask: *"Submit {N} methodology issues to the upstream repository ({repo_url})? Note: issues are public and visible to anyone with access to the repo."*
   - Options: *Submit all* / *Review individually again* / *Cancel* / *Discuss*.

3. **On submission**, for each approved ticket (using the repository resolved per Prerequisite 5):
   ```
   gh issue create \
     --repo {resolved_upstream_repo} \
     --title "{title}" \
     --body "{body}" \
     --label "{label}"
   ```
   Capture the returned issue URL.

4. **Record created issue URLs** in `docs/sprints/sprint-{NN}/compound.md` under a "Submitted Issues" section. Cross-link: each source observation in the sprint artefacts gets a pointer to the created issue URL for bidirectional traceability.

5. **Clean up** — after successful submission, delete `.gse/compound-tickets-draft.yaml` (the handoff is consumed). If submission partially failed (e.g., rate limit), keep the draft with remaining entries for a retry.

6. **Skipped / cancelled proposals** — not re-proposed unless the same theme is observed again in a future sprint. Recorded in `compound.md` as "Deferred" with the source observation references.

### Step 3 — Axe 3: Competency Integration

Route competency learnings into persistent storage:

1. **Learning notes** — Write or append to `docs/learning/` directory:
   - One file per topic area (e.g., `docs/learning/LRN-{NNN}-python-patterns.md`, `docs/learning/LRN-{NNN}-testing-strategies.md`)
   - Each note includes: date, sprint context, concept, practical example
   - When appending to an existing note, set its `sprint:` to the current sprint (see `/gse:learn` Step 4 — Save Learning Note)

2. **Competency map** — Apply the changes recorded in the **Competency Map Updates** table of `compound.md` (`/gse:compound` records them; this step is the only one that writes them): update `profile.yaml → competency_map.topics.<slug>` (fields `level`, `last_session`, `mode`, `note` — authoritative format in `plugin/templates/profile.yaml`):
   - Adjust `level` based on sprint evidence (`practiced` for topics the user applied successfully)
   - Add an entry for each new topic met during the sprint
   - Update `last_session`, and set `note` to the LRN-NNN id when a note exists

3. **Learning suggestions** — If proactive LEARN proposals were generated in compound:
   - Persist accepted proposals as learning goals in `profile.yaml`
   - Declined proposals are not persisted

### Step 4 — Finalize

1. *(Cursor fields `last_activity`, `last_activity_timestamp` are maintained centrally by the orchestrator after the activity closes — see `plugin/agents/gse-orchestrator.md` — section "Sprint Plan Maintenance", and `gse-one-implementation-design.md` §10.1 — Sprint Plan Lifecycle (v0.53.0). INTEGRATE writes no cursor fields directly.)*
2. Report integration summary:
   - Project config changes: {accepted} accepted of {proposed} proposed (DEC-{NNN})
   - Issues created: {count} (with URLs)
   - Learning notes updated: {count}
   - Competency map changes: {count}
3. Sprint cycle is now complete. Propose:
   - Start next sprint: `/gse:go` (will detect and propose LC01 for sprint S{NN+1})
   - Or pause: `/gse:pause` to save state and resume later
