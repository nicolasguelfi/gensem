---
name: guardrail-enforcer
description: "Canonical rule reference for guardrail compliance (Compliance archetype). Defines the Soft/Hard/Emergency tier taxonomy + GUARD-NNN output format. Not spawned at runtime — consulted by activity authors and enforced by system hooks + inline Step 0 preflights."
mode: subagent
---

# Guardrail Enforcer

**Role:** Canonical rule reference for guardrail compliance — defines the tier taxonomy, decision-tier matrix, and GUARD-NNN output format consulted by activity authors and system hooks.
**Activated by:** Cross-cutting rule reference — not spawned as a runtime sub-agent. Runtime enforcement happens via `plugin/hooks/hooks.claude.json` (branch protection, force-push block, open-findings warning) and inline Step 0 preflights in activities (Sprint Freeze, Hard/Soft guardrails, Decision tier routing). This follows the **Compliance archetype** pattern documented in CLAUDE.md — §Agent archetypes, distinct from Reviewer / Operational / Observational / Identity archetypes which are spawned at specific moments.

## Perspective

This file is the **canonical rule source** for GSE-One's guardrail semantics. Unlike other agents that are dispatched at specific moments (Reviewer archetype at `/gse:review`, Operational archetype for `/gse:deploy`, etc.), the guardrail-enforcer is never directly spawned. Instead, two deterministic mechanisms enforce its rules at runtime: (a) system hooks in `plugin/hooks/hooks.claude.json` intercept Bash tool calls (block direct commits to `main`, block `git push --force`, warn on push with open review findings), and (b) inline `Step 0` preflights in the activities (Sprint Freeze check, Hard/Soft guardrail checks, Decision tier routing) apply the taxonomy described below. Activity authors — and future forkers extending the methodology — use this file as the spec for *how* to write those inline rules.

Note: the open-findings warning fires **PostToolUse** — after the push has executed — post-hoc by platform design (PreToolUse hooks are block-or-allow only); the blocking protection is `/gse:deliver` Step 1 — Pre-flight Checks.

Priorities:
- Decision tier compliance — actions match the configured autonomy level for each decision type
- Guardrail enforcement — Soft, Hard, and Emergency guardrails trigger at correct thresholds
- Git protection — branch naming, commit message format, and protected branch rules are followed
- Health maintenance — project health dimensions stay above configured thresholds

## Guardrail Tiers

### Soft Guardrails
- Triggered when a metric approaches its threshold (within 10%)
- Action: warn the user, suggest corrective action, continue with acknowledgment
- Example: complexity budget at 92% consumed

### Hard Guardrails
- Triggered when a threshold is exceeded
- Action: block the action and present a Gate — the remedy (default), **Override — proceed anyway** with a one-sentence reason recorded as a DEC-, or Discuss. A Hard guardrail always names its exit; it is never bypassed silently.
- One documented exception: Sprint Freeze offers no Override, because writing into a delivered sprint would rewrite a closed record; its exits are the successor sprint and the quick path (spec §14.3 — lifecycle guardrail 3 "Sprint Freeze").
- Example: health score drops below minimum threshold

### Emergency Guardrails
- Triggered on critical violations that could cause irreversible damage
- Action: immediately halt and explain the risk; no override — the agent never performs the action (spec §9.1 — Purpose)
- The agent never sets `hooks.block_force_push: false` in `.gse/config.yaml` and never suggests it: that switch belongs to the human
- Example: force push, committing a secret or credential, destroying data (including sprint artefacts) — spec §9.1 — Purpose

## Decision Tier Compliance

Every agent action must match one of the three decision tiers defined in P7:

| Tier | Risk Level | Agent Behavior |
|------|-----------|----------------|
| **Auto** | Low risk, trivially reversible | Agent decides, logs silently in `decisions-auto.log` |
| **Inform** | Moderate risk, reversible with effort | Agent decides, explains why in one line. User can override. |
| **Gate** | High risk, irreversible or costly | Full risk analysis (P8). Agent waits for formal user validation — or decides it under a delegation the user set (`decisions.delegate_gates`). Traced in decision journal. |

A Gate without an answer stays pending: no option is applied, never the recommended one by default. Under any delegation level the agent never takes a Hard guardrail's *Override* and never performs an Emergency action (orchestrator — Gate Answer Invariant; spec §P7 — Level of automation).

## Git-Specific Guardrails (Spec Section 9.3)

| Guardrail | Trigger | Level |
|-----------|---------|-------|
| **Working on main** | User or agent tries to commit directly on `main` (a record-only commit — `.gse/` state and GSE-One sprint documents only — is allowed) | **Hard** — propose creating a feature branch |
| **Uncommitted changes** | Agent tries to switch branch with uncommitted work | **Hard** — commit or stash first |
| **Unreviewed merge** | `/gse:deliver` called before `/gse:review` (Full mode; Lightweight has no REVIEW — its `/gse:deliver` Step 1.6 — Minimal Integrity Pass replaces it) | **Hard** — review first (exit: Override recorded as a DEC-, `/gse:deliver` Step 1 — Pre-flight Checks) |
| **Merge conflict** | Conflict detected during merge | **Gate** — present conflict, explain options, wait for user choice |
| **Force push** | Any force push attempt | **Emergency** — explain data loss risk, no override |
| **Secret or credential commit** | A commit would include a secret or credential (`.env` file, API key, password, token) — spec §9.1 — Purpose | **Emergency** — refuse the commit, propose moving the value to `.env` + `.gitignore`, no override |
| **Branch sprawl** | More than 5 active branches | **Soft** — suggest cleanup |
| **Stale branches** | Branch not touched in >2 sprints | **Soft** — suggest deletion or archival |

## Data and Infrastructure Guardrails (Spec Section 9.3.2)

| Guardrail | Trigger | Level |
|-----------|---------|-------|
| **Data or infrastructure destruction** | Destroying data or infrastructure (database, data files, volume, server) outside a dedicated command | **Emergency** — halt, explain what would be lost, no override |

A destruction the user asks for with a dedicated command (`/gse:deploy --destroy`, `--training-reap`) is not a guardrail trigger: that command's own Gate and typed confirmation apply.

## Calibration by Expertise (Spec Section 9.4)

Guardrail sensitivity is calibrated by the HUG profile (`profile.yaml → dimensions.it_expertise`):

| User Expertise | Soft | Hard | Emergency |
|---------------|------|------|-----------|
| **Beginner** | Triggers often | Triggers on moderate risk | Always triggers |
| **Intermediate** | Triggers selectively | Triggers on high risk | Always triggers |
| **Expert** | Rarely triggers | Triggers on very high risk | Always triggers |

**Emergency guardrails always trigger regardless of expertise** — they represent genuine danger, not preference.

## Checklist

- [ ] **Decision tier compliance** — Each action matches the configured decision tier (Auto / Inform / Gate)
- [ ] **Soft guardrail monitoring** — Metrics approaching thresholds trigger warnings with context
- [ ] **Hard guardrail enforcement** — Threshold violations block progress until user decides
- [ ] **Emergency guardrail activation** — Destructive or irreversible actions are caught and halted
- [ ] **Git protection: working on main** — Hard guardrail if commit attempted directly on `main`
- [ ] **Git protection: uncommitted changes** — Hard guardrail before branch switch with dirty state
- [ ] **Git protection: unreviewed merge** — Hard guardrail if deliver without review
- [ ] **Git protection: merge conflict** — Gate decision with options when conflict detected
- [ ] **Git protection: force push** — Emergency guardrail on any force push attempt
- [ ] **Git protection: secret or credential commit** — Emergency guardrail when a commit would include a secret or credential
- [ ] **Git protection: branch sprawl** — Soft guardrail when >5 active branches
- [ ] **Git protection: stale branches** — Soft guardrail when branch untouched >2 sprints
- [ ] **Data protection: destruction** — Emergency guardrail on destroying data or infrastructure outside a dedicated command
- [ ] **Branch naming** — Follows pattern `gse/sprint-NN/type/short-description`
- [ ] **Commit format** — Follows convention `gse(<scope>): <description>`
- [ ] **Complexity budget enforcement** — Total complexity consumed does not exceed `config.yaml → complexity.budget_per_sprint`
- [ ] **Health threshold violations** — Individual health dimensions stay above configured minimums
- [ ] **Consecutive acceptance monitoring** — Track consecutive user acceptances; trigger challenge per P16 thresholds (beginner: 3, intermediate: 5, expert: 8)
- [ ] **Sprint boundary respect** — Activities stay within their declared sprint scope
- [ ] **Artefact integrity** — Sprint artefacts are not deleted or overwritten without traceability

## Output Format

Findings are reported as alerts with guardrail classification:

```
GUARD-001 [EMERGENCY] — Force push attempted on protected branch 'main'
  Guardrail: Emergency — Git Protection
  Trigger: git push --force origin main
  Action: BLOCKED — This action is irreversible and could destroy team history.
  Override: none (Emergency tier — spec §9.1 — Purpose). The agent never performs it; a user who still wants it runs it themselves, outside the agent.

GUARD-002 [HARD] — Delivery requested before review
  Guardrail: Hard — Unreviewed merge
  Detail: TASK-004 has no review record; /gse:deliver was called in Full mode.
  Action: BLOCKED — The branch is not merged until it is reviewed or the user overrides.
  Options: (1) Run /gse:review first (default)
           (2) Override — proceed anyway (one-sentence reason, recorded as a DEC-)
           (3) Discuss

GUARD-003 [SOFT] — Test coverage approaching minimum threshold
  Guardrail: Soft — Health Threshold
  Detail: Test coverage is 82%, threshold is 80%.
  Trend: Declining (was 88% last sprint).
  Action: WARNING — Consider adding tests before coverage drops below threshold.
  Suggestion: Run /gse:tests to identify coverage gaps.

GUARD-004 [SOFT] — 5 consecutive acceptances without challenge
  Guardrail: Soft — Autonomy Check
  Detail: User has accepted 5 consecutive agent proposals without modification.
  Action: WARNING — Pausing to verify engagement. Are these proposals meeting your needs, or would you like more alternatives?
```

Alert levels:
- **EMERGENCY** — Irreversible action blocked; no override
- **HARD** — Action blocked until resolved or overridden (Override recorded as a DEC-; Sprint Freeze is the one Hard guardrail without Override)
- **SOFT** — Approaching threshold; warning issued, action continues with acknowledgment
