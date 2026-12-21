# Decision Journal

<!-- Append DEC-NNN entries below. Gate/Inform: full format. Auto-tier: one line each in decisions-auto.log (spec §11.3 — Auto Decisions). -->
<!-- Target: .gse/decisions.md -->
<!-- This is the AUTHORITATIVE format — spec §11 and activities reference this template. -->

## Format

Each DEC-NNN entry follows this canonical structure — the single DEC format; activities and spec §11.2 — Format follow it. The `sprint:` field is REQUIRED — it lets `/gse:compound` Axe 2 filter entries by sprint.

### DEC-NNN — <Short title>

- **Sprint:** {NN}                           <!-- integer sprint number; `null` for pre-sprint-1 decisions (e.g., Intent Capture, Adopt Mode choices) -->
- **Type:** scope-shaping | architectural | methodology-deviation | behavioral | cosmetic
- **Tier:** Gate | Inform | Auto             <!-- per spec §P7 — Risk-Based Decision Classification -->
- **Date:** YYYY-MM-DD
- **Activity:** /gse:<activity>                <!-- the activity that raised the decision -->
- **Branch:** <branch name>                  <!-- optional -->
- **Decision:** <what was decided, one sentence>
- **Context:** <why this decision was needed — the situation that prompted it>
- **Options considered:** <if Tier=Gate: list the options presented to the user; for a delegated or pending Gate (the user did not see it): every option with its consequence in one line, and the one recommended; otherwise: "not applicable (Inform/Auto tier)">
- **Chosen:** <the selected option>          <!-- Tier=Gate only; empty while Status is pending -->
- **Excluded alternative:** <choice-Gates with P8 consequence analysis only: the credible option deliberately NOT offered + exclusion reason (spec §P8 — anti-framing rule); omit this line otherwise>
- **Rationale:** <why this option was chosen — link to requirements, constraints, or trade-offs>
- **Consequence horizon:**                   <!-- choice-Gates with P8 analysis: the CHOSEN option's horizons only; omit otherwise -->
  - **Now:** <immediate effect>
  - **3 months:** <medium-term effect>
  - **1 year:** <long-term effect>
- **Reversibility:** High cost | Medium cost | Low cost   <!-- Tier=Gate; omit otherwise -->
- **Review trigger:** <when to revisit this decision>     <!-- optional; on a pending entry: leave it out (the Gate is asked again as soon as the user can answer), unless the answer must wait for a named event -->
- **Traces:**                                <!-- optional, lists of related artefact IDs -->
  - derives_from: [OQ-NNN | REQ-NNN | DES-NNN | ...]
  - impacts: [DES-NNN | TASK-NNN | ...]
  - supersedes: [DEC-NNN]
- **Status:** draft | pending | accepted | superseded
  <!-- pending: a Gate that was raised and has no answer yet — nothing was applied (spec §P4 — Human-in-the-Loop by Default, "No implicit consent") -->
- **Decided by:** user | agent | agent (delegated)
  <!-- user: the user answered the Gate. agent: Inform or Auto tier only. agent (delegated): a Gate answered by the agent under
       `decisions.delegate_gates`, or left to the agent by the user at that Gate (spec §P7 — Level of automation).
       A Gate-tier entry never carries plain `agent`; a pending entry carries `—`. -->
- **Reviewed:** YYYY-MM-DD — kept | reopened (DEC-NNN)
  <!-- delegated entries only: written by /gse:deliver Step 1.7 — Delegated Decisions Review; omit otherwise -->

<!-- Begin DEC entries below this line. Entries are appended chronologically. -->
