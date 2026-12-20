---
name: "gse-tests"
description: "Define test strategy, set up environment, write tests, execute campaigns, produce evidence. Triggered by /gse:tests."
---


# GSE-One Tests — Testing Strategy

Arguments: $ARGUMENTS

## Options

| Flag / Sub-command | Description |
|--------------------|-------------|
| (no args)          | Show current test status and suggest next action |
| `--strategy`       | Define or update the test strategy for the project |
| `--setup`          | Set up test environment and framework |
| `--run`            | Execute the full test suite |
| `--run <test-id>`  | Execute a specific test (e.g., `TST-005`) |
| `--run --level <level>` | Execute only tests at a specific level (`unit` \| `integration` \| `e2e` \| `visual` \| `performance` \| `policy` — the full frontmatter enum of Step 3) — used by `/gse:deliver` Step 1.5 Guardrail 2 to remediate uncovered declared levels (spec §9.3.1) |
| `--visual`         | Run visual/screenshot tests (web/mobile projects) |
| `--coverage`       | Generate and display code coverage report |
| `--evidence`       | Produce test evidence package for the current sprint |
| `--review-strategy` | Run the strategy review pass manually (tag `[STRATEGY]`, see spec §6.5) |
| `--review-specs`   | Run the TST- specifications review pass manually (tag `[TST-SPEC]`, see spec §6.5) |
| `--deep-review`    | Run both strategy and TST-spec review passes, regardless of auto-triggers |
| `--help`           | Show this command's usage summary |

## Prerequisites

Before executing, read:
1. `.gse/status.yaml` — current sprint number
2. `.gse/config.yaml` — project configuration (language, framework, domain)
3. `.gse/profile.yaml` — user preferences
4. `docs/sprints/sprint-{NN}/reqs.md` — requirements to test against (including quality coverage matrix and checklist results from Step 7)
5. `docs/sprints/sprint-{NN}/design.md` — design to test against
6. `docs/sprints/sprint-{NN}/test-reports/` — existing test reports (if any)
7. `.gse/status.yaml` — project health metrics (health section)

## Workflow

### Step 0 — Sprint Freeze Check (Hard guardrail)

Before any other work, verify the current sprint is writeable (orchestrator — Sprint Freeze Invariant; spec §14.3 — lifecycle guardrail 3 "Sprint Freeze"). Read `.gse/plan.yaml`. If absent (Micro mode), skip this check. If `plan.yaml.status == active`, proceed to Step 1. If `plan.yaml.status ∈ {completed, abandoned}`, the current sprint is **frozen**: do NOT write into `docs/sprints/sprint-{NN}/`. Present the Sprint Freeze Gate:

> **Question:** The current sprint (S{NN}) plan status is `{completed|abandoned}` — it is frozen. Its sprint artefacts cannot be changed.
>
> **Options:**
> 1. **Start next sprint now** (recommended, default) — I'll run the next-sprint opening sequence: in Lightweight mode `/gse:plan --strategic`; in Full mode `/gse:collect` > `/gse:assess` > `/gse:plan --strategic`. Once Sprint S{NN+1} is active, I'll run `/gse:tests` there.
> 2. **Cancel** — Abort this `/gse:tests` invocation. No changes will be made.
> 3. **Discuss** — Explore the trade-offs.

On option 1: invoke the mode-appropriate opening sequence inline; after promotion, re-read `.gse/status.yaml → current_sprint` and `.gse/plan.yaml → status`, then proceed to Step 1 in the new sprint context. On option 2: stop execution. On option 3: explain the Sprint Freeze invariant, then re-present the Gate.

*Note — no Quick fix option here (unlike `/gse:task` and `/gse:produce`): this activity writes sprint artefacts, not code, so the quick path (`/gse:task --quick`) does not apply.*

### Step 1 — Strategy (`--strategy`)

**Test strategy is derived from three sources:**
- **Validation tests** (acceptance, E2E) → derived from **REQS acceptance criteria** (Given/When/Then). Each acceptance criterion in `reqs.md` becomes a TST- artefact with `traces.validates: [REQ-NNN]`. These verify the app does what the user asked.
- **Verification tests** (unit, integration) → derived from **DESIGN decisions** (DES-). These verify the code is built correctly (interfaces, module boundaries, data contracts).
- **Policy tests** (new in v0.35, spec §6 Policy column) → derived from **structural rules** captured in `design.md` (Component Diagram, Shared State, Architecture Overview) and in `decisions.md` (DEC- entries with architectural intent). These guard the codebase's shape via static analysis (no runtime). Examples: layering enforcement, license compliance, naming conventions, file-size limits. Baseline 5% of the pyramid, raisable to 10-15% for strict-architecture projects.

**Prerequisite:** REQS must exist with testable acceptance criteria. DESIGN should exist if applicable. If either is missing, report and redirect to the missing activity.

**Start from the previous sprint's strategy.** The `## Test Strategy` and `## Test Data` sections are carried from sprint to sprint; the TST definitions stay in the sprint that wrote them.
- **Seeded file** (`docs/sprints/sprint-{NN}/test-strategy.md` with `gse.status: seeded`, written by `/gse:compound` Step 4.5 — Sprint Consolidation) → it already holds the carried strategy: **review it, do not re-copy it**. Set `status: draft` on the first edit and keep `carried_from`.
- **No file in the current sprint** → copy the `## Test Strategy` and `## Test Data` sections of the latest `test-strategy.md` found in `docs/sprints/` or `docs/archive/` (highest sprint number, looking back past sprints without one). No question is asked.

Either way, state only what changes for this sprint (new or changed REQs and DES-, a new domain or sub-domain, a new security-sensitive module, a new HIGH quality gap, a mode change); "no change" is a valid one-line answer. Derive from scratch only on the first sprint or when no earlier file exists. A carried-over file is brought to the current template: if it lacks the `Rationale`, `Alternative considered`, `Revisit when` or `CI` lines, add them.

For beginners: "I'll take each feature description you confirmed and turn it into a checklist of things to verify. Some checks are from the user's point of view (does the app do what you want?) and some are technical (is the code structured correctly?)."

Define the test pyramid calibrated by project domain. **The canonical distribution is defined in the spec §6.1** (columns: Unit / Integration / E2E-Visual / Acceptance / Policy / Other) and covers 8 domains: Web frontend, API backend, CLI tool, Data pipeline, Mobile, Library/SDK, Embedded, Scientific. The agent reads the appropriate row from that table based on `config.yaml → project.domain`; when `config.yaml → testing.pyramid` is `custom`, the percentages already written in the strategy file win over the row.

**Monorepo sub-domains:** When `config.yaml → project.sub_domains` is defined, create a separate pyramid section per sub-domain in the test strategy. For example:
- `frontend/` (domain: web) → web pyramid from spec §6.1
- `backend/` (domain: api) → api pyramid from spec §6.1
Files outside any sub-domain path use the top-level `project.domain` pyramid as fallback.

The strategy document defines:
- Test pyramid distribution for this project (or per sub-domain if applicable)
- Coverage targets per level
- Test naming conventions (TST-NNN)
- Test data management approach
- CI/CD integration plan
- **Validation test derivation** (see below)

#### Validation test derivation (from REQS acceptance criteria)

**This is the concrete link between test-driven requirements and test execution.**

`reqs.md` holds every REQ of the project (carried over from sprint to sprint). Derive TSTs **only for the REQs that are new or changed this sprint** (`**Since:**` or `**Changed:**` = current sprint) — older REQs keep the TSTs written in earlier sprints:
- **Changed REQ** → re-check its existing TSTs (found in any sprint, archive included): update or replace those whose Given/When/Then no longer matches.
- **Retired REQ** → flag each TST that still validates it: retarget it to the REQ that supersedes it, or mark it retired. Never derive a new TST for a retired REQ.

For each acceptance criterion (Given/When/Then) of these REQs, create a corresponding TST- artefact:

1. **One TST per scenario** — Each Given/When/Then scenario in a REQ becomes at least one test
2. **Naming** — TST ids are project-unique, never reused: next id = highest TST number in any sprint (`docs/sprints/` and `docs/archive/`) + 1. The `**Level:**` bullet, not the number, tells the level.
3. **Exact conditions** — The test MUST check the exact conditions stated in the criterion, not a different interpretation
4. **Traceability** — Each TST in `test-strategy.md` carries a `- **Validates:** REQ-NNN` bullet (standalone TST files: `traces.validates: [REQ-NNN]`)
5. **Distinction from verification tests** — Validation tests (from REQS) verify the app does what the user asked. Verification tests (from DESIGN) verify the code is built correctly. Both appear in the test campaign summary but are clearly labeled.

Example derivation:
```
REQ-003 — Filter books by month read
  Scenario 1: Given 5 books read across 3 months,
              When filtering by "March 2026",
              Then only the 2 March books appear
  
  → TST-007: filterByMonth returns only March books
    **Validates:** REQ-003

  Scenario 2: Given no books read in April,
              When filtering by "April 2026", 
              Then an empty list is shown
  
  → TST-008: filterByMonth returns empty for month with no data
    **Validates:** REQ-003
```

For beginners: "For each feature you confirmed in the requirements, I'll create a test that checks it works exactly as described."

#### Policy test derivation (from DESIGN and DECISIONS — new in v0.35)

For each structural rule in `design.md` or `decisions.md`, propose a corresponding policy test:

1. **Scan `design.md`** — specifically *Architecture Overview*, *Component Diagram*, and *Shared State* sections. If layered architecture is documented (e.g., "domain layer / storage layer / UI layer"), propose a policy test enforcing the layering.
2. **Scan `decisions.md`** — DEC- entries with architectural intent (e.g., *"DEC-005: framework-free domain module"*). Each such decision becomes a candidate policy test.
3. **Apply domain baseline** — read `config.yaml → project.domain` and use the Policy percentage from the spec §6.1 pyramid (default: 5%). Adjust upward if the project has strict architecture or licensing requirements.

**Proposals are Inform-tier** — each candidate policy test is presented with:
- The rule being enforced (one sentence)
- The source (DEC-NNN or design section)
- A concrete tool recommendation based on the project language (see the design doc "Policy tests — Design Mechanics" table: `pytest-archon` for Python, `ts-arch` for TypeScript, `ArchUnit` for Java, etc.)

The user accepts, adjusts, or declines each proposal. Each accepted policy test gets its own TST-NNN artefact with `level: policy` in its frontmatter and `traces: { enforces: [DEC-NNN, design-section-ref] }`.

**Policy tests must be:**
- **Fast** — full run in seconds (static scan, no runtime)
- **Deterministic** — pass/fail is a function of code state, not environment
- **Actionable on failure** — the error message names the violating file + the rule + a fix hint

They run at the same trigger points as other test levels (pre-commit hook, CI, `/gse:tests --run`).

#### Quality-driven tests (from REQS quality checklist)

When the requirements phase identifies quality gaps via the ISO 25010-inspired checklist (Step 7 of `/gse:reqs`), the test strategy must include corresponding tests to close those gaps. Read the quality coverage matrix in `reqs.md` and for each gap that was **not deferred or acknowledged**:

1. **Create a TST- artefact** targeting the gap — e.g., a load test for an unspecified performance threshold, a security test for missing rate limiting
2. **Link via `quality_gap` trace** — Each gap-closing test carries `traces: { validates: [REQ-NNN], quality_gap: true }` to distinguish it from standard validation tests
3. **Assign to the appropriate pyramid level** — These are not a new pyramid level; they are constraints on existing levels (unit for performance conditions, integration for security contracts, E2E for accessibility)

Example:
```
Quality gap: REQ-005 "API response time" — stress test conditions not specified
  → TST-050: Load test with 500 concurrent users for 5 minutes
    traces: { validates: [REQ-005], quality_gap: true }
    level: performance
```

For beginners: "The quality checklist found some details we should verify with tests. I'll add those tests to the plan."

Save to `docs/sprints/sprint-{NN}/test-strategy.md`, always filling (first sprint or carried over) the `Rationale`, `Alternative considered`, `Revisit when` and `CI` lines of its Test Strategy section (format in `plugin/templates/sprint/tests.md`).

**State the recommendation (Inform — no new question).** Close the strategy with the recommended approach, **three reasons drawn from this project** (domain, risks, must-REQ priorities, quality gaps) and **one credible alternative with its consequences** (P8 horizons: Now / 3 months / 1 year) — the same reasons and alternative as written in the file's `Rationale` and `Alternative considered` lines. The choice between writing each acceptance test first (`atdd`) and testing after the code is part of it, not a separate question. Expertise sets the vocabulary only; for a beginner the recommendation is folded into the plain-language summary they already confirm. The user may change it; nothing blocks.

#### Strategy review pass (spec §6.5 — STRATEGY tier)

After saving the strategy, check the auto-trigger conditions. The strategy review runs when **any** of the following is true:
- `config.yaml → project.domain` is security-sensitive (auth / crypto / payment / PII)
- The current sprint's `complexity_budget > 15`
- The flag `--review-strategy` or `--deep-review` was passed

When the review fires, spawn the `test-strategist` sub-agent (see `plugin/agents/test-strategist.md`, "Strategy checklist") on the just-saved `test-strategy.md`. Findings are tagged `[STRATEGY]` and written into `docs/sprints/sprint-{NN}/review.md` using the standard RVW-NNN format. HIGH findings block `/gse:produce` (Hard guardrail) until resolved; MEDIUM / LOW warn but do not block.

**Agent call:**
- **Agent and why** — `$([ -s .gse/registry ] && cat .gse/registry || cat ~/.gse-one)/agents/test-strategist.md`, spawned in a fresh sub-agent context to challenge the strategy before any test is written against it.
- **Checks** — the "Strategy checklist" of `plugin/agents/test-strategist.md` (tier STRATEGY).
- **Returns** — RVW-NNN findings with `perspective: test-strategist`, tagged `[STRATEGY]`, written into `docs/sprints/sprint-{NN}/review.md`; blocking rule above.
- **If it cannot be spawned** — run the pass inline AND emit an Inform note (*"[Inform] Strategy review running inline — sub-agent spawn unavailable on this runtime."*), same pattern as `/gse:review` Step 3 — Devil's Advocate.

When none of the triggers fire, skip this pass — the strategy is trusted on the fly to keep light sprints agile. The user can always force it later with `--review-strategy`.

> **Workflow structure note (Meta-2):** the next three `###` sections (Risk-Based Prioritization, Coverage Guardrail, Adaptation to User Expertise) are auxiliary transversal policies attached to Step 1's strategy work, not workflow steps — they keep their spec §6 section mapping; the Step sequence resumes at Step 2.

### Risk-Based Prioritization (Spec 6.1)

Not all code needs equal test coverage. Prioritize testing based on risk:

| Factor | Testing Priority | Action |
|--------|-----------------|--------|
| Module touched by a review finding (RVW) | **High priority** | Add regression tests |
| Module with a Gate-tier decision (DEC) | **Regression test mandatory** | Ensure decision is validated |
| Module imported from external source (SRC) | **Compatibility tests mandatory** | Verify in project context |
| Security-sensitive code (auth, crypto, input) | **Comprehensive coverage** | Unit + integration + edge cases |
| Simple configuration / static content | **Minimal tests** | Smoke test only |

### Coverage Guardrail (Spec 6.4)

When code coverage drops below the configured minimum (`config.yaml → testing.coverage.minimum`, default: 60%):

**Hard guardrail triggers:**
```
GUARDRAIL [HARD]: Code coverage is {current}% (minimum: {minimum}%).
Add tests before proceeding to DELIVER.
```
Gate: **Add tests** (default) / **Override — proceed anyway** (the user gives a one-sentence reason, recorded as a DEC- naming the guardrail; orchestrator — Blocks and their exits) — the coverage shortfall is listed in the release notes / **Discuss**. Lowering `testing.coverage.minimum` in `config.yaml` is a separate, durable choice, not an override.

The same applies to requirements coverage:
- 100% for `must` priority requirements
- 80% for `should` priority requirements

Risk coverage target: 100% of high-risk modules (security, Gate decisions, imports) must have dedicated tests.

### Adaptation to User Expertise (Spec 6.6)

The agent's testing behavior adapts to the user's level (`profile.yaml → dimensions.it_expertise`):

| Level | Agent's Testing Behavior |
|-------|------------------------|
| **Beginner** | The agent writes all tests, executes them, and shows visual results. "8 tests pass, 2 fail — here are the screenshots." No jargon. The user sees evidence, not code — except the acceptance test of each feature, shown in plain language before the code is written and confirmed by the user (`testing.strategy` `atdd`/`auto`, `/gse:produce` Step 3.1 — Acceptance Test First). |
| **Intermediate** | The agent proposes the test strategy, writes the tests, explains what each test verifies in plain language. The user can modify tests. Technical terms introduced progressively (P14). |
| **Advanced** | The agent discusses strategy (acceptance test first vs test-after — recorded as `testing.strategy` in `.gse/config.yaml`), proposes the test pyramid, co-writes tests with the user. Coverage targets are negotiated. |
| **Expert** | Full collaboration. The agent proposes advanced techniques (property-based testing, mutation testing, contract testing). The user drives, the agent assists. |

### Step 2 — Setup (`--setup`)

Detect project language and select the appropriate test framework:

| Language | Framework | Install Command | Config File |
|----------|-----------|----------------|-------------|
| Python | pytest | `uv add --group dev pytest pytest-cov` | `pyproject.toml` |
| JavaScript/TypeScript | vitest | `npm install -D vitest @vitest/coverage-v8` | `vitest.config.ts` |
| JavaScript (legacy) | jest | `npm install -D jest` | `jest.config.js` |
| Go | go test | (built-in) | — |
| Rust | cargo test | (built-in) | — |
| Java | JUnit 5 | (Maven/Gradle dependency) | `build.gradle` |

**Visual testing setup** (for web/mobile projects):

| Tool | Purpose | Install |
|------|---------|---------|
| Playwright | Browser automation + screenshots | `uv add --group dev playwright` / `npm install -D @playwright/test` |
| Percy | Visual regression (cloud) | Percy SDK for chosen language |

Steps:
1. Install test framework as dev dependency
2. Create test directory structure (`tests/unit/`, `tests/integration/`, `tests/e2e/`, `tests/e2e/screenshots/` for visual evidence, `tests/policy/` when policy tests are declared)
3. Create test configuration file
4. Create a sample test to verify setup works
5. Run the sample test to confirm green

**Default E2E screenshot capture:** when Playwright is installed, the generated `playwright.config.ts` MUST include `use: { screenshot: 'on', video: 'retain-on-failure' }` and each test MUST save a final screenshot explicitly (e.g., `await page.screenshot({ path: 'tests/e2e/screenshots/<spec>.png', fullPage: true })`). For Cypress: `screenshotOnRunFailure: true` in `cypress.config.ts` plus explicit `cy.screenshot()` in each test. Rationale: screenshot-as-evidence is the default methodology expectation (see template `tests.md` "E2E Evidence" note); visual regression (`--visual`) is a separate opt-in mode.

### Step 3 — Write Tests

For each new or changed requirement (REQ — see Step 1 — Strategy, Validation test derivation) and each design component (DES) of this sprint, generate tests at the appropriate level:

Each test has a unique identifier:

```yaml
---
gse:
  type: test
  level: unit | integration | e2e | visual | performance | policy
  sprint: {NN}
  branch: gse/sprint-{NN}/integration
  status: draft                        # draft | reviewed | approved
  created: "{YYYY-MM-DD}"
  updated: "{YYYY-MM-DD}"
  traces:
    derives_from: []                   # e.g., [TASK-005] — task being tested
    validates: [REQ-{NNN}]             # REQ acceptance criteria validated (validation tests)
    implements: []                     # e.g., [DES-003] — design elements verified (verification tests)
    enforces: []                       # e.g., [DEC-007, design-section-ref] — rules enforced (policy tests)
    decided_by: []                     # e.g., [DEC-007] — shaping decisions
---
```

Test file naming: `tests/{level}/test_{component}_{feature}.py` (Python example)

Test structure:
```python
# TST-007: filterByMonth returns only March books
# Traces: REQ-003 (filter books by month read), scenario 1
def test_filter_by_month_returns_only_march_books():
    """Given 5 books read across 3 months,
    when filtering by "March 2026",
    then only the 2 March books appear."""
    books = [book("2026-01-12"), book("2026-03-02"), book("2026-03-28"),
             book("2026-02-15"), book("2026-01-30")]

    result = filter_by_month(books, year=2026, month=3)

    assert [b.read_on for b in result] == ["2026-03-02", "2026-03-28"]
```

#### TST specs review pass (spec §6.5 — TST-SPEC tier)

After all TST- artefacts are drafted, check the auto-trigger conditions. The specs review runs when **any** of the following is true:
- At least one TST- carries `traces.quality_gap: true`
- The total count of TST- drafted in this sprint is ≥ 20
- The flag `--review-specs` or `--deep-review` was passed

When the review fires, spawn the `test-strategist` sub-agent (see `plugin/agents/test-strategist.md`, "Specifications checklist") on the TST- specs. The reviewer checks: exact Given/When/Then correspondence between each TST- and its source REQ-, absence of tautological tests, boundary / empty / error case coverage, coherence of `traces` fields, and that every REQ `priority: must` has at least one TST-. Findings are tagged `[TST-SPEC]` and written into `docs/sprints/sprint-{NN}/review.md`. HIGH findings block `/gse:produce` (Hard guardrail) until resolved.

**Agent call:**
- **Agent and why** — `$([ -s .gse/registry ] && cat .gse/registry || cat ~/.gse-one)/agents/test-strategist.md`, spawned in a fresh sub-agent context to check the TST- specs against their REQs before code is written to pass them.
- **Checks** — the "Specifications checklist" of `plugin/agents/test-strategist.md` (tier TST-SPEC).
- **Returns** — RVW-NNN findings with `perspective: test-strategist`, tagged `[TST-SPEC]`, written into `docs/sprints/sprint-{NN}/review.md`; blocking rule above.
- **If it cannot be spawned** — run the pass inline AND emit an Inform note (*"[Inform] TST specs review running inline — sub-agent spawn unavailable on this runtime."*), same pattern as `/gse:review` Step 3 — Devil's Advocate.

When none of the triggers fire, skip this pass to keep sprints with few or low-risk tests agile. The user can always force it later with `--review-specs`.

#### TST implementation tracking (deterministic, runs on every `--run`, `--evidence`, and as part of the specs review when fired)

Independent of the LLM-driven specs review above, a **deterministic cross-check** verifies that every TST-NNN declared in the strategy is actually backed by at least one test in the repo. The check is intentionally simple: declaration without implementation is a silent failure mode observed in real sessions (a TST-NNN appeared in `test-strategy.md` but no corresponding test was ever written, and no Gate caught it).

Algorithm:

1. **Enumerate declared TSTs.** Parse `docs/sprints/sprint-{NN}/test-strategy.md` for `### TST-NNN` headings and any TST-NNN with its own frontmatter file under `docs/sprints/sprint-{NN}/tests/` or `tests/`.
2. **Enumerate implemented TST references.** Grep the project's test tree (`tests/`, plus language-specific dirs like `src/**/__tests__/`, `cypress/`, `e2e/`) for the literal string `TST-NNN` in test code (test names, docstrings, comments, tags).
3. **Compute the difference.** Any declared TST-NNN with **zero** matches in step 2 is reported as unimplemented.
4. **Emit findings.**
   - **All declared TSTs implemented** → silent.
   - **Some declared TSTs not implemented** → emit one finding per missing TST, tagged `[TST-COVERAGE]`, severity **MEDIUM**, written to `docs/sprints/sprint-{NN}/review.md`. Non-blocking on `/gse:produce`. Becomes a Hard guardrail at `/gse:deliver` Step 1.5 Guardrail 2 only if the missing TST is at a declared level whose `TCP-` coverage is also absent (the existing level-coverage check then surfaces both layers of the gap).

Finding format:

```
RVW-NNN [MEDIUM] [TST-COVERAGE] — TST-NNN declared in test-strategy.md but not found in tests/
  perspective: test-strategist
  location: docs/sprints/sprint-{NN}/test-strategy.md §TST-NNN
  finding: "TST-NNN is declared in the test strategy but no test file references it."
  suggestion: "Implement the test in {suggested path based on level}, or mark the TST as deferred in test-strategy.md (add an Inform note)."
  searched: tests/, src/**/__tests__/, cypress/, e2e/
  status: open          # open | fixed — set to `fixed` by /gse:fix Step 5 — Update Findings
```

For beginners (P9): *"You said you would test {X}, but I cannot find the actual test in the code. Either I write it now, or we explicitly decide to skip it for this sprint."*

Detection convention — the literal string `TST-NNN` must appear somewhere in the test file. Acceptable forms: test name (`def test_TST_005_...`), docstring (`"""TST-005: ..."""`), inline comment (`# TST-005`), or framework tag (`@pytest.mark.tst("TST-005")`). The convention is intentionally lenient — the goal is to detect orphans, not to police naming style. False positives (a TST-NNN appears in a non-test file) are tolerated: if the test exists somewhere and the user can point to it, the check passes.

Rationale: this is a pure read-only deterministic check, no LLM cost, runs in < 1 second on any project. It closes a real gap observed in user sessions without adding any Gate or new activity surface.

### Step 4 — Execute (`--run`)

TESTS invokes the **canonical test run** defined in spec §6.3. Argument handling determines the scope:

| Invocation | Scope |
|------------|-------|
| `--run` (no arg) | Full suite |
| `--run TST-005` | Single test identified by TST-NNN |
| `--run --level unit` | All tests at the specified pyramid level (unit / integration / e2e / visual / performance / policy) |

Unlike PRODUCE, TESTS does **not** auto-generate missing tests — tests must already exist. If no tests exist for the requested scope, report and redirect to `--strategy` / Step 3.

All outputs (TCP-NNN campaign, test_evidence update on every covered TASK, inline summary, health refresh) are produced by the canonical run — no capture logic is duplicated here. Once the campaign report is written (its `Executed:` / `Passed:` / `Failed:` lines come from the test runner's output), write the evidence **with the tool, never by hand**: run `python3 "$([ -s .gse/registry ] && cat .gse/registry || cat ~/.gse-one)/tools/evidence.py" test --task TASK-{ID}`, once per covered TASK (`--campaign PATH` when the report covers several).

### Step 5 — Visual Testing (`--visual`)

For web and mobile projects, `--visual` invokes the canonical test run (spec §6.3) **with visual testing enabled**. The canonical run's screenshot analysis sub-step is mandatory in this mode: multimodal analysis of captured screenshots, `[VISUAL]`-tagged findings in the campaign, and video on failure when configured. See spec §6.3 "Screenshot analysis (visual runs only)" for the full behavior and best-effort caveat.

### Step 6 — Coverage (`--coverage`)

Generate code coverage report:

1. Run tests with coverage enabled:
   - Python: `uv run pytest --cov=src --cov-report=html --cov-report=term`
   - JS/TS: `npx vitest --coverage`
   - Go: `go test -coverprofile=coverage.out ./...`
2. Parse coverage results:
   - Total line coverage percentage
   - Per-file coverage breakdown
   - Uncovered lines/branches
3. Compare against targets from strategy
4. Flag files below threshold

### Step 7 — Sprint Evidence Package (`--evidence`)

Unlike the per-run TCP-NNN emitted by the canonical run (one per `--run` invocation, scoped to a single TASK or test), `--evidence` produces a **sprint-level aggregate** rolling up all TCPs of the current sprint.

Save to `docs/sprints/sprint-{NN}/test-reports/sprint-evidence-{date}.md`:

```yaml
---
gse:
  id: TCP-{NNN}                      # unique campaign ID (sprint-level aggregate)
  type: test-campaign
  title: "Sprint {NN} Evidence Package — {date}"
  sprint: {NN}
  status: done
  created: {date}
  author: agent
  traces:
    derives_from: [TCP-{NNN}, TCP-{NNN}, ...]  # the per-TASK campaigns rolled up
    implements: [REQ-{NNN}, ...]                # doc-level rollup: all REQs covered this sprint
---
```

Content includes:
- Test pyramid coverage vs targets
- Pass/fail summary by level (aggregated across all TCPs)
- Code coverage summary (weighted or latest, as appropriate)
- Requirements coverage matrix (which REQs have at least one passing test)
- Visual test results with screenshot references
- Failed tests with root cause analysis
- Recommendations for next sprint

Health dimensions and the dashboard are refreshed automatically because each underlying canonical run already updated them. `--evidence` only aggregates — it does not re-run tests.

### Framework Drift Detection

On each `--run` or `--setup`:

1. Compare the currently installed test framework version against `.gse/config.yaml`
2. If version has changed (e.g., someone ran `npm update`):
   - Report: "Test framework version changed: vitest 2.0.1 -> 2.1.0"
   - Check for breaking changes in changelog
   - Propose updating config if compatible

### Dependency Audit

If enabled in `.gse/config.yaml` (`testing.dependency_audit: true`):

1. Run audit tool:
   - Python: `uv run pip-audit`
   - JavaScript: `npm audit`
   - Go: `govulncheck ./...`
   - Rust: `cargo audit`
2. Report vulnerabilities by severity
3. Create TASK items in backlog for critical vulnerabilities
