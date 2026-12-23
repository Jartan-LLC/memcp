# User Stories: Document Cognee settings, deployment and known limitations

Status: review

---

## Part 1 — Story Review

*For the intent owner. Verify the user-visible behavior before coding starts.*

### Promise

**Before these stories:** an operator cannot find Cognee's settings, deployment requirement or limitations in the project's operator docs, and the changelog does not list Cognee as a selectable backend.

**After these stories:** `docs/reference.md`, `docs/deployment.md`, `.env.example` and `CHANGELOG.md` describe the same `MEMCP_BACKEND=cognee`, `COGNEE_API_BASE` and `COGNEE_API_KEY` settings, the choice of running memcp against an operator-supplied Cognee service, and the Cognee backend's known limitations, using no credential value.

### Behavior Map

| Story | User-visible change | Source intent captured | Main exclusion |
|-------|---------------------|-----------------------|----------------|
| ST-007 — Document Cognee settings, deployment and limitations | An operator reads the same Cognee settings, deployment requirement and limits in the reference, deployment guide, environment template and changelog | SRC-REF-ENV; SRC-REF-REQ; SRC-REF-LIMITATIONS; SRC-DEPLOY-BACKEND; SRC-GOAL-PROOF | Code and config changes, provisioning Cognee, unrelated backend or keys documentation |

### Example Walkthrough

An operator planning a Cognee deployment would:

1. Open `docs/deployment.md`, find `cognee` in the backend table, and see that memcp needs an existing Cognee service with authentication enabled plus its base URL and API key.
2. Follow the Cognee setup instructions to set `MEMCP_BACKEND=cognee`, `COGNEE_API_BASE` and `COGNEE_API_KEY` in `.env`, using placeholder values only.
3. Check `docs/reference.md` for all environment variables and read the Cognee known limitations: memcp does not provision Cognee, retrieval is semantic, adds store content verbatim without fact extraction, and optional tools follow the adapter's declarations reported by `memory_status`.
4. Copy `.env.example` as a template and see the same Cognee variable names with non-secret placeholders.
5. Read `CHANGELOG.md` under Unreleased and see the Cognee backend announced with those settings and limitations.

### Interpretation Decisions

| Source signal | Story interpretation | Confidence | Verify? |
|---------------|---------------------|------------|---------|
| "document the same environment variables and the deployment choice and known limitations" | All three operator files name `MEMCP_BACKEND`, `COGNEE_API_BASE` and `COGNEE_API_KEY` with matching required semantics, and limitations describe operator-visible behavior rather than internal adapter wiring. | HIGH | Yes |
| Cognee's optional capabilities are decided by CAP-002 | Known limitations describe current adapter behavior and direct operators to `memory_status` for the deployed optional capability set, rather than promising optional tools. | MEDIUM | Yes |
| "No credential value is written to a tracked file" | `.env.example` and docs use placeholders only; a real key stays in the operator's `.env`. | HIGH | Yes |

### Review Questions

- [ ] Should the deployment guide include a "Use cognee" setup section, rather than only a backend-table row and environment settings?
- [ ] Should the known limitations list the external-service requirement first, followed by retrieval, fact-extraction and optional-tool behavior?
- [ ] Is pointing operators to `memory_status` for optional tools the right way to keep limitations accurate as capabilities change?
- [ ] Should the changelog entry summarize the limitations, or only announce the backend and its settings?

---

## Part 2 — Coder Contract

*For the Coder. Implementation-ready acceptance criteria and context.*

## Source References

Source revision: "14fd96ba6fe915062bb34e7b181179c65b52e102"

### Direct References

- "SRC-GOAL-USERS": "specs/runs/noe-412-20261220-1.md#Target Users"
- "SRC-GOAL-SOLUTION": "specs/runs/noe-412-20261220-1.md#Solution Overview"
- "SRC-GOAL-SUCCESS": "specs/runs/noe-412-20261220-1.md#Success Criteria"
- "SRC-GOAL-PROOF": "specs/runs/noe-412-20261220-1.md#Proof Environment"
- "SRC-REF-ENV": "docs/reference.md#Environment variables"
- "SRC-REF-REQ": "docs/reference.md#Requirements"
- "SRC-REF-LIMITATIONS": "docs/reference.md#Known limitations"
- "SRC-DEPLOY-BACKEND": "docs/deployment.md#Choose a backend"

### Obligation Coverage

- "OBL-002" -> "SRC-GOAL-USERS", "SRC-GOAL-SOLUTION"
- "OBL-003" -> "SRC-GOAL-PROOF"
- "OBL-010" -> "SRC-REF-ENV", "SRC-REF-REQ", "SRC-REF-LIMITATIONS", "SRC-DEPLOY-BACKEND"

## Goal

Operators can read consistent Cognee settings, deployment requirements and known limitations in `docs/reference.md`, `docs/deployment.md`, `.env.example` and `CHANGELOG.md`, with no credential value in any tracked file and `make check` green.

## Parent Epic

`specs/epics/noe-412-20261220-1/20261223-184928-ep-1.md` — Capability CAP-003.

## Context

This document follows the configuration and startup stories in `cognee-configuration-startup.md`: its settings and limitations document the behavior those stories own and the adapter declarations from CAP-001 and CAP-002. It changes only `docs/reference.md`, `docs/deployment.md`, `.env.example` and `CHANGELOG.md`; no code or configuration changes belong here.

## Personas

- **Cognee-backend client or operator** -> SRC-GOAL-USERS: reads the reference, deployment guide and `.env.example` while planning and running a Cognee-backed deployment.
- **memcp maintainer** -> SRC-GOAL-USERS: keeps operator docs and the changelog accurate as the Cognee adapter changes.

## General Information

Applies to: the entire scope (all stories).

### Non-Functional Requirements

- NFR-000-1 -> SRC-GOAL-PROOF: no Cognee credential value appears in any tracked file; docs and `.env.example` use placeholders only.
- NFR-000-2 -> SRC-GOAL-SUCCESS: documentation changes keep `make check` passing.

### Related External Components

- C-001 Cognee REST service -> SRC-GOAL-PROOF: the operator-supplied service the docs describe; documentation does not provision or configure a Cognee container.

### Out of Scope

- Code, configuration and test changes.
- Provisioning Cognee, adding a Cognee Compose service, or one-command startup.
- Documenting unrelated backends, policy, keys or grant behavior beyond the Cognee environment variable rows.
- Embedding any real API key, token or credential value.

### Assumptions

- **ASM-007-1**: Environment variable names and required semantics mirror ST-005 and ST-006; the docs introduce no new Cognee settings. — *Why*: the configuration story owns the settings and this story documents them. — Confidence: HIGH
- **ASM-007-2**: Cognee's known limitations state observable behavior and point to `memory_status` for the deployed optional capability set, so optional-capability declarations from CAP-002 stay authoritative. — *Why*: capability declarations are owned by CAP-002. — Confidence: HIGH

### Open Questions

- None.

---

## Story ST-007 - Document Cognee settings, deployment and limitations

### Inherited Obligations

- OBL-010 -> SRC-REF-ENV, SRC-REF-REQ, SRC-REF-LIMITATIONS, SRC-DEPLOY-BACKEND
- OBL-002 -> SRC-GOAL-USERS, SRC-GOAL-SOLUTION
- OBL-003 -> SRC-GOAL-PROOF

### User Story

**As a** Cognee-backend operator planning a deployment, **I want** `docs/reference.md`, `docs/deployment.md`, `.env.example` and `CHANGELOG.md` to describe Cognee's settings, deployment requirement and known limitations consistently without a credential value, **so that** I can configure memcp correctly from the docs without reading source code.

### Acceptance Criteria

- AC-007-1: Given `docs/reference.md`, when the Requirements section is read, then it names a running Cognee service as a requirement for `MEMCP_BACKEND=cognee`; the Environment variables table lists `cognee` among the `MEMCP_BACKEND` values and lists `COGNEE_API_BASE` and `COGNEE_API_KEY` as required for `cognee`.
- AC-007-2: Given `docs/reference.md` Known limitations, when the Cognee section is read, then it states that the operator supplies a running Cognee service with authentication and memcp does not provision it, describes semantic retrieval with adds stored verbatim (`infer` does nothing and `extracts_facts` is false), and states that optional tools are those the adapter declares and `memory_status` reports.
- AC-007-3: Given `docs/deployment.md` Choose a backend, when read, then it has a `cognee` row stating that it needs a running Cognee server with authentication enabled, a base URL and an API key; the deployment guide has a Cognee setup section showing `MEMCP_BACKEND=cognee`, `COGNEE_API_BASE` and `COGNEE_API_KEY` in `.env`, says memcp does not provision Cognee, and points to the reference's known limitations.
- AC-007-4: Given `.env.example`, when read, then the `MEMCP_BACKEND` comment includes `cognee`, and `COGNEE_API_BASE` and `COGNEE_API_KEY` appear with placeholder values that are not real credentials.
- AC-007-5: Given `CHANGELOG.md` under `## [Unreleased]`, when read, then an entry announces the Cognee backend as selectable with `MEMCP_BACKEND=cognee`, `COGNEE_API_BASE` and `COGNEE_API_KEY`, and summarizes its deployment requirement and main limitations.
- AC-007-6: Given all four files, when the Cognee settings are compared, then they use the same variable names and the same required-only-for-`cognee` semantics, and none contains a real Cognee credential value.

### Depends on

Implementation ordering:

- Story ST-005 - Select Cognee and validate its settings
- Story ST-006 - Start with Cognee, report its health and close cleanly
- Capability CAP-002 - adapter capability declarations are the authority for optional-tool limitations

### Out of Scope

- Code, config, adapter and test changes.
- Provisioning Cognee, Docker Compose Cognee service, or one-command startup.
- Documenting unrelated backends or changing existing policy, keys and grants documentation.

### Assumptions

- **ASM-007-1**: Cognee settings and behavior documented here match ST-005 and ST-006 and the adapter's current declarations. — Confidence: HIGH

### Open Questions

- None.
