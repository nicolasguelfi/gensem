# Decision Journal

<!-- Append DEC-NNN entries below. Gate/Inform: full format. Auto-tier: logged in decisions-auto.log. -->
<!-- Target: .gse/decisions.md -->
<!-- This is the AUTHORITATIVE format — spec §11 and activities reference this template. -->

## Format

Each DEC-NNN entry follows this canonical structure — the single DEC format; activities and spec §11.2 — Format follow it. The `sprint:` field is REQUIRED — it lets `/gse:compound` Axis 2 filter entries by sprint.

### DEC-NNN — <Short title>

- **Sprint:** {NN}                           <!-- integer sprint number; `null` for pre-sprint-1 decisions (e.g., Intent Capture, Adopt Mode choices) -->
- **Type:** scope-shaping | architectural | methodology-deviation | behavioral | cosmetic
- **Tier:** Gate | Inform | Auto             <!-- per spec §P7 — Risk-Based Decision Classification -->
- **Date:** YYYY-MM-DD
- **Activity:** /gse:<activity>                <!-- the activity that raised the decision -->
- **Branch:** <branch name>                  <!-- optional -->
- **Decision:** <what was decided, one sentence>
- **Context:** <why this decision was needed — the situation that prompted it>
- **Options considered:** <if Tier=Gate: list the options presented to the user; otherwise: "not applicable (Inform/Auto tier)">
- **Chosen:** <the selected option>          <!-- Tier=Gate only -->
- **Excluded alternative:** <choice-Gates with P8 consequence analysis only: the credible option deliberately NOT offered + exclusion reason (spec §P8 — anti-framing rule); omit this line otherwise>
- **Rationale:** <why this option was chosen — link to requirements, constraints, or trade-offs>
- **Consequence horizon:**                   <!-- choice-Gates with P8 analysis: the CHOSEN option's horizons only; omit otherwise -->
  - **Now:** <immediate effect>
  - **3 months:** <medium-term effect>
  - **1 year:** <long-term effect>
- **Reversibility:** High cost | Medium cost | Low cost   <!-- Tier=Gate; omit otherwise -->
- **Review trigger:** <when to revisit this decision>     <!-- optional -->
- **Traces:**                                <!-- optional, lists of related artefact IDs -->
  - derives_from: [OQ-NNN | REQ-NNN | DES-NNN | ...]
  - impacts: [DES-NNN | TASK-NNN | ...]
  - supersedes: [DEC-NNN]
- **Status:** draft | accepted | superseded
- **Decided by:** user | agent

<!-- Begin DEC entries below this line. Entries are appended chronologically. -->
