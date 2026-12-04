---
gse:
  type: test
  sprint: 1
  branch: gse/sprint-{NN}/integration    # replaced at instantiation by /gse:tests
  traces:
    derives_from: []                   # e.g., [TASK-005] — task being tested
    implements: []                     # e.g., [REQ-001, DES-001] — doc-level rollup; per-TST links use validates / enforces (spec P6 — Trace link types)
    decided_by: []                     # e.g., [DEC-007] — shaping decisions (esp. for policy tests)
  status: draft                        # draft | reviewed | approved | seeded
                                       # seeded = written by /gse:compound Step 4.5 — Sprint Consolidation for the NEXT sprint
                                       # (Test Strategy + Test Data only), not yet worked on; the first activity that edits it sets status: draft
  # carried_from: NN                   # seeded files only — sprint number the content was carried from (kept when status turns draft)
  created: ""
  updated: ""
---

# Test Definitions — Sprint {sprint}

> Test ID convention: TST ids are project-unique and never reused — the next id is the
> highest TST number found in any sprint (`docs/sprints/` and `docs/archive/`) + 1. There are
> no per-level ID ranges: in this single-document form, each TST's `**Level:**` bullet is
> authoritative (the frontmatter `level:` field remains authoritative for standalone TST files).
> Each TST names the REQs it checks in its `**Validates:**` bullet.
>
> Carry-over: TST definitions stay in the sprint where they were written. Only the
> `## Test Strategy` and `## Test Data` sections are carried to the next sprint.

## Test Strategy

- **Domain:** {web | api | cli | data | mobile | embedded | library | scientific | other}
- **Pyramid target:** Unit {N}% / Integration {N}% / E2E {N}% / Policy {N}%
- **Coverage target:** {N}%
- **Framework:** {pytest | jest | ...}
- **Rationale:** {three reasons drawn from this project: domain, risks, must-REQ priorities, quality gaps}
- **Alternative considered:** {one credible alternative and its consequences (Now / 3 months / 1 year)}
- **Revisit when:** {what would change this strategy: new domain or sub-domain, security-sensitive module, new HIGH quality gap, mode change}
- **CI:** {which levels run in CI, on which event}

## Unit Tests

### TST-001 — {test title}

- **Validates:** REQ-001
- **Component:** {module or class under test}
- **Scenario:** {what is being tested}
- **Given:** {preconditions}
- **When:** {action}
- **Then:** {expected outcome}
- **Edge cases:**
  - {edge case 1}
  - {edge case 2}
- **Level:** unit

### TST-002 — {test title}

- **Validates:** REQ-001
- **Component:** {module or class under test}
- **Scenario:** {what is being tested}
- **Given:** {preconditions}
- **When:** {action}
- **Then:** {expected outcome}
- **Level:** unit

## Integration Tests

### TST-003 — {test title}

- **Validates:** REQ-001, REQ-002
- **Components:** {components interacting}
- **Scenario:** {integration scenario}
- **Setup:** {fixtures, test data, external mocks}
- **Steps:**
  1. {step}
  2. {step}
- **Expected:** {integrated behavior}
- **Teardown:** {cleanup}
- **Level:** integration

## E2E Tests

> **E2E Evidence (default):** every E2E test captures a final screenshot as execution evidence (saved to `tests/e2e/screenshots/` or the framework's default screenshot directory). Screenshots are preserved per campaign for visual verification and regression diffing. This is **distinct** from full visual-regression testing (activated via `/gse:tests --visual`), which adds pixel-diff comparison against reference images.

### TST-004 — {test title}

- **Validates:** REQ-001
- **User flow:** {complete user journey}
- **Preconditions:** {system state, test user}
- **Steps:**
  1. {user action}
  2. {expected response}
  3. {user action}
  4. {expected response}
- **Success criteria:** {what constitutes a pass}
- **Level:** e2e

## Policy Tests

> Enforce structural rules on the codebase via static analysis (no runtime).
> Derived from design decisions (DEC-) and architecture rules in design.md.
> Baseline: 5% of test pyramid (spec §6). Raisable to 10-15% for strict-architecture projects.

### TST-005 — {rule name}

- **Enforces:** {one-sentence rule, e.g., "src/domain/** must not import src/ui/**"}
- **Source:** {DEC-NNN or design.md section reference}
- **Tool:** {pytest-archon | ts-arch | ArchUnit | eslint-plugin | custom}
- **Traces:**
  - enforces: [{DEC-NNN, design-section-ref}]
- **Level:** policy

## Test Data

| Dataset        | Purpose              | Location                  |
|---------------|----------------------|---------------------------|
|               |                      |                           |

## Coverage Map

| Requirement | Unit Tests       | Integration | E2E      | Risk Level |
|-------------|------------------|-------------|----------|------------|
| REQ-001     | TST-001, TST-002 | TST-003     | TST-004  | high       |
| REQ-002     |                  | TST-003     |          | medium     |

## Notes

_Test environment requirements, known limitations, or special setup instructions._
