# User Stories: Near-variant isolation, bulk-delete refusals, error mapping, health and close

Status: review

---

## Part 1 — Story Review

*For the intent owner. Verify the user-visible behavior before coding starts.*

### Promise

**Before these stories:** the Cognee adapter's partition boundaries, bulk-delete safety, failure reporting and lifecycle behavior are unproven against the backend contract.

**After these stories:** near-variant partitions cannot leak into each other, unsafe bulk deletes are refused before reaching Cognee, store failures reach clients as fixed errors without the store's response, health reports Cognee's status and shutdown releases its HTTP client.

### Behavior Map

| Story | User-visible change | Source intent captured | Main exclusion |
|-------|---------------------|-----------------------|----------------|
| ST-003 — Near-variant isolation and bulk-delete refusals | Memories in partitions that look alike stay apart, and unsafe scope deletes are refused | SRC-ARCH-CONTRACT; SRC-ARCH-SPACES; SRC-GOAL-SPEC | Partition edits and storing partitions byte-for-byte (ST-001) |
| ST-004 — Error mapping, health and close | Clients receive fixed errors, operators can observe health, and shutdown closes the adapter | SRC-ARCH-CONTRACT; SRC-ARCH-RULES; SRC-GOAL-SPEC | Operator configuration and startup wiring |

### Example Walkthrough

A Cognee-backend operator would:

1. Add a memory under a space and probe a near-variant space name; the memory is not visible, found or deleted from the variant.
2. Call bulk delete with an empty or wildcard scope and receive a 400 refusal without any store deletion.
3. Observe a store failure returned as a fixed memory API error that does not quote Cognee's response.
4. Ask `/health` for backend status and shut the server down, releasing the adapter's HTTP client.

### Interpretation Decisions

| Source signal | Story interpretation | Confidence | Verify? |
|---------------|---------------------|------------|---------|
| The backend may refuse partitions it cannot match exactly | A partition hash isolates every accepted partition; near variants that are accepted are isolated and any refused partition is rejected by every data method with 400 | HIGH | Yes |
| Store responses stay out of client-facing messages | `MemoryAPIError` keeps the status in `str()` and `client_message`; the store response remains only in its log body | HIGH | Yes |

### Review Questions

- [ ] Is accepting all partitions through exact hash isolation preferable to refusing near variants?
- [ ] Should a malformed 2xx response from Cognee be reported as status 502 like a non-JSON response?
- [ ] Is a fixed `unhealthy` health result for any reachability or auth failure the expected behavior?

---

## Part 2 — Coder Contract

*For the Coder. Implementation-ready acceptance criteria and context.*

## Source References

Source revision: "14fd96ba6fe915062bb34e7b181179c65b52e102"

### Direct References

- "SRC-GOAL-SPEC": "specs/runs/noe-412-20261220-1.md#General Specification"
- "SRC-GOAL-SOLUTION": "specs/runs/noe-412-20261220-1.md#Solution Overview"
- "SRC-GOAL-USERS": "specs/runs/noe-412-20261220-1.md#Target Users"
- "SRC-ARCH-CONTRACT": "docs/architecture.md#What a backend guarantees"
- "SRC-ARCH-RULES": "docs/architecture.md#Rules for changes"
- "SRC-ARCH-POLICY": "docs/architecture.md#Policy beyond spaces"
- "SRC-ARCH-SPACES": "docs/architecture.md#Spaces"

### Obligation Coverage

- "OBL-001" -> "SRC-GOAL-SPEC"
- "OBL-002" -> "SRC-GOAL-SOLUTION", "SRC-GOAL-USERS"
- "OBL-007" -> "SRC-ARCH-CONTRACT", "SRC-ARCH-RULES", "SRC-ARCH-POLICY"
- "OBL-011" -> "SRC-ARCH-SPACES"

## Goal

The Cognee adapter keeps near-variant partitions isolated, refuses unsafe bulk deletes, maps store failures to fixed `MemoryAPIError` values, reports health and closes cleanly, verified by unit tests extending `tests/backends/test_cognee_core.py`.

## Parent Epic

`specs/epics/noe-412-20261220-1/20261223-184928-ep-1.md` — Capability CAP-001.

## Context

This document extends the core storage and read model with boundary isolation, bulk-delete safety, error mapping and lifecycle behavior. Optional capabilities, configuration and live proof remain outside it.

## Personas

- **Cognee-backend client or operator** -> SRC-GOAL-USERS: relies on isolation boundaries and fixed client-facing errors.
- **memcp maintainer** -> SRC-GOAL-USERS: relies on adapter tests and a clean lifecycle.

## General Information

Applies to: the entire scope (all stories).

### Non-Functional Requirements

- NFR-000-4 -> SRC-ARCH-CONTRACT, SRC-ARCH-POLICY: store errors reach clients only as fixed `MemoryAPIError` codes and messages without the store's response text.

### Related External Components

- C-001 Cognee REST service -> SRC-GOAL-SPEC: the adapter maps its failures and exposes its health; unit tests mock it.

### Out of Scope

- Optional operations, configuration wiring, operator documentation, conformance fixtures and live proof.
- Policy, tools, keys and grants changes.

### Assumptions

- **ASM-001-1**: Cognee 1.6.6's storage can enforce exact partition equality for accepted partitions; refused partitions are rejected by `validate_partition`. — *Why*: the contract requires exact equality and permits refusal. — Confidence: HIGH
- **ASM-001-3**: Cognee search returns similarity or distance convertible to a 0..1 higher-is-better score. — *Why*: the contract requires sorted in-range scores. — Confidence: HIGH

### Open Questions

- None.

---

## Story ST-003 - Near-variant isolation and bulk-delete refusals

### Inherited Obligations

- OBL-007 -> SRC-ARCH-CONTRACT, SRC-ARCH-RULES, SRC-ARCH-POLICY
- OBL-011 -> SRC-ARCH-SPACES
- OBL-001 -> SRC-GOAL-SPEC

### User Story

**As a** Cognee-backend client or operator, **I want to** have near-variant partitions remain isolated and unsafe bulk deletes refused, **so that** one space's memories can never be read or removed through another space's name.

### Acceptance Criteria

- AC-003-1: Given two partitions where one is the other's near variant (leading or trailing whitespace, upper case, one more or one fewer character, wildcard or empty, or Unicode normalization), when the adapter accepts both, then memories written under one are not returned, found or deleted from the other.
- AC-003-1b: Given any data method (`add`, `search`, `get`, `delete`, `delete_all`), when called for a partition `validate_partition` refuses, then it raises `MemoryAPIError` 400 before reaching the store.
- AC-003-2: Given `delete_all` with an empty scope, an unknown scope key, a nested filter, or a scope value that is empty, null or `*`, when called, then it raises `MemoryAPIError` 400 without any store request.
- AC-003-3: Given `delete_all` with a concrete scope, when called, then it deletes only memories in the requested partition whose stored scope contains the requested values and returns the deleted count or `None`.
- AC-003-4: Given a memory in one partition, when `delete_all` is called for a near-variant partition, then the memory survives.

### Depends on

Implementation ordering:

- Story ST-001 - Core memory lifecycle on Cognee

### Out of Scope

- Partition validation policy outside the adapter, batch operations and optional capabilities.

### Assumptions

- **ASM-001-1**: Accepted partitions are isolated byte-for-byte; refused ones are rejected before the store. — Confidence: HIGH

### Open Questions

- None.

---

## Story ST-004 - Store error mapping, health and close

### Inherited Obligations

- OBL-007 -> SRC-ARCH-CONTRACT, SRC-ARCH-RULES, SRC-ARCH-POLICY
- OBL-001 -> SRC-GOAL-SPEC

### User Story

**As a** Cognee-backend client or operator, **I want to** receive fixed backend errors, observe Cognee health and have shutdown release the adapter's resources, **so that** store failures never leak store responses and deployment lifecycle behaves predictably.

### Acceptance Criteria

- AC-004-1: Given Cognee answers a non-2xx status, when any adapter call fails, then `MemoryAPIError` carries the store status, its string and `client_message` are fixed and the store response is absent from the message.
- AC-004-1b: Given a timeout, network failure or non-JSON 2xx response, then the adapter raises `MemoryAPIError` with status 408, 503 or 502 respectively and a fixed message.
- AC-004-2: Given Cognee is reachable and authenticated, when `health()` runs, then it reports `healthy` with backend name `cognee` and a latency; when the check fails, it reports `unhealthy` with that backend name.
- AC-004-3: Given an open adapter, when `close()` runs, then its HTTP client is closed.

### Depends on

Implementation ordering:

- Story ST-001 - Core memory lifecycle on Cognee

### Out of Scope

- Startup configuration checks, operator documentation and live health proof.

### Assumptions

- None.

### Open Questions

- None.
