# P3 — Artefacts Are Everything

**Category:** Foundations (definitional — the tracking obligation is owned and audited by P6 + spec §12.2. See spec §2 intro taxonomy.)
**Principle:** Every project file is an artefact — code, requirements, design, tests, configuration, plans, decisions, and learning notes — tracked and managed uniformly.

## Description

In GSE-One, the concept of "artefact" is deliberately broad. An artefact is any file that contributes to the project's knowledge base, whether it is source code, a requirements specification, a design diagram, a test case, a configuration file, a sprint plan, an architectural decision record, or a learning note. There is no second-class citizen: a decision log is as much a managed artefact as a Python module.

This principle ensures that nothing falls through the cracks. Every piece of project knowledge is tracked, versioned, and traceable (P6). The agent treats all artefacts with the same rigour: they have identifiers, frontmatter metadata, sprint associations (P1), and lifecycle states.

## Operational Rules

1. **Artefact types** — The following artefact types are recognized:
   | Type | Prefix | Description | Examples |
   |------|--------|-------------|----------|
   | `requirement` | REQ- | What the system must do or be | User stories, constraints, NFRs |
   | `design` | DES- | How the system is structured | Architecture docs, component designs, API specs |
   | `code` | — | Implementation files | Python modules, scripts, configurations |
   | `test` | TST- | Verification artefacts | Test cases, test plans, test reports |
   | `doc` | — | Documentation | User guides, tutorials, READMEs |
   | `config` | — | Configuration | CI/CD configs, environment settings, tool configs |
   | `import` | SRC- | Imported external content | External source with provenance (traced in `.gse/sources.yaml`) |

   Beyond the artefact-type prefixes above, further tracked entities carry their own ID prefixes (DEC-, TASK-, RVW-, LRN-, …). The complete ID-prefix catalog (12 prefixes) is defined in spec §P6 — Traceability, the single source of truth — no copy is maintained here.

2. **YAML frontmatter** — Every artefact MUST have YAML frontmatter with at minimum:
   ```yaml
   ---
   id: REQ-012
   artefact_type: requirement
   title: "User can reset password via email"
   sprint: 3
   status: draft | reviewed | approved | retired
   created: 2026-01-15
   updated: 2026-01-18
   author: human | agent | pair
   traces:
     derives_from: [REQ-001]
     tested_by: [TST-030, TST-031]
   ---
   ```

3. **No orphan files** — Every file in the project directory (excluding `.git/`, `__pycache__/`, and other tool-generated directories) MUST be either:
   - A tracked artefact with proper frontmatter, OR
   - Listed in a project manifest as an infrastructure file (e.g., `pyproject.toml`, `.gitignore`)

4. **Artefact lifecycle** — Requirements, design and test documents follow the lifecycle `draft` -> `reviewed` -> `approved`; each REQ carries the same states in its `**Status:**` bullet. A REQ that no longer applies becomes `retired` — optionally replaced by another REQ through the `supersedes` / `superseded_by` links (P6). Retired artefacts are never deleted: a retired REQ moves to the `## Retired Requirements` section of reqs.md and keeps its id forever. A sprint document written in advance for the next sprint by `/gse:compound` Step 4.5 — Sprint Consolidation carries the file-level status `seeded` until an activity first edits it (it then becomes `draft`). Work items (TASK-) follow their own status lifecycle in `.gse/backlog.yaml`.

5. **Uniform treatment** — The agent applies the same quality standards to all artefact types. A sprint plan receives the same frontmatter discipline as a source code module. A learning note receives the same traceability as a requirement.

6. **File-system organization** — Artefacts are organized by type in the project structure:
   ```
   project/
   ├── .gse/                  # Methodology state (backlog.yaml with TASK-, plan.yaml, decisions.md with DEC-, …)
   ├── docs/
   │   ├── intent.md          # INT- project intent
   │   ├── sprints/sprint-NN/ # Per sprint: reqs.md (REQ-, complete current state, carried over),
   │   │                      #   design.md (DES-), test-strategy.md (TST-), review.md (RVW-),
   │   │                      #   compound.md, alignment.md, release.md
   │   ├── archive/           # Older sprint folders moved by /gse:compound Step 5 — Sprint Archival
   │   ├── learning/          # LRN- artefacts
   │   └── glossary.md        # Project glossary (P2)
   ├── src/                   # Produced source code (no ID prefix — traced via TASK/DES/REQ)
   ├── tests/                 # TST- artefacts
   └── config/                # Produced configuration (no ID prefix)
   ```

## Examples

**Agent creating a new artefact:**
```
Agent: Creating decision record DEC-003 for the database choice.
File: docs/decisions/DEC-003-database-selection.md

---
id: DEC-003
artefact_type: decision
title: "Select SQLite for local development database"
sprint: 2
status: done
created: 2026-01-20
author: pair
traces:
  derives_from: [REQ-005, REQ-008]
  impacts: [DES-004, SRC-010]
---
```

**Agent detecting an orphan file:**
```
Agent: I notice `scripts/cleanup.sh` has no frontmatter and is not in the
infrastructure manifest. Should I:
1. Add it as artefact SRC-045 with proper metadata
2. Add it to the infrastructure manifest
3. Discuss
```
