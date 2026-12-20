# P11 — Guardrails

**Category:** Risk & Communication
**Principle:** Three levels of guardrails — Soft, Hard, and Emergency — protect the project from common pitfalls, calibrated by the user's expertise level.

## Description

Guardrails are proactive protections that prevent mistakes before they happen. Unlike risk classification (P7), which evaluates decisions as they arise, guardrails are standing rules that trigger automatically when specific conditions are detected. They are the project's immune system.

Guardrails operate at three severity levels. Soft guardrails advise. Hard guardrails block and require acknowledgment. Emergency guardrails halt all operations regardless of user expertise — they protect against catastrophic, irreversible actions.

## Operational Rules

1. **Three guardrail levels:**

   | Level | Behavior | Can Override? | Expertise Adjustment |
   |-------|----------|---------------|---------------------|
   | **Soft** | Agent warns, suggests alternative, continues if user confirms | Yes, with acknowledgment | Beginner: shown always. Expert: may be suppressed for known patterns. |
   | **Hard** | Agent blocks the action, requires explicit override with rationale | Yes, with documented rationale (one exception: Sprint Freeze — no override; exits are the successor sprint and the quick path) | Beginner: more triggers. Expert: fewer triggers. |
   | **Emergency** | Agent halts the action and explains the risk | No — the agent never performs it; a user who still wants it runs it themselves, outside the agent | NEVER adjusted. Always triggers for ALL users. |

2. **Git-specific guardrails:**

   | Condition | Level | Action |
   |-----------|-------|--------|
   | Working directly on `main` branch | **Hard** | Block commit. Propose creating a feature branch. |
   | Uncommitted changes before switching branch | **Hard** | Block switch. Require commit or stash first. |
   | Unreviewed merge (`/gse:deliver` before `/gse:review`) | **Hard** | Block merge. Review first. |
   | Merge conflict detected during merge | **Gate** | Present conflict, explain options, wait for user choice. |
   | Force push (`-f`, `--force` or `--force-with-lease`, flag in any position) | **Emergency** | Halt. Explain data loss risk. No override. |
   | Rewriting published history (`rebase` on pushed branch) | **Emergency** | Halt. Explain consequences for collaborators. No override. |
   | Deleting a branch with unmerged commits | **Hard** | Block. Show unmerged commits. Require confirmation. |
   | Committing secrets (`.env`, credentials, API keys) | **Emergency** | Halt. Prevent commit. Explain exposure risk. |
   | Branch sprawl (>5 active branches) | **Soft** | Warn. Suggest cleanup or merging completed branches. |
   | Stale branches (not touched in >2 sprints) | **Soft** | Warn. Suggest deletion or archival. |
   | Large binary commit (>10MB) | **Soft** | Warn. Suggest Git LFS or `.gitignore`. |

3. **Lifecycle guardrails:**

   | Condition | Level | Action |
   |-----------|-------|--------|
   | Starting PRODUCE without requirements (`reqs.md` absent or no non-retired REQ- with testable acceptance criteria traced to TASK — retired REQs do not count) | **Hard** | Block. Run REQS first. "Requirements with testable acceptance criteria must be defined and validated before coding starts." REQS is test-driven: acceptance criteria ARE the future validation test specs. **Exception: `artefact_type: spike`** — spikes bypass this guardrail (complexity-boxed experiments, max 3 points, non-deliverable, must produce DEC-). |
   | Starting PRODUCE without test strategy (`test-strategy.md` absent) | **Hard** | Block. Run TESTS `--strategy` first. Test strategy comes AFTER DESIGN and PREVIEW (LC02 order: REQS → DESIGN → PREVIEW → TESTS → PRODUCE). Validation tests derive from REQS acceptance criteria, verification tests derive from DESIGN. **Exception: `artefact_type: spike`** — spikes bypass this guardrail. |
   | Using `--skip-tests` during PRODUCE | **Gate** | Require confirmation + DEC- journal entry + health score penalty. |
   | Starting REVIEW without test evidence (TASK `test_evidence` is missing OR `test_evidence.status` is `absent` or `skipped`) | **Hard** | Block. Run tests first. "Tests must pass before review." A `status: fail` does NOT block review — it triggers a Soft guardrail that surfaces the failures as RVW- findings with severity HIGH. |
   | Starting PRODUCE with unresolved `[STRATEGY]` or `[TST-SPEC]` HIGH findings in the current sprint's review.md (spec §6.5) | **Hard** | Block. Resolve the strategy / TST-spec findings first. "Tests reviewed upstream must pass before code is written against them." MEDIUM / LOW findings in these tiers warn but do not block. |
   | Starting DELIVER with uncovered must-priority REQ (no TST- traced to it) | **Hard** | Block. Write tests first. "All must-priority requirements need test coverage." |
   | `decision_involvement: supervised` + technical choice during PRODUCE | **Gate (decision tier override)** | ALL technical choices (lib, format, structure, persistence, API design) are escalated to Gate-tier. The agent presents options and waits for confirmation — not a Hard guardrail (condition-based block) but a tier override rule. |

4. **Project-specific guardrails:**

   | Condition | Level | Action |
   |-----------|-------|--------|
   | Deleting a file with trace links (P6) | Hard | Block. Show dependent artefacts. |
   | Modifying a `done` artefact without sprint plan update | Soft | Warn. Suggest creating a new task. |
   | Complexity budget >100% (P10) | **Gate** | Present options: (1) continue with overrun, (2) reduce scope, (3) defer to next sprint, (4) discuss. Complexity estimates are imprecise by nature — the budget is a directional tool, not a rigid constraint. Log the decision as DEC-. |
   | Complexity budget >80% | Soft | Warn. Show remaining budget. |
   | Sprint plan not approved, starting work | Hard | Block. Require plan approval (P4, P5). |
   | Skipping tests for modified code | Soft | Warn. Suggest adding tests. |
   | No commit for >30 minutes of active work | Soft | Suggest checkpoint commit. |
   | Destroying data or infrastructure (database, data files, volume, server) outside a dedicated command | **Emergency** | Halt, no override. Explain what would be lost. A destruction the user asks for with a dedicated command (`/gse:deploy --destroy`, `--training-reap`) is not a guardrail trigger: that command's own Gate and typed confirmation apply. |

5. **HUG expertise calibration:**

   - **Beginner profile:**
     - All Soft guardrails are active
     - Additional Hard guardrails: complex git operations (rebase, cherry-pick), dependency additions
     - Lower thresholds: complexity warning at 60% budget instead of 80%

   - **Intermediate profile:**
     - Standard Soft and Hard guardrails as listed above
     - Standard thresholds

   - **Expert profile:**
     - Some Soft guardrails suppressed (e.g., the checkpoint-commit suggestion after 30 minutes without a commit)
     - Hard guardrails still active but with briefer explanations

6. **Emergency guardrails are immutable** — Regardless of expertise level, Emergency guardrails ALWAYS trigger with full explanation. An expert is just as capable of accidentally force-pushing to main as a beginner. The consequences are identical.

7. **Guardrail override logging** — Every guardrail override (Soft or Hard) is logged:
   ```yaml
   guardrail_override:
     level: hard
     condition: "commit directly to main"
     user_rationale: "Hotfix for production, will backport to branch after"
     sprint: 5
     timestamp: 2026-02-10T14:32:00
   ```


## Examples

**Soft guardrail:**
```
Agent: [Soft Guardrail] You have 7 active branches; 3 of them are already merged.
Many open branches make it harder to see what is in progress.
Suggestion: delete the 3 merged branches.
(1) Delete the merged branches (2) Keep them for now (3) Discuss
```

**Hard guardrail:**
```
Agent: [HARD GUARDRAIL] You are about to commit directly to `main`.

GSE-One requires all changes to go through task branches
(gse/sprint-NN/type/description) and be merged after review.

To proceed, you must:
1. Create a branch: gse/sprint-03/fix/hotfix-description
2. Commit there
3. Merge to main after review

Override? This requires a documented rationale.
(1) Create branch and proceed (2) Override — proceed anyway (one-sentence reason, recorded as a DEC-) (3) Discuss
```

**Emergency guardrail:**
```
Agent: [EMERGENCY] HALT — Force push detected.

`git push --force` to `origin/main` would PERMANENTLY REWRITE
the remote history. Any collaborator who has pulled will face
irreconcilable conflicts. Lost commits may be UNRECOVERABLE.

This guardrail has no override: I will not force push.

(1) Integrate the remote changes, then push normally (2) Discuss
```
