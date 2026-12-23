# User Stories: Configure and start memcp with the Cognee backend

Status: review

---

## Part 1 — Story Review

*For the intent owner. Verify the user-visible behavior before coding starts.*

### Promise

**Before these stories:** an operator who runs a Cognee service cannot select it as memcp's backend, and has no startup validation for its endpoint or credential.

**After these stories:** an operator sets `MEMCP_BACKEND=cognee` with `COGNEE_API_BASE` and `COGNEE_API_KEY`; memcp either starts against Cognee, validates every granted space with the adapter's partition rules, reports Cognee's status at `/health` and releases the adapter at shutdown, or refuses startup with an error naming the missing setting without exposing the credential.

### Behavior Map

| Story | User-visible change | Source intent captured | Main exclusion |
|-------|---------------------|-----------------------|----------------|
| ST-005 — Select Cognee and validate its settings | Setting `MEMCP_BACKEND=cognee` with its endpoint and credential is accepted; a missing setting stops startup and names the variable without leaking the key | SRC-GOAL-USERS; SRC-GOAL-SOLUTION; SRC-REF-ENV | Building the app, granted-space checks, health and shutdown |
| ST-006 — Start with Cognee, report health and close | A configured server runs on the Cognee adapter, refuses granted spaces the adapter rejects, reports Cognee at `/health` and closes the adapter on shutdown | SRC-ARCH-RULES; SRC-GOAL-PROOF; SRC-GOAL-SUCCESS | Optional capabilities, provisioning Cognee, operator documentation |

### Example Walkthrough

An operator deploying memcp against an existing Cognee server would:

1. Set `MEMCP_BACKEND=cognee`, `COGNEE_API_BASE`, `COGNEE_API_KEY`, and a keys file granting their spaces.
2. Start memcp; it builds its Cognee adapter, checks every granted space with the adapter's partition rules, and begins serving.
3. Visit `/health` and see `status: healthy` and `backend: cognee` when Cognee answers, or `status: unhealthy` with HTTP 503 when it does not.
4. Stop memcp and see shutdown close the Cognee adapter.
5. If they forgot `COGNEE_API_BASE` or `COGNEE_API_KEY`, startup stops before serving and names the missing variable without printing the key.

### Interpretation Decisions

| Source signal | Story interpretation | Confidence | Verify? |
|---------------|---------------------|------------|---------|
| `COGNEE_API_BASE` and `COGNEE_API_KEY` are required when `MEMCP_BACKEND=cognee` | Only the Cognee backend requires them; `mem0`, `sqlite` and `in_memory` start without them, and Cognee settings are unused for those backends. | HIGH | Yes |
| "startup refuses missing required Cognee settings" | An empty value for either variable counts as missing, matching how `MEM0_API_BASE` and `MEM0_API_KEY` are handled. | HIGH | Yes |
| "validates granted spaces with the adapter's partition rules" | Startup validates granted spaces through the adapter's `validate_partition`; startup itself does not open a network connection to Cognee, so an unreachable or unauthorized Cognee surfaces through `/health`. | HIGH | Yes |
| "shutdown closes the adapter" | The existing app lifespan shutdown closes whichever backend the app constructed; no new shutdown path is introduced. | HIGH | Yes |

### Review Questions

- [ ] Should an unreachable Cognee server still let memcp start and report `unhealthy` at `/health`, or should startup also require Cognee reachability?
- [ ] Should an empty `COGNEE_API_BASE` or `COGNEE_API_KEY` be refused as missing, matching the mem0 settings?
- [ ] Is naming the missing variable in the startup error, while never quoting `COGNEE_API_KEY`, the expected behavior?
- [ ] Are `mem0`, `sqlite` and `in_memory` expected to keep working with no Cognee environment variable set?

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
- "SRC-ARCH-RULES": "docs/architecture.md#Rules for changes"
- "SRC-REF-ENV": "docs/reference.md#Environment variables"
- "SRC-DEPLOY-BACKEND": "docs/deployment.md#Choose a backend"

### Obligation Coverage

- "OBL-002" -> "SRC-GOAL-USERS", "SRC-GOAL-SOLUTION"
- "OBL-003" -> "SRC-GOAL-PROOF"
- "OBL-007" -> "SRC-ARCH-RULES"
- "OBL-010" -> "SRC-REF-ENV", "SRC-DEPLOY-BACKEND"

## Goal

An operator can select `MEMCP_BACKEND=cognee` with `COGNEE_API_BASE` and `COGNEE_API_KEY`; memcp refuses incomplete settings, builds the Cognee backend in `create_app`, validates granted spaces with its partition rules, reports its health at `/health` and closes it on shutdown, verified by config and app tests while `make check` stays green without a live Cognee service.

## Parent Epic

`specs/epics/noe-412-20261220-1/20261223-184928-ep-1.md` — Capability CAP-003.

## Context

This document owns the Cognee backend setting, startup construction and lifecycle. It relies on the `CogneeBackend` adapter from CAP-001; optional capability declarations belong to CAP-002 and operator documentation to `cognee-operator-documentation.md`. Under `docs/architecture.md#Rules for changes`, adding a backend changes only the backend setting in `memcp/config.py` and its construction in `memcp/http/app.py` outside `memcp/backends/`.

## Personas

- **Cognee-backend client or operator** -> SRC-GOAL-USERS: here the operator who supplies Cognee settings, starts or stops memcp, and reads `/health`.
- **memcp maintainer** -> SRC-GOAL-USERS: verifies startup behavior through tests and `make check` without a live Cognee service.

## General Information

Applies to: the entire scope (all stories).

### Non-Functional Requirements

- NFR-000-1 -> SRC-GOAL-PROOF: no Cognee credential value appears in a tracked file, and configuration errors never echo `COGNEE_API_KEY`.
- NFR-000-2 -> SRC-GOAL-SUCCESS, SRC-GOAL-PROOF: `make check` passes without a live Cognee service; tests use configured values or mocks and need no network access.

### Related External Components

- C-001 Cognee REST service -> SRC-GOAL-PROOF: the service behind the configured adapter. Startup construction and `/health` tests do not need the live service; only a real deployment does.

### Out of Scope

- Creating or changing the `CogneeBackend` adapter, its HTTP API mapping or its optional capability declarations (CAP-001, CAP-002).
- Policy, tools, keys-file semantics, grants or other backends' behavior.
- Provisioning Cognee, adding a Cognee Compose service, or one-command startup.
- Operator documentation and changelog updates (`cognee-operator-documentation.md`).
- Conformance fixtures and the live proof run (CAP-004).

### Assumptions

- **ASM-005-1**: `COGNEE_API_BASE` and `COGNEE_API_KEY` are the environment variable names, and they are required only when `MEMCP_BACKEND=cognee`. — *Why*: the epic names these settings and marks them required for Cognee. — Confidence: HIGH
- **ASM-005-2**: Startup does not require Cognee to be reachable; construction and granted-space validation are local, and `/health` reports an unreachable or unauthorized Cognee as `unhealthy`. — *Why*: the existing backend construction and health endpoint separate startup from reachability checks. — Confidence: HIGH

### Open Questions

- None.

---

## Story ST-005 - Select Cognee and validate its settings

### Inherited Obligations

- OBL-002 -> SRC-GOAL-USERS, SRC-GOAL-SOLUTION
- OBL-003 -> SRC-GOAL-PROOF
- OBL-007 -> SRC-ARCH-RULES
- OBL-010 -> SRC-REF-ENV

### User Story

**As a** Cognee-backend operator configuring a deployment, **I want to** select `cognee` with `COGNEE_API_BASE` and `COGNEE_API_KEY` and get a clear refusal when either is missing, **so that** I can configure memcp for my Cognee service without guessing variable names or leaking the key in an error.

### Acceptance Criteria

- AC-005-1: Given `MEMCP_BACKEND=cognee` with non-empty `COGNEE_API_BASE` and `COGNEE_API_KEY`, when configuration is loaded, then it succeeds with backend `cognee`.
- AC-005-1b: Given `MEMCP_BACKEND` is `mem0`, `sqlite` or `in_memory` and neither Cognee variable is set, when configuration is loaded, then it succeeds as before and requires no Cognee settings.
- AC-005-2: Given `MEMCP_BACKEND=cognee` and `COGNEE_API_BASE` missing, when configuration is loaded, then startup is refused with an error naming `COGNEE_API_BASE`.
- AC-005-2b: Given `MEMCP_BACKEND=cognee`, `COGNEE_API_BASE` set and `COGNEE_API_KEY` missing, when configuration is loaded, then startup is refused with an error naming `COGNEE_API_KEY`.
- AC-005-2c: Given `MEMCP_BACKEND=cognee` and either `COGNEE_API_BASE` or `COGNEE_API_KEY` set to an empty value, when configuration is loaded, then startup is refused as if that variable were missing.
- AC-005-2d: Given `COGNEE_API_KEY` is set and any configuration error is reported, when the error message is read, then the `COGNEE_API_KEY` value does not appear in it.

### Depends on

None.

### Out of Scope

- Building the app, validating granted spaces, reporting health and closing the adapter (ST-006).
- Creating the Cognee adapter (CAP-001) or documenting the variables (ST-007).

### Assumptions

- **ASM-005-1**: `COGNEE_API_BASE` and `COGNEE_API_KEY` are the required setting names for `MEMCP_BACKEND=cognee`. — Confidence: HIGH

### Open Questions

- None.

---

## Story ST-006 - Start with Cognee, report its health and close cleanly

### Inherited Obligations

- OBL-002 -> SRC-GOAL-USERS, SRC-GOAL-SOLUTION
- OBL-003 -> SRC-GOAL-PROOF
- OBL-007 -> SRC-ARCH-RULES
- OBL-010 -> SRC-DEPLOY-BACKEND

### User Story

**As a** Cognee-backend operator running memcp with a keys file, **I want** the server to start with the configured Cognee adapter, validate granted spaces against Cognee's partition rules, report Cognee's status at `/health`, and close the adapter on shutdown, **so that** misconfigured spaces fail fast and I can monitor and stop the server predictably.

### Acceptance Criteria

- AC-006-1: Given `MEMCP_BACKEND=cognee` with `COGNEE_API_BASE` and `COGNEE_API_KEY` set, when `create_app` builds the app, then the active backend is a `CogneeBackend` constructed with the configured endpoint and credential, without contacting Cognee.
- AC-006-2: Given a keys file whose granted spaces are accepted by the Cognee adapter's `validate_partition`, when `create_app` builds the app, then each granted space is passed to `CogneeBackend.validate_partition` and startup succeeds.
- AC-006-2b: Given a keys file granting a space the Cognee adapter's `validate_partition` refuses, when `create_app` builds the app, then startup is refused with a `ValueError` naming the refused space and no app is returned.
- AC-006-3: Given a Cognee-backed app, when `GET /health` runs while Cognee is reachable and authenticated, then it returns HTTP 200 with `status: healthy`, `backend: cognee` and a numeric `latency_ms`.
- AC-006-3b: Given a Cognee-backed app, when `GET /health` runs while Cognee is unreachable, unauthorized or returns an error, then it returns HTTP 503 with `status: unhealthy`, `backend: cognee` and a numeric `latency_ms`.
- AC-006-4: Given a Cognee-backed app whose lifespan ran, when the lifespan exits, then the Cognee adapter's `close()` runs and its HTTP client is closed.
- AC-006-4b: Given a Cognee-backed app built successfully, when the backend is closed directly, then its HTTP client is closed without error.

### Depends on

Implementation ordering:

- Story ST-005 - Select Cognee and validate its settings
- Capability CAP-001 - `CogneeBackend` provides `validate_partition`, `health` and `close`

### Out of Scope

- Changing `/health` payload fields or status-code rules for any backend.
- Policy, tool registration, keys or grant semantics.
- Startup network probing beyond adapter construction and local partition validation.
- Provisioning Cognee or live proof (CAP-004).

### Assumptions

- **ASM-006-1**: Startup validation uses the existing granted-space check path with the constructed backend's `validate_partition`; `/health` and shutdown use the existing policy delegation. — *Why*: the architecture rules centralize backend calls in policy and construction in `http/app.py`. — Confidence: HIGH

### Open Questions

- None.
