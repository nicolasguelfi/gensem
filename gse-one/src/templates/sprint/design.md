---
gse:
  type: design
  sprint: 1
  branch: gse/sprint-{NN}/integration    # replaced at instantiation by /gse:design
  traces:
    derives_from: []                   # e.g., [TASK-005] — task that triggered this design work
    implements: []                     # e.g., [REQ-001, REQ-002] — requirements addressed
    tested_by: []                      # e.g., [TST-007] — tests verifying the design
    decided_by: []                     # e.g., [DEC-001] — shaping decisions
  status: draft                        # draft | reviewed | approved | seeded
                                       # seeded = written by /gse:compound Step 4.5 — Sprint Consolidation for the NEXT sprint, not yet worked on;
                                       # the first activity that edits a seeded file sets status: draft
  # carried_from: NN                   # seeded files only — sprint number the content was carried from (kept when status turns draft)
  created: ""
  updated: ""
---

# Design — Sprint {sprint}

> Two kinds of sections (deliberate split — Meta-2 note). The six **system overview**
> sections (Architecture Overview, Component Diagram, Interface Contracts, Data Model,
> Shared State, Technology Choices) are **carried over sprint to sprint**: they describe the
> whole current system and are updated in place, so the latest design.md is always complete.
> **DES- decisions** (and Inform-tier decisions) are **per sprint**: they stay in the sprint
> where they were taken and are not carried. Only pending Open Questions are carried.

## Architecture Overview

_Carried over sprint to sprint. High-level description of the whole system architecture, updated as each sprint changes it._

## Design Decisions

_Per sprint — the DES- decisions taken in this sprint (not carried to the next sprint)._

### DES-001 — {decision title}

- **Context:** {what situation or requirement drives this decision}
- **Options Considered:**
  1. {Option A} — {pros / cons}
  2. {Option B} — {pros / cons}
  3. {Option C} — {pros / cons}
- **Decision:** {chosen option}
- **Rationale:** {why this option was chosen over alternatives}
- **Trade-offs:** {what is sacrificed or accepted}
- **Implements:** REQ-001, REQ-002
- **Status:** proposed | accepted | superseded

### DES-002 — {decision title}

- **Context:** {what situation or requirement drives this decision}
- **Options Considered:**
  1. {Option A} — {pros / cons}
  2. {Option B} — {pros / cons}
- **Decision:** {chosen option}
- **Rationale:** {why this option was chosen}
- **Trade-offs:** {what is sacrificed or accepted}
- **Implements:** REQ-003
- **Status:** proposed | accepted | superseded

## Component Diagram

_Carried over sprint to sprint. Description or diagram of component structure and dependencies._

```
[Component A] --> [Component B]
[Component A] --> [Component C]
[Component B] --> [Component D]
```

## Interface Contracts

_Carried over sprint to sprint._

### Interface: {name}

- **Provider:** {component}
- **Consumer:** {component}
- **Contract:**
  - Input: {type and constraints}
  - Output: {type and constraints}
  - Errors: {error cases and responses}
  - Invariants: {conditions that always hold}

## Data Model

_Carried over sprint to sprint. Key entities and their relationships._

| Entity       | Key Fields              | Relationships          |
|-------------|-------------------------|------------------------|
|             |                         |                        |

## Shared State

_Carried over sprint to sprint. State that must be visible or consistent across multiple components/pages.
Formalize each piece: what it is, who reads/writes it, how it's stored, why it's shared.
This section is **mandatory**: if no shared state exists, write the explicit disclaimer line below._

| Name | Scope (components) | Mechanism | Rationale | Traces |
|------|-------------------|-----------|-----------|--------|
|      |                   |           |           |        |

_If no shared state applies to this sprint: replace the table with:_
**_No shared state identified — components are independent._**

## Technology Choices

_Carried over sprint to sprint._

| Area          | Choice       | Rationale                        | Alternatives Considered |
|---------------|-------------|----------------------------------|------------------------|
|               |             |                                  |                        |

## Open Questions

_Open **design** questions needing resolution. Structured entries auto-consumed by the **activity-entry scan** (spec P6); resolution fields stay empty until the question is resolved. On carry-over to the next sprint, only `status: pending` questions are kept._

- **OQ-NNN** — {question needing resolution}
  - resolves_in: ASSESS | PLAN | REQS | DESIGN
  - impact: scope-shaping | behavioral | architectural | cosmetic
  - status: pending
  - raised_at: {raising artefact ID, e.g., DES-001}
  - resolved_at: ""
  - resolved_in: ""
  - answer: ""
  - answered_by: ""
  - confidence: ""
  - traces: []

## Inform-tier Decisions

> Low-risk autonomous decisions made during design (Step 7 closure).
> Each was individually below the Gate threshold (P7). Reviewed as a batch
> at activity closure — the user can promote any to a Gate decision.

- _{decision 1}_
- _{decision 2}_

_A `## Security Notes` section is appended on demand by `/gse:design` Step 5.5 — Security design pass (LOW findings); no empty placeholder heading is pre-created._
