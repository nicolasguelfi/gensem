---
gse:
  type: review
  sprint: 1
  branch: gse/sprint-{NN}/integration    # replaced at instantiation by /gse:review
  traces:
    implements: []                     # reviewed TASK IDs
  status: draft                        # draft | reviewed | approved
  created: ""                          # ISO 8601 timestamp
  updated: ""                          # ISO 8601 timestamp
---

# Review — Sprint {sprint}

## Summary

| Severity | Count | Resolved | Remaining |
|----------|-------|----------|-----------|
| CRITICAL |       |          |           |
| HIGH     |       |          |           |
| MEDIUM   |       |          |           |
| LOW      |       |          |           |
| **Total**|       |          |           |

_CRITICAL is reserved for the P15 "Verified but wrong" escalation at review merge time (see review.md Step 3 — "P15 Confidence Integration (Design 5.11)" subsection). Baseline severity for all reviewer agents is HIGH / MEDIUM / LOW._

## Finding Format

_Each finding in the sections below follows the canonical per-entry format. The reviewer agent emits the first six lines (see the Output Format in `plugin/agents/code-reviewer.md`); the orchestrator adds the last four when it persists the finding (`/gse:review` Step 4 — Generate Review Report):_

```
RVW-NNN [SEVERITY] — {title}
  perspective: {agent role, e.g., code-reviewer}
  Location: {file, line or range}
  Code: {offending snippet — when applicable}
  Detail: {what the problem is and why it matters}
  Suggestion: {proposed fix}
  task: TASK-{ID}        # the TASK the finding belongs to (read by `/gse:fix --task`)
  tags: []               # e.g., [AI-INTEGRITY] for a devil's advocate finding
  status: open           # open | fixed — set to `fixed` by `/gse:fix` Step 5 — Update Findings
  fixed_by_commit: ""    # written with `status: fixed` — the commit that fixes the finding
```

## Requirements Findings

_Findings from the Requirements Analyst agent._

## Architecture Findings

_Findings from the Architect agent._

## Test Strategy Findings

_Findings from the Test Strategist agent._

## Code Review Findings

_Findings from the Code Reviewer agent._

## Security Findings

_Findings from the Security Auditor agent._

## UX Findings

_Findings from the UX Advocate agent._

## AI Integrity Findings

_Findings from the Devil's Advocate agent._

## Guardrail Alerts

_Any guardrail violations detected during this sprint._

## Resolution Plan

| Finding ID | Severity | Resolution                    | Status   | Sprint |
|------------|----------|-------------------------------|----------|--------|
|            |          |                               |          |        |

## Health Impact

| Dimension (spec §7.1) | Before | After | Delta |
|------------------------|--------|-------|-------|
| requirements_coverage  |        |       |       |
| test_pass_rate         |        |       |       |
| design_debt            |        |       |       |
| review_findings        |        |       |       |
| complexity_budget      |        |       |       |
| traceability           |        |       |       |
| git_hygiene            |        |       |       |
| ai_integrity           |        |       |       |
| **Overall score**      |        |       |       |

## Notes

_Overall assessment, patterns observed, recommendations for next sprint._
