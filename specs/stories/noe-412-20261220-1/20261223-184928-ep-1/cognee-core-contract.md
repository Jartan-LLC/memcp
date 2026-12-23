# User Stories: Core memory lifecycle and partition isolation on Cognee

Status: review

---

## Part 1 — Story Review

*For the intent owner. Verify the user-visible behavior before coding starts.*

### Promise

**Before these stories:** memcp has no Cognee backend, so an operator cannot store, search, fetch or delete memories in Cognee without breaking the backend contract or risking memories crossing spaces.

**After these stories:** a client using a Cognee-backed memcp server can add, search, fetch, delete and scope-bulk-delete memories without crossing spaces, with stored scope, metadata and system attribution returned as given, truthful add events, ranked scores and fixed backend error reporting.

### Behavior Map

| Story | User-visible change | Source intent captured | Main exclusion |
|-------|---------------------|-----------------------|----------------|
| ST-001 — Core memory lifecycle on Cognee | A client adds, searches, fetches and deletes memories in its space on Cognee without seeing or changing another space's memories | SRC-GOAL-SPEC; SRC-GOAL-SOLUTION; SRC-ARCH-CONTRACT; SRC-ARCH-SPACES | Optional operations, configuration and live proof |
| ST-002 — Scope, metadata, system and truthfulness | Reads return stored scope values, metadata, system and partition; adds report what happened to each memory | SRC-GOAL-SPEC; SRC-ARCH-CONTRACT; SRC-ARCH-POLICY | Optional list/update/history/entities |

### Example Walkthrough

A Cognee-backend client would:

1. Add a memory in its granted space with a scope, metadata and system attribution.
2. Search for it by meaning and receive the memory with its stored partition, scope, metadata and system.
3. Fetch it by id and see the same stored fields, and get a not-found answer from another space's id lookup.
4. Delete it by id and confirm it no longer appears in search.

### Interpretation Decisions

| Source signal | Story interpretation | Confidence | Verify? |
|---------------|---------------------|------------|---------|
| Cognee does not expose memcp's per-item event stream | Add reports `update` when the same content already exists in the same partition and scope; otherwise it reports `add`. An `update` item keeps the stored `created_by` and `space` and stores the requested metadata and system. | MEDIUM | Yes |
| Search scores must be 0..1, higher is better | The adapter converts Cognee's returned distance to a similarity in 0..1, deduplicates chunks per memory and returns results sorted descending | HIGH | Yes |

### Review Questions

- [ ] Is it acceptable for an add of identical content in the same partition and scope to report `update` while keeping the stored creator and space?
- [ ] Should an add that reports `update` change the memory's id when metadata or system fields change, given Cognee cannot update item metadata in place?
- [ ] Is refusing an unsupported scope key or nested filter at the adapter boundary acceptable in addition to policy validation?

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

A `CogneeBackend` implements the required `MemoryBackend` operations and exact partition and scope isolation on Cognee, verified by adapter unit tests under `tests/backends/test_cognee_core.py` without a live Cognee service.

## Parent Epic

`specs/epics/noe-412-20261220-1/20261223-184928-ep-1.md` — Capability CAP-001.

## Context

This story owns the adapter's required storage and read model and its core contract behavior. Optional capabilities, configuration, conformance fixtures and live proof are separate capabilities.

## Personas

- **Cognee-backend client or operator** -> SRC-GOAL-USERS: uses the standard MCP tools against a Cognee-backed server and relies on space isolation and truthful memory results.
- **memcp maintainer** -> SRC-GOAL-USERS: verifies the adapter contract through deterministic unit tests without a live service.

## General Information

Applies to: the entire scope (all stories).

### Non-Functional Requirements

- NFR-000-4 -> SRC-ARCH-CONTRACT, SRC-ARCH-POLICY: store failures reach clients as fixed `MemoryAPIError` codes and messages without the store's response text.

### Related External Components

- C-001 Cognee REST service -> SRC-GOAL-SPEC: the store behind the adapter; unit tests mock it and never require a live service.

### Out of Scope

- Optional operations `list`, `update`, `history` and `entities`.
- Configuration, startup wiring, operator documentation, conformance fixture registration and live proof.
- Policy, tool, keys and grants changes.

### Assumptions

- **ASM-001-1**: Cognee's storage can enforce exact partition equality for accepted partitions; the adapter refuses any it cannot match. — *Why*: the contract requires exact partition equality and permits refusing unmatched partitions. — Confidence: HIGH
- **ASM-001-2**: Add outcome events can be determined from observable store state before and after an add. — *Why*: Cognee does not expose memcp's per-item event stream. — Confidence: MEDIUM
- **ASM-001-3**: Semantic search scores can be converted to a 0..1 higher-is-better number and sorted descending by the adapter. — *Why*: Cognee is a vector service and the contract defines the score range and order. — Confidence: HIGH

### Open Questions

- None.

---

## Story ST-001 - Core memory lifecycle on Cognee

### Inherited Obligations

- OBL-001 -> SRC-GOAL-SPEC
- OBL-002 -> SRC-GOAL-SOLUTION, SRC-GOAL-USERS
- OBL-007 -> SRC-ARCH-CONTRACT, SRC-ARCH-RULES, SRC-ARCH-POLICY
- OBL-011 -> SRC-ARCH-SPACES

### User Story

**As a** Cognee-backend client or operator, **I want to** add, search, fetch, delete and scope-bulk-delete memories in my space on Cognee, **so that** my memories stay isolated and usable through the standard memcp tools.

### Acceptance Criteria

- AC-001-1: Given a Cognee-backed adapter, when a session adds a memory in one partition and searches, fetches, deletes or bulk-deletes from another partition, then no memory from the other partition is returned, removed or changed.
- AC-001-1b: Given partitions that differ by case, whitespace, Unicode normalization, length, prefix, empty or `*`, when the adapter accepts both, then each partition's memories remain isolated; a partition `validate_partition` refuses is rejected by every data method with `MemoryAPIError` 400.
- AC-001-2: Given a memory in one partition, when it is fetched or deleted from another partition or the id is missing, then `get` returns `None`, `delete` raises `MemoryAPIError` 404, and nothing is changed.
- AC-001-3: Given a scope filter, when searching or bulk-deleting, then only memories whose stored scope contains the requested scope values are returned or deleted, and an unsupported scope key or nested filter is refused rather than ignored.
- AC-001-4: Given a memory stored with scope, metadata and system fields, when it is fetched or searched, then the returned memory carries the stored partition, stored scope values as strings, stored metadata and stored system exactly.
- AC-001-5: Given a search with graded matches, when results are returned, then every result carries a numeric score in 0..1, results are sorted descending by score, and duplicates from the same memory collapse to its best score.

### Depends on

None.

### Out of Scope

- Optional operations (`list`, `update`, `history`, `entities`), configuration wiring, conformance fixtures and live proof.

### Assumptions

- **ASM-001-1**: Cognee can keep accepted partitions byte-exactly apart or `validate_partition` refuses them. — Confidence: HIGH

### Open Questions

- None.

---

## Story ST-002 - Truthful add outcomes and stored attribution

### Inherited Obligations

- OBL-001 -> SRC-GOAL-SPEC
- OBL-007 -> SRC-ARCH-CONTRACT, SRC-ARCH-POLICY
- OBL-011 -> SRC-ARCH-SPACES

### User Story

**As a** memcp maintainer, **I want to** see each add item's true event and the stored system and metadata fields round-trip, **so that** policy's space checks and clients' attribution stay truthful on Cognee.

### Acceptance Criteria

- AC-002-1: Given an add of content not stored in that partition and scope, when it succeeds, then the item reports event `add` with its stored id and timestamp, and the memory is searchable afterwards.
- AC-002-2: Given an add of identical content already stored in that partition and scope, when metadata and system match what is stored, then the item reports event `update` with the existing memory id and no duplicate memory exists.
- AC-002-2b: Given an add of identical content in that partition and scope with changed metadata or system, when it succeeds, then the item reports `update`, stores the requested metadata and system, and keeps the stored `created_by` and `space`.
- AC-002-3: Given an add with `system=None`, when the memory is read back, then its system fields are absent; given an add with system fields, they are returned as stored.
- AC-002-4: Given an add with a reserved metadata key or metadata under `_memcp_`, when called directly on the backend, then it is refused with `MemoryAPIError` 400 before any store request and nothing is stored.

### Depends on

Implementation ordering:

- Story ST-001 - Core memory lifecycle on Cognee

### Out of Scope

- Fact extraction behavior beyond truthful add events, optional operations and live conformance proof.

### Assumptions

- **ASM-001-2**: Add outcome events are derived from observable store state before and after the add. — Confidence: MEDIUM

### Open Questions

- None.
