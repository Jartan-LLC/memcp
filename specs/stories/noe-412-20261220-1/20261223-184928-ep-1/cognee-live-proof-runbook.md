# User Stories: Live Cognee 1.6.6 proof runbook, cleanup and protocol-friction record

Status: review

---

## Part 1 — Story Review

*For the intent owner. Verify the user-visible behavior before coding starts.*

### Promise

**Before these stories:** the fixtures can reach Cognee, but a maintainer has no documented way to prove the adapter against a live Cognee 1.6.6 instance, no agreed cleanup and before/after check for throwaway data, and no record of protocol friction or the one allowed breaking revision.

**After these stories:** a maintainer can follow one runbook to prove the configured Cognee backend and run the shared conformance suite against live Cognee 1.6.6 with zero failures and no environment skips, clean up every throwaway dataset and data item it created, verify with aggregate counts that pre-existing data stayed untouched, and read a friction record stating whether any breaking protocol revision was needed.

### Behavior Map

| Story | User-visible change | Source intent captured | Main exclusion |
|-------|---------------------|-----------------------|----------------|
| ST-011 — Live Cognee 1.6.6 proof runbook and throwaway cleanup | A maintainer proves the configured Cognee backend and conformance suite against live Cognee 1.6.6, then removes all throwaway datasets and data and confirms pre-existing data is untouched | SRC-GOAL-PROOF; SRC-GOAL-SUCCESS; SRC-GOAL-RISKS; SRC-GOAL-SPEC | Provisioning Cognee or CI services, changing conformance assertions, non-Cognee backend changes |
| ST-012 — Protocol-friction record and assertion integrity | A maintainer reads one record of protocol friction and, if needed, the single documented breaking revision, with conformance assertions and the MCP surface untouched | SRC-GOAL-SPEC; SRC-GOAL-SCOPE; SRC-ROADMAP-V03; SRC-GOAL-SUCCESS | Weakening assertions, changing the 12-tool surface, keys, grants or policy semantics |

### Example Walkthrough

A memcp maintainer proving the adapter against live Cognee 1.6.6 would:

1. Read `tests/cognee/README.md`, set `COGNEE_API_BASE` and a run-scoped `COGNEE_API_KEY` from the environment, and confirm the live Cognee service is healthy and Cognee 1.6.6 without starting any container.
2. Record the aggregate dataset and data counts scoped to the proof's unique run identifier, then run the shared conformance suite against Cognee from the documented command.
3. See the Cognee cases pass with zero failures and zero environment skips; only capability-gated skips for optional capabilities the adapter does not declare appear.
4. Confirm the configured `MEMCP_BACKEND=cognee` server starts and reports healthy at `/health`, then follow the cleanup steps to delete every dataset and memory created by the run.
5. Read the recorded proof outcome and the friction record in `docs/cognee-proof.md`: pre-existing counts are unchanged, no throwaway datasets remain, and the record states that either no breaking revision was needed or names the one allowed revision without weakening any conformance assertion.

### Interpretation Decisions

| Source signal | Story interpretation | Confidence | Verify? |
|---------------|---------------------|------------|---------|
| "Proof Environment" names `http://127.0.0.1:8011/health`; the operator note for this run says the instance is reachable only through `COGNEE_API_BASE` | The runbook addresses live Cognee only through `COGNEE_API_BASE` and `COGNEE_API_KEY` from the environment, with no hardcoded loopback URL as a prerequisite | HIGH | No |
| "live proof runbook under `tests/`" and the existing `tests/mem0/README.md` convention | The runbook lives at `tests/cognee/README.md` with prerequisites, commands, expected results, cleanup and verification sections | HIGH | Yes |
| "`docs/` friction record" | A new maintainer-facing record at `docs/cognee-proof.md` records the proof outcome, protocol friction and any one breaking revision, without leaking credentials | MEDIUM | Yes |
| "use throwaway Cognee datasets and delete them after proof" and "verifies pre-existing data is untouched" | Throwaway resources carry unique identifiers (fixture tenant ids plus proof start); pre-existing dataset count is derived as total dataset count before/after minus the proof-created count (datasets created at or after proof start), never listing or reading pre-existing memory data | MEDIUM | Yes |
| "no failures or environment skips (capability-gated skips allowed)" | With both variables set and a reachable authenticated instance, failures are real failures; skips appear only for optional capabilities the adapter does not declare | HIGH | Yes |

### Review Questions

- [ ] Is `tests/cognee/README.md` the right home for the live proof runbook, matching `tests/mem0/README.md`?
- [ ] Should the protocol-friction record and proof outcome live in a new `docs/cognee-proof.md`, or in an existing doc such as `docs/reference.md` or `docs/architecture.md`?
- [ ] Should the runbook verify the configured `MEMCP_BACKEND=cognee` server's `/health` in addition to the conformance suite, as the capability dependency on CAP-003 states?
- [ ] Is recording the proof date, Cognee version, conformance counts and skipped capabilities in the tracked record acceptable, with only credential values kept out?
- [ ] Is deriving the pre-existing dataset count as total dataset count before/after minus proof-created datasets (created at or after proof start) an acceptable non-data-touching aggregate check?

---

## Part 2 — Coder Contract

*For the Coder. Implementation-ready acceptance criteria and context.*

## Source References

Source revision: "14fd96ba6fe915062bb34e7b181179c65b52e102"

### Direct References

- "SRC-GOAL-SPEC": "specs/runs/noe-412-20261220-1.md#General Specification"
- "SRC-GOAL-USERS": "specs/runs/noe-412-20261220-1.md#Target Users"
- "SRC-GOAL-SUCCESS": "specs/runs/noe-412-20261220-1.md#Success Criteria"
- "SRC-GOAL-PROOF": "specs/runs/noe-412-20261220-1.md#Proof Environment"
- "SRC-GOAL-SCOPE": "specs/runs/noe-412-20261220-1.md#Explicit Out of Scope"
- "SRC-GOAL-RISKS": "specs/runs/noe-412-20261220-1.md#Risks and Assumptions"
- "SRC-ARCH-CONTRACT": "docs/architecture.md#What a backend guarantees"
- "SRC-REF-OPTIONAL": "docs/reference.md#Optional — registered only when the backend declares the operation behind them"
- "SRC-ROADMAP-V03": "ROADMAP.md#v0.3 — Cognee, a fourth backend"

### Obligation Coverage

- "OBL-001" -> "SRC-GOAL-SPEC"
- "OBL-003" -> "SRC-GOAL-PROOF"
- "OBL-004" -> "SRC-GOAL-SUCCESS"
- "OBL-005" -> "SRC-GOAL-SCOPE"
- "OBL-006" -> "SRC-GOAL-RISKS"
- "OBL-009" -> "SRC-ROADMAP-V03"

## Goal

A maintainer can follow `tests/cognee/README.md` to prove the Cognee adapter against live Cognee 1.6.6 with the shared conformance suite and configured backend health, clean up all throwaway data with aggregate pre-existing data untouched, and read a `docs/` friction record stating whether one breaking revision was required, all without weakening assertions or leaking credentials.

## Parent Epic

`specs/epics/noe-412-20261220-1/20261223-184928-ep-1.md` — Capability CAP-004.

## Context

This document owns the live proof runbook, cleanup verification and protocol-friction record. The env-gated conformance fixtures are in `cognee-conformance-harness.md`; the adapter, optional capabilities and operator configuration are delivered by CAP-001 through CAP-003. The proof depends on the live Cognee 1.6.6 instance supplied by the run environment and the run-scoped key supplied through `COGNEE_API_KEY`; memcp provisions neither Cognee nor any container.

## Personas

- **memcp maintainer** -> SRC-GOAL-USERS: runs the live Cognee proof, cleans up throwaway data, verifies pre-existing data is untouched and records protocol friction.
- **Cognee-backend client or operator** -> SRC-GOAL-USERS: benefits from proof against a real Cognee 1.6.6 service and from the assurance that its pre-existing data is not disturbed.

## General Information

Applies to: the entire scope (all stories).

### Non-Functional Requirements

- NFR-000-1 -> SRC-GOAL-PROOF: no `COGNEE_API_KEY` value appears in any tracked file, command output, log or recorded proof artifact.
- NFR-000-2 -> SRC-GOAL-SUCCESS, SRC-GOAL-PROOF: `make check` exits 0 with the Cognee variables unset; the live proof is a separate environment-gated run.
- NFR-000-3 -> SRC-GOAL-PROOF, SRC-GOAL-RISKS: the live proof stays within the run's proof budget and leaves no throwaway Cognee datasets or data behind.

### Related External Components

- C-001 Cognee REST service -> SRC-GOAL-PROOF, SRC-GOAL-RISKS: the live self-hosted Cognee 1.6.6 instance, reached through `COGNEE_API_BASE` and authenticated with `COGNEE_API_KEY`; proof creates and deletes only throwaway datasets and data and provisions no containers or services.

### Out of Scope

- Weakening or bypassing conformance assertions for Cognee.
- Provisioning a Cognee service stack, CI Cognee service, containers or new secrets.
- Modifying the mem0 stack or any other backend.
- Adapter unit tests under `tests/backends/` (CAP-001, CAP-002) and adapter implementation changes beyond the one documented breaking revision allowed by SRC-GOAL-SPEC.
- v0.4+ operations, CI workflow changes and credential files.

### Assumptions

- **ASM-000-1**: The proof environment exposes the Cognee base URL and run-scoped credential only through `COGNEE_API_BASE` and `COGNEE_API_KEY`; the runbook uses those variables and does not require a hardcoded instance address. — *Why*: the operator note for the live proof environment states the base URL is supplied through `COGNEE_API_BASE` and the key through `COGNEE_API_KEY`. — Confidence: HIGH
- **ASM-000-2**: The live proof can identify the datasets and data it creates by a unique run identifier and can delete those without touching other data. — *Why*: SRC-GOAL-PROOF requires throwaway Cognee datasets and data and requires existing data to stay untouched. — Confidence: MEDIUM
- **ASM-000-3**: A documented procedure in `tests/cognee/README.md` plus a friction record in `docs/cognee-proof.md` satisfies the capability's documentation ownership without new tooling or CI services. — *Why*: CAP-004 scope names a runbook under `tests/` and a `docs/` friction record. — Confidence: MEDIUM

### Open Questions

- None.

---

## Story ST-011 - Live Cognee 1.6.6 proof runbook and throwaway cleanup

Priority: P1

### Inherited Obligations

- OBL-003 -> SRC-GOAL-PROOF
- OBL-004 -> SRC-GOAL-SUCCESS
- OBL-006 -> SRC-GOAL-RISKS
- OBL-001 -> SRC-GOAL-SPEC

### User Story

**As a** memcp maintainer, **I want** a documented live proof runbook for Cognee 1.6.6 that runs the conformance suite, checks the configured backend's health, cleans up all throwaway data and verifies pre-existing data is untouched, **so that** I can prove the adapter against the real service without risking existing data or failing silently.

### Acceptance Criteria

- AC-011-1: Given the repository, when a maintainer opens `tests/cognee/README.md`, then it documents the prerequisites (a running Cognee 1.6.6 service reachable through `COGNEE_API_BASE`, authentication enabled, a run-scoped credential supplied only through `COGNEE_API_KEY`, and no containers or services provisioned by memcp), the exact commands to run the shared conformance suite against Cognee including required, optional and round-trip cases, and how to distinguish capability-gated skips from failures.
- AC-011-1b: Given a maintainer wants to confirm the configured backend itself, when they follow the runbook, then it includes starting memcp with `MEMCP_BACKEND=cognee` against the live instance, observing `GET /health` return HTTP 200 with `status: healthy` and `backend: cognee`, and stopping it cleanly.
- AC-011-2: Given a Cognee 1.6.6 instance and both environment variables set, when the maintainer follows the runbook's conformance command, then the Cognee portion has zero failures, zero environment skips, and skips only capability-gated tests for optional capabilities the adapter does not declare; round-trip pairs involving Cognee run where `list` is declared.
- AC-011-2b: Given `COGNEE_API_BASE` or `COGNEE_API_KEY` is unset, when `make check` runs, then Cognee conformance cases skip cleanly and the command exits 0, matching the harness contract.
- AC-011-2c: Given both variables are set but the instance is unreachable or rejects the credential, when the runbook's conformance command runs, then Cognee cases fail rather than skip, and the runbook states that this is a real proof failure rather than an environment skip.
- AC-011-3: Given the proof run, when throwaway data is created, then it carries unique identifiers (per-test fixture tenant ids plus the recorded proof start) that cannot collide with pre-existing data, and the runbook documents cleanup that deletes only Cognee datasets created at or after the recorded proof start and their data; after cleanup, the count of proof-created datasets is zero.
- AC-011-4: Given the live instance may hold pre-existing datasets and memories, when the proof runs and is cleaned up, then its before/after checks combine aggregate counts only — total dataset count before and after minus the count of proof-created datasets created at or after proof start — and never list, read or print pre-existing memory data, names or contents in output or artifacts; the resulting pre-existing dataset count is unchanged and no pre-existing dataset or memory is modified or deleted.
- AC-011-5: Given the runbook, commands and recorded proof artifacts, when credentials are handled, then no `COGNEE_API_KEY` value appears in any tracked file, example command, printed output, log or recorded artifact; only variable names and non-secret placeholders appear.
- AC-011-6: Given a completed live proof, when the recorded proof outcome is read, then it names the proof date in UTC, Cognee version 1.6.6, the numbers of passed, failed and skipped Cognee conformance cases, which capability-gated skips were observed, the health check outcome and confirmation that throwaway cleanup completed with pre-existing counts unchanged.

### Depends on

Implementation ordering:

- Story ST-009 - Env-gated Cognee registration and skip behavior
- Capability CAP-003 - configured Cognee backend starts and reports health

### Out of Scope

- Provisioning or starting Cognee or any container/service.
- Changing conformance assertions, test markers or capability-gating rules.
- Recording a protocol breaking revision or changing the MemoryBackend contract (ST-012).
- Adapter unit tests, operator configuration docs and unrelated backends.

### Assumptions

- **ASM-011-1**: The runbook can verify the configured server's `/health` without Docker by running memcp with the environment variables set from the same environment that runs the conformance suite. — *Why*: CAP-003 requires configured `MEMCP_BACKEND=cognee` to start and report health; the run environment supplies the endpoint and key to role agents. — Confidence: MEDIUM
- **ASM-011-2**: The proof's throwaway datasets can be identified by a unique run identifier and counted without reading pre-existing memory data. — *Why*: SRC-GOAL-PROOF forbids touching existing/production memory data and requires throwaway datasets to be deleted after proof. — Confidence: MEDIUM

### Open Questions

- None.

---

## Story ST-012 - Protocol-friction record and assertion integrity

Priority: P1

### Inherited Obligations

- OBL-001 -> SRC-GOAL-SPEC
- OBL-005 -> SRC-GOAL-SCOPE
- OBL-009 -> SRC-ROADMAP-V03
- OBL-004 -> SRC-GOAL-SUCCESS

### User Story

**As a** memcp maintainer, **I want** one docs friction record that states any protocol friction and at most one documented breaking revision without weakening conformance assertions, **so that** the real Cognee proof leaves an honest protocol record and the shared contract stays trustworthy for all backends.

### Acceptance Criteria

- AC-012-1: Given the live proof outcome, when `docs/cognee-proof.md` is read, then it describes the protocol friction observed between memcp's `MemoryBackend` contract and Cognee 1.6.6 and states explicitly whether a breaking revision was required; if none was required, it says so.
- AC-012-1b: Given protocol friction required a breaking revision, when the friction record is read, then it documents at most one breaking revision, naming what contract behavior changed, why Cognee required it, and the migration path for other adapters and tests.
- AC-012-2: Given any breaking revision is recorded, when the contract and docs are inspected, then the 12-tool MCP surface, keys, grants and policy semantics are unchanged, and existing `in_memory`, `sqlite` and `mem0` conformance behavior remains intact.
- AC-012-3: Given the completed proof and friction record, when the conformance suite is inspected, then no assertion, marker, corpus entry or capability gate was weakened, deleted, bypassed or newly skipped for Cognee; skips remain limited to capability-gated skips for optional capabilities the adapter honestly does not declare, and every guarantee in `docs/architecture.md#What a backend guarantees` is still checked for every backend.
- AC-012-4: Given the friction record and proof artifacts, when `make check` runs with the Cognee environment variables unset, then it exits 0 and no credential value appears in any tracked file.

### Depends on

Implementation ordering:

- Story ST-011 - Live Cognee 1.6.6 proof runbook and throwaway cleanup

### Out of Scope

- Making protocol changes beyond the one allowed breaking revision.
- Weakening or removing conformance assertions to make Cognee pass.
- Changing the 12-tool MCP surface, keys, grants or policy semantics.
- Provisioning CI services, modifying the mem0 stack or adding credentials to files.

### Assumptions

- **ASM-012-1**: The friction record and proof outcome belong in `docs/cognee-proof.md` as a maintainer-facing record; operator-facing limitations remain in `docs/reference.md#Known limitations`. — *Why*: CAP-004 scopes a `docs/` friction record, while CAP-003 already owns operator documentation. — Confidence: MEDIUM

### Open Questions

- None.
