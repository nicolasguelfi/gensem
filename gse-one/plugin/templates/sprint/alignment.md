---
gse:
  type: alignment
  sprint: 1
  branch: gse/sprint-{NN}/integration    # replaced at instantiation by /gse:compound
  traces:
    decided_by: []                     # e.g., [DEC-NNN] — REQ id guard override, when one was recorded
  status: draft                        # draft | reviewed | approved
  created: ""
  updated: ""
---

# Alignment — Sprint {sprint}

> Written by `/gse:compound` Step 4.5 — Sprint Consolidation (Full mode only), after the
> next sprint's starting files were seeded in `docs/sprints/sprint-{NN+1}/`. It checks that
> requirements and tests still agree across the whole project (all sprints, archive included).
> Read by the next `/gse:plan` Step 0.7 as an Inform display (no question asked).

## Summary

| Measure                          | Count |
|----------------------------------|-------|
| REQs active (end of sprint)      |       |
| REQs added this sprint           |       |
| REQs changed this sprint         |       |
| REQs retired this sprint         |       |
| TSTs added this sprint           |       |

_Feature slugs inferred during carry-over (REQs that had none):_ {list, or "none"}

## Requirements ↔ Tests

_Findings of the `traceability` check (`project-audit.py --check traceability`), or the line below._

| Severity | Finding                               | IDs                  |
|----------|---------------------------------------|----------------------|
|          |                                       |                      |

_When the check finds nothing, replace the table with:_ **No problem found.**

## Design overview changes

_Changes this sprint to the carried-over overview sections of design.md (Architecture Overview,
Component Diagram, Interface Contracts, Data Model, Shared State, Technology Choices), one line
each — or "No change"._

- {section} — {one-line change}

## Carried open questions

_Open questions still `status: pending`, carried into the next sprint's reqs.md / design.md._

| OQ ID  | Question                 | From file   |
|--------|--------------------------|-------------|
|        |                          |             |

## REQ id guard

_Either the line below, or the DEC- recorded when the user chose Override — proceed anyway
(a REQ id present in an earlier reqs.md is missing from the seeded one)._

No REQ id lost: OK
