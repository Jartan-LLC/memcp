# User Stories: Env-gated Cognee conformance fixtures and skip behavior

Status: review

---

## Part 1 — Story Review

*For the intent owner. Verify the user-visible behavior before coding starts.*

### Promise

**Before these stories:** the shared conformance suite registers only `in_memory`, `sqlite` and `mem0`, so a maintainer cannot run the contract suite or round-trip pairs against Cognee, and no fixture keeps Cognee runs apart from existing live data.

**After these stories:** Cognee is registered in the shared conformance fixtures behind `COGNEE_API_BASE` and `COGNEE_API_KEY`. With the variables unset, every Cognee case skips cleanly and `make check` exits 0; with them set, the required and declared-optional conformance tests and every round-trip pair involving Cognee run against the configured instance, and fixture teardown removes only the fixture's own throwaway tenants through the normal backend operations.

### Behavior Map

| Story | User-visible change | Source intent captured | Main exclusion |
|-------|---------------------|-----------------------|----------------|
| ST-009 — Env-gated Cognee registration and skip behavior | A maintainer runs the shared conformance suite against Cognee when its environment variables are set, and sees clean Cognee skips with `make check` green when they are unset | SRC-GOAL-SUCCESS; SRC-GOAL-SPEC; SRC-REF-OPTIONAL | Live proof runbook, cleanup proof against the real instance, assertions changes |
| ST-010 — Conformance fixture teardown stays within fixture data | A Cognee conformance run wipes only the throwaway tenants it created, without touching pre-existing live datasets or masking test failures | SRC-GOAL-PROOF; SRC-GOAL-RISKS | Deleting datasets created outside the fixture, provisioning Cognee, CI setup |

### Example Walkthrough

A memcp maintainer would:

1. Run `make check` without Cognee variables and see the suite pass while every Cognee case reports a skip naming the two required variables.
2. Set `COGNEE_API_BASE` and `COGNEE_API_KEY` for a running Cognee instance and run the shared conformance suite; the required tests and the tests for declared `list` capabilities run for Cognee, undeclared optional capabilities skip by capability gate, and round-trip pairs including Cognee run in both directions and Cognee-to-Cognee.
3. Watch each test use its own `conf_` tenant ids and, after the test, wipe only those tenants through the backend's list and delete operations, leaving unrelated datasets and memories in the instance untouched.
4. Break the configured base URL or credential and see Cognee cases fail rather than silently skip, so a misconfigured environment cannot pass as green.

### Interpretation Decisions

| Source signal | Story interpretation | Confidence | Verify? |
|---------------|---------------------|------------|---------|
| "register Cognee in the shared conformance fixtures behind `COGNEE_API_BASE` and `COGNEE_API_KEY`" | Both variables must be non-empty for Cognee cases to run; if either is unset or empty, Cognee cases skip with a message naming both variables, matching the existing mem0 gating shape | HIGH | Yes |
| "run the required and optional conformance tests and round-trip pairs against the live Cognee instance" | Cognee is added to both the backend fixture parameters and the pair matrix, yielding Cognee-to-Cognee and both cross-backend directions; the existing capability gate still skips optional tests Cognee does not declare | HIGH | Yes |
| "no environment skips" when the variables are set | A Cognee case that is configured but cannot reach or authenticate to Cognee fails; it must not turn into a skip, so environment skips only occur when the variables are unset | HIGH | Yes |
| "clean skipping when unavailable" while `make check` stays green | Fixture gating lives in `tests/conformance/conftest.py` only; conformance test bodies, markers, corpus and capability rules stay unchanged, and no new CI workflow or service provisioning is introduced | HIGH | Yes |
| Fixture cleanup on a shared Cognee instance | `_wipe` keeps using the backend's declared `list` and `delete` against only the fixture's unique tenant ids; deleting any lingering empty throwaway datasets or aggregate pre-existing counts is the live proof's job | MEDIUM | Yes |

### Review Questions

- [ ] Should Cognee skip when either `COGNEE_API_BASE` or `COGNEE_API_KEY` is unset or empty, matching the existing mem0 fixture behavior?
- [ ] Is failing (not skipping) Cognee cases when the variables are set but the instance is unreachable or unauthenticated the expected behavior?
- [ ] Should fixture teardown rely only on the adapter's list/delete path, leaving direct throwaway dataset cleanup to the live proof runbook?
- [ ] Should the pair matrix include Cognee-to-Cognee in addition to both cross-backend directions?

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
- "SRC-GOAL-RISKS": "specs/runs/noe-412-20261220-1.md#Risks and Assumptions"
- "SRC-REF-OPTIONAL": "docs/reference.md#Optional — registered only when the backend declares the operation behind them"

### Obligation Coverage

- "OBL-001" -> "SRC-GOAL-SPEC"
- "OBL-003" -> "SRC-GOAL-PROOF"
- "OBL-004" -> "SRC-GOAL-SUCCESS"
- "OBL-006" -> "SRC-GOAL-RISKS"

## Goal

The shared conformance fixtures in `tests/conformance/conftest.py` register Cognee behind `COGNEE_API_BASE` and `COGNEE_API_KEY`, skip Cognee cleanly when the variables are unset so `make check` exits 0, and run required, declared-optional and round-trip cases for Cognee when they are set without changing any assertion or other backend's behavior.

## Parent Epic

`specs/epics/noe-412-20261220-1/20261223-184928-ep-1.md` — Capability CAP-004.

## Context

This document owns the env-gated Cognee entry in the shared conformance fixtures. The live proof runbook, cleanup verification and protocol-friction record are in `cognee-live-proof-runbook.md`. Adapter unit tests under `tests/backends/` are owned by CAP-001 and CAP-002; the adapter itself and operator configuration are already delivered by CAP-001 through CAP-003.

## Personas

- **memcp maintainer** -> SRC-GOAL-USERS: runs `make check` and the shared conformance suite, and needs Cognee to participate without breaking green runs where no Cognee service exists.
- **Cognee-backend client or operator** -> SRC-GOAL-USERS: indirectly relies on the conformance suite proving contract behavior against a real Cognee instance.

## General Information

Applies to: the entire scope (all stories).

### Non-Functional Requirements

- NFR-000-2 -> SRC-GOAL-SUCCESS, SRC-GOAL-PROOF: `make check` runs without a live Cognee service and skips only Cognee conformance cases when `COGNEE_API_BASE` or `COGNEE_API_KEY` is unset.
- NFR-000-3 -> SRC-GOAL-RISKS: fixture teardown leaves no throwaway tenant memories behind and does not touch pre-existing data.

### Related External Components

- C-001 Cognee REST service -> SRC-GOAL-PROOF, SRC-GOAL-RISKS: used only when both Cognee environment variables are set; the fixtures provision no containers or services and never assume a hardcoded address.

### Out of Scope

- Changing conformance assertions, test markers, corpus data or capability-gating rules.
- Adapter unit tests under `tests/backends/` (CAP-001, CAP-002).
- The live proof runbook, throwaway dataset cleanup procedure and docs friction record (CAP-004, `cognee-live-proof-runbook.md`).
- Provisioning a Cognee CI service, new CI workflows, secrets or changes to the mem0 stack.
- Operator configuration, documentation or adapter changes (CAP-001 through CAP-003).
- v0.4+ operations and backend-specific tools.

### Assumptions

- **ASM-000-1**: Both `COGNEE_API_BASE` and `COGNEE_API_KEY` are required to run Cognee conformance cases; either unset or empty skips them. — *Why*: CAP-003 requires both settings for the Cognee backend, and the mem0 fixture already treats both variables as required. — Confidence: HIGH
- **ASM-000-2**: The existing backend and pair fixture shapes can register Cognee without new fixture types or test files. — *Why*: the capability owns `tests/conformance/conftest.py` only and the suite already drives every backend through the same `backend` and `pair` fixtures. — Confidence: HIGH
- **ASM-000-3**: The delivered Cognee adapter declares `list`, so the existing `_wipe` teardown can remove fixture tenant memories through list and delete; if a backend does not declare `list`, the existing warning-and-leave path remains. — *Why*: CAP-002 declares `list` and `_wipe` already branches on the capability. — Confidence: HIGH

### Open Questions

- None.

---

## Story ST-009 - Env-gated Cognee registration and skip behavior

Priority: P1

### Inherited Obligations

- OBL-001 -> SRC-GOAL-SPEC
- OBL-004 -> SRC-GOAL-SUCCESS
- OBL-003 -> SRC-GOAL-PROOF

### User Story

**As a** memcp maintainer, **I want** Cognee registered in the shared conformance fixtures behind `COGNEE_API_BASE` and `COGNEE_API_KEY`, with clean skips when they are unset and real runs when they are set, **so that** the same conformance suite verifies Cognee against a live instance without breaking `make check` where no Cognee service exists.

### Acceptance Criteria

- AC-009-1: Given `COGNEE_API_BASE` and `COGNEE_API_KEY` are unset, when the conformance suite runs, then every case using the Cognee backend or a round-trip pair involving Cognee is skipped with a message naming Cognee and both `COGNEE_API_BASE` and `COGNEE_API_KEY`, no Cognee HTTP request is attempted, and `make check` exits 0.
- AC-009-1b: Given only one of `COGNEE_API_BASE` or `COGNEE_API_KEY` is set, or either is set to an empty value, when the suite runs, then Cognee cases skip as if both were unset.
- AC-009-1c: Given both variables are set but Cognee is unreachable or rejects the credential, when Cognee cases run, then they fail rather than skip, so a misconfigured environment cannot pass as green.
- AC-009-2: Given both variables are set, when the backend fixture runs for Cognee, then it constructs a `CogneeBackend` with the configured base URL and API key, runs the required and declared-optional conformance tests against it without environment skips, and closes it in teardown.
- AC-009-2b: Given the adapter declares `list` and omits `update`, `history` and `entities`, when Cognee cases run, then tests marked for declared capabilities run, and only tests for undeclared optional capabilities skip through the capability gate; no Cognee case skips for environment reasons.
- AC-009-3: Given Cognee is part of the shared backend and pair parameters, when the round-trip fixture runs, then pairs include Cognee-to-Cognee and both directions between Cognee and each other backend, each pair constructs its own backend instances, and a pair skips only when the existing rule finds a side without `list`.
- AC-009-4: Given the change, when the conformance tests and fixtures are inspected, then `tests/conformance/conftest.py` is the only changed conformance file, no assertion, marker, corpus entry or capability-gating rule is weakened or bypassed, and conformance results for `in_memory`, `sqlite` and `mem0` are unchanged.

### Depends on

Implementation ordering:

- Capability CAP-001 - `CogneeBackend` implements the required contract
- Capability CAP-002 - `CogneeBackend` declares its optional capabilities
- Capability CAP-003 - `COGNEE_API_BASE` and `COGNEE_API_KEY` configure the backend

### Out of Scope

- Changing conformance assertions or capability markers, adding new conformance test files, and provisioning a Cognee CI service.
- Running or documenting the live proof, dataset cleanup and friction record (ST-010, ST-011, ST-012).
- Adapter unit tests and adapter internals.

### Assumptions

- **ASM-009-1**: The fixture can read `COGNEE_API_BASE` and `COGNEE_API_KEY` and construct `CogneeBackend(base_url, api_key)` with the same shape as the existing mem0 factory. — *Why*: CAP-001/CAP-003 define the constructor and settings. — Confidence: HIGH

### Open Questions

- None.

---

## Story ST-010 - Conformance fixture teardown stays within fixture data

Priority: P1

### Inherited Obligations

- OBL-003 -> SRC-GOAL-PROOF
- OBL-006 -> SRC-GOAL-RISKS

### User Story

**As a** memcp maintainer, **I want** Cognee fixture teardown to wipe only the unique throwaway tenants each test created and never mask a test result, **so that** conformance runs against a shared Cognee instance leave no test memories behind and cannot disturb existing or production data.

### Acceptance Criteria

- AC-010-1: Given a Cognee fixture test that added memories in its `tenant` and `other_tenant` partitions across different scopes, when the test finishes or fails, then teardown wipes exactly those partitions through the backend's declared `list` and `delete` operations and leaves no memories listed in either partition.
- AC-010-2: Given any other partition or pre-existing Cognee dataset exists on the instance, when Cognee fixture teardown runs, then it neither lists, modifies nor deletes data outside the fixture's tenant ids.
- AC-010-2b: Given a fixture tenant id is unique per test, when two consecutive Cognee tests run against the same instance, then neither sees the other's memories and teardown of the first cannot affect the second's data.
- AC-010-3: Given the backend does not declare `list`, when teardown runs, then it leaves memories in place with the existing warning rather than deleting them by another path.
- AC-010-4: Given teardown encounters an error while wiping or closing, then the error is suppressed so the reported test outcome is the test's own result, and the backend is still closed when the instance was opened.

### Depends on

Implementation ordering:

- Story ST-009 - Env-gated Cognee registration and skip behavior

### Out of Scope

- Deleting empty or orphaned throwaway Cognee datasets directly, or verifying aggregate pre-existing counts; the live proof runbook owns those steps.
- Changing tenant naming, ids or the shared `_wipe` semantics for other backends.
- Provisioning Cognee, CI services or credentials.

### Assumptions

- **ASM-010-1**: The existing `conf_` tenant naming and `_wipe` list-then-delete behavior already match Cognee's partition model, so no new teardown mechanism is needed in the fixture. — *Why*: Cognee maps each partition to its own hashed dataset prefix and the adapter's `delete` removes emptied datasets. — Confidence: HIGH

### Open Questions

- None.
