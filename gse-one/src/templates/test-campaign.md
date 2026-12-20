---
gse:
  id: TCP-{NNN}                        # unique campaign ID, allocated sequentially per project
  type: test-campaign
  sprint: 1                            # numeric sprint number
  branch: gse/sprint-01/feat/auth      # git branch tested
  traces:
    implements: [REQ-001]              # requirements validated
    derives_from: [TASK-001]           # task that triggered this campaign
  created: ""                          # ISO 8601 date
---

# Test Campaign TCP-{NNN} — Sprint {sprint} / TASK-{id}

## Summary

<!-- tools/evidence.py reads the Executed / Passed / Failed / Code coverage lines below: keep their wording. -->

- Executed: 0 tests (0 unit, 0 integration, 0 E2E)
- Passed: 0 (0%)
- Failed: 0
- Duration: 0 seconds
- Code coverage: 0%

## Failures

| ID | Test | Expected | Got | Linked to |
|----|------|----------|-----|-----------|
|    |      |          |     |           |

## Evidence

- [Screenshot 1](tests/evidence/sprint-{sprint}/TASK-{id}/screenshot.png)
- [Failure video](tests/evidence/sprint-{sprint}/TASK-{id}/failure.mp4)

## Coverage

| Module | Coverage | Delta from previous |
|--------|----------|---------------------|
|        |          |                     |

## Requirements Coverage

| REQ ID | Test Cases | Status |
|--------|------------|--------|
|        |            |        |

## Risk Coverage

| Risk Area | Test Depth | Confidence |
|-----------|------------|------------|
|           |            |            |

## Notes

_Observations, known issues, or follow-up actions._
