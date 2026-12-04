---
gse:
  type: requirement
  sprint: 1                            # numeric sprint number
  branch: gse/sprint-{NN}/integration    # replaced at instantiation by /gse:reqs
  elicitation_summary: ""              # Step 0 output: user's needs in their own words + agent reformulation
  traces:
    derives_from: []                   # e.g., [PLN-NNN] — plan that scheduled these REQs
    decided_by: []                     # e.g., [DEC-NNN] — shaping decisions
  status: draft                        # draft | reviewed | approved | seeded
                                       # seeded = written by /gse:compound Step 4.5 — Sprint Consolidation for the NEXT sprint, not yet worked on;
                                       # the first activity that edits a seeded file sets status: draft
  # carried_from: NN                   # seeded files only — sprint number the content was carried from (kept when status turns draft)
  created: ""
  updated: ""
---

# Requirements — Sprint {sprint}

> ID convention: REQ-001..REQ-099 for functional requirements, REQ-101..REQ-199
> for non-functional requirements. The `type` field per REQ remains authoritative.
> IDs are project-unique and never reused: the next id is the highest REQ number found
> in any reqs.md (`docs/sprints/` and `docs/archive/`, retired REQs included) + 1, within its range.
>
> Carry-over: this file holds the COMPLETE current state of the project's requirements
> (every REQ, active and retired), not only this sprint's additions. `Since` records the
> sprint that created a REQ (never changes); `Changed` records the last sprint that modified it
> (`—` when never modified). `Feature` is a short kebab-case slug reused from the slugs already in
> this file; a new slug is created only when none fits, and the agent announces it.
> REQs may optionally be grouped under `## Feature: {slug}` H2 sections inside Functional
> Requirements — the per-REQ `**Feature:**` bullet stays authoritative.
>
> Test waiver (optional, rare): a REQ that a recorded decision says is verified without a
> dedicated test carries, just before its `**Traces:**` bullet,
> `- **Tests:** waived — DEC-NNN (<one-line reason>)`. It is written when the user takes the
> *Override — proceed anyway* exit of `/gse:deliver` Step 1 item 4 for that REQ, so later sprints
> do not ask again. Example: REQ-104 (the app is published under the MIT licence) →
> `- **Tests:** waived — DEC-004 (licence file checked once at release, no automated test)`.
> A waived REQ that later gets a TST simply keeps both.

## Functional Requirements

### REQ-001 — {title}

- **Feature:** {feature-slug}
- **Status:** draft | reviewed | approved | retired
- **Since:** sprint {N}
- **Changed:** sprint {N} — {one-line change} | —
- **Type:** functional
- **Actor:** {who}
- **Capability:** {what}
- **Rationale:** {why}
- **Priority:** Must | Should | Could
- **Acceptance Criteria:**
  1. {measurable criterion 1}
  2. {measurable criterion 2}
- **Traces:** derives_from (TASK-NNN) | tested_by (TST-001, TST-002) | supersedes (—) | superseded_by (—)

### REQ-002 — {title}

- **Feature:** {feature-slug}
- **Status:** draft | reviewed | approved | retired
- **Since:** sprint {N}
- **Changed:** —
- **Type:** functional
- **Actor:** {who}
- **Capability:** {what}
- **Rationale:** {why}
- **Priority:** Must | Should | Could
- **Acceptance Criteria:**
  1. {measurable criterion 1}
  2. {measurable criterion 2}
- **Traces:** derives_from (—) | tested_by (—) | supersedes (—) | superseded_by (—)

## Non-Functional Requirements

### REQ-101 — Performance

- **Feature:** {feature-slug}
- **Status:** draft | reviewed | approved | retired
- **Since:** sprint {N}
- **Changed:** —
- **Type:** non-functional
- **Category:** performance
- **Metric:** {e.g., response time}
- **Target:** {e.g., < 200ms at p95}
- **Measurement:** {how it will be verified}
- **Priority:** Must | Should | Could
- **Traces:** derives_from (—) | tested_by (—) | supersedes (—) | superseded_by (—)

### REQ-102 — Security

- **Feature:** {feature-slug}
- **Status:** draft | reviewed | approved | retired
- **Since:** sprint {N}
- **Changed:** —
- **Type:** non-functional
- **Category:** security
- **Metric:** {e.g., OWASP compliance}
- **Target:** {e.g., no critical vulnerabilities}
- **Measurement:** {how it will be verified}
- **Priority:** Must | Should | Could
- **Traces:** derives_from (—) | tested_by (—) | supersedes (—) | superseded_by (—)

### REQ-103 — Accessibility

- **Feature:** {feature-slug}
- **Status:** draft | reviewed | approved | retired
- **Since:** sprint {N}
- **Changed:** —
- **Type:** non-functional
- **Category:** usability
- **Metric:** {e.g., WCAG level}
- **Target:** {e.g., WCAG 2.1 AA}
- **Measurement:** {how it will be verified}
- **Priority:** Must | Should | Could
- **Traces:** derives_from (—) | tested_by (—) | supersedes (—) | superseded_by (—)

## Retired Requirements

_REQs that no longer apply. They are kept here (never deleted) so their ids stay reserved and
their history stays readable. A retired REQ keeps all its bullets, with `**Status:** retired` and,
when another REQ replaces it, `superseded_by (REQ-NNN)` in its Traces bullet (the replacing REQ
carries `supersedes (REQ-NNN)`). Example: REQ-003 (filter books by month, free text) replaced by
REQ-012 (month picker)._

_None yet._

## Traceability Matrix

| Req ID  | Feature        | Since    | Design | Tests | Status   | Superseded by |
|---------|----------------|----------|--------|-------|----------|---------------|
| REQ-001 | {feature-slug} | sprint 1 |        |       | draft    | —             |
| REQ-002 | {feature-slug} | sprint 1 |        |       | draft    | —             |
| REQ-101 | {feature-slug} | sprint 1 |        |       | draft    | —             |
| REQ-102 | {feature-slug} | sprint 1 |        |       | draft    | —             |
| REQ-103 | {feature-slug} | sprint 1 |        |       | draft    | —             |

## Quality Coverage Matrix

_Results of the ISO 25010-inspired quality assurance checklist (Step 7 of `/gse:reqs`)._

| Quality Dimension | Covered? | Requirements | Gaps / Deferred |
|-------------------|----------|--------------|-----------------|
| Performance       |          |              |                 |
| Security          |          |              |                 |
| Reliability       |          |              |                 |
| Usability         |          |              |                 |
| Maintainability   |          |              |                 |
| Accessibility     |          |              |                 |
| Compatibility     |          |              |                 |

## Open Questions

_Questions that need resolution before requirements are finalized. Structured entries auto-consumed by the **activity-entry scan** (spec P6); resolution fields stay empty until the question is resolved. On carry-over to the next sprint, only `status: pending` questions are kept._

- **OQ-NNN** — {question}
  - resolves_in: ASSESS | PLAN | REQS | DESIGN
  - impact: scope-shaping | behavioral | architectural | cosmetic
  - status: pending
  - raised_at: {raising artefact ID, e.g., REQ-001}
  - resolved_at: ""
  - resolved_in: ""
  - answer: ""
  - answered_by: ""
  - confidence: ""
  - traces: []
