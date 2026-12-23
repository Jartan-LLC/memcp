# User Stories: List paging, incomplete ceiling, export, import and migration on Cognee

Status: review

---

## Part 1 — Story Review

*For the intent owner. Verify the user-visible behavior before coding starts.*

### Promise

**Before these stories:** a memcp server using Cognee as its backend cannot list a space's memories, mark when a store ceiling hides memories, or move memories through export, import and migration, so clients cannot browse or hand off Cognee spaces reliably.

**After these stories:** a Cognee-backed server pages through a space's memories with scope filtering and an honest incomplete mark, and export, import and migration preserve content, scope and metadata across spaces and test backends while reporting truncation and incomplete dedup instead of silently losing memories.

### Behavior Map

| Story | User-visible change | Source intent captured | Main exclusion |
|-------|---------------------|-----------------------|----------------|
| ST-005 — List pages, scope filtering and incomplete ceiling on Cognee | A client browses a space page by page, filtered by scope, and knows when Cognee's list ceiling may hide memories | SRC-GOAL-SPEC; SRC-ARCH-CONTRACT; SRC-REF-OPTIONAL | Export, import and migration; capability status reporting |
| ST-006 — Export, import and migration with Cognee | An operator backs up, restores or moves memories between Cognee and a test backend without losing content, scope or metadata, with truncation reported | SRC-GOAL-SPEC; SRC-GOAL-SOLUTION; SRC-ARCH-SPACES; SRC-REF-OPTIONAL | Live conformance proof, conformance fixtures, new capabilities |

### Example Walkthrough

A Cognee-backend client and operator would:

1. Add several memories with scopes, metadata and system stamps to one space on a Cognee-backed server.
2. Call `list_memories` with a scope and a small page size, receive a page with a `next_cursor`, and follow it until no cursor remains; every reachable memory appears once and the complete read is not marked incomplete.
3. In a space holding memories up to Cognee's list ceiling, see every page marked incomplete so the client knows more memories may exist.
4. Export the space, import it into another space and migrate it to and from a test backend; content, scope and metadata arrive intact, and truncation or incomplete dedup is reported when a read hits a ceiling or the export cap.

### Interpretation Decisions

| Source signal | Story interpretation | Confidence | Verify? |
|---------------|---------------------|------------|---------|
| "list `next_cursor` and `incomplete`" and the declared list ceiling | When Cognee cannot page through every memory, the adapter declares a positive `list_ceiling` and marks every page incomplete once reachable memories hit that ceiling; `list_ceiling` is `None` only when every memory is reachable | MEDIUM | Yes |
| "export, import and migration preserve content, scope and metadata" | Adapter unit tests exercise the policy transfer paths with mocked Cognee as one side and the in-memory test backend as the other, so preservation, isolation and truncation flags are verified without a live service | HIGH | Yes |
| "`list` is expected where Cognee can satisfy it" | Cognee's bounded dataset enumeration and raw content reads can support the contract's list behavior in adapter tests; if they cannot, the adapter must not declare `list` and the transfer tools must not register | MEDIUM | Yes |

### Review Questions

- [ ] Should a list read that reaches exactly the declared ceiling be marked incomplete because more memories may exist beyond it?
- [ ] Is declaring a positive list ceiling acceptable when Cognee can page only within its enumeration bound, rather than declining `list`?
- [ ] Is pairing mocked Cognee with the in-memory test backend sufficient for the transfer stories, rather than requiring a second live store?

---

## Part 2 — Coder Contract

*For the Coder. Implementation-ready acceptance criteria and context.*

## Source References

Source revision: "14fd96ba6fe915062bb34e7b181179c65b52e102"

### Direct References

- "SRC-GOAL-SPEC": "specs/runs/noe-412-20261220-1.md#General Specification"
- "SRC-GOAL-SOLUTION": "specs/runs/noe-412-20261220-1.md#Solution Overview"
- "SRC-GOAL-USERS": "specs/runs/noe-412-20261220-1.md#Target Users"
- "SRC-GOAL-SUCCESS": "specs/runs/noe-412-20261220-1.md#Success Criteria"
- "SRC-GOAL-PROOF": "specs/runs/noe-412-20261220-1.md#Proof Environment"
- "SRC-ARCH-CONTRACT": "docs/architecture.md#What a backend guarantees"
- "SRC-ARCH-POLICY": "docs/architecture.md#Policy beyond spaces"
- "SRC-ARCH-SPACES": "docs/architecture.md#Spaces"
- "SRC-REF-OPTIONAL": "docs/reference.md#Optional — registered only when the backend declares the operation behind them"

### Obligation Coverage

- "OBL-001" -> "SRC-GOAL-SPEC"
- "OBL-002" -> "SRC-GOAL-SOLUTION", "SRC-GOAL-USERS"
- "OBL-011" -> "SRC-REF-OPTIONAL", "SRC-ARCH-CONTRACT", "SRC-ARCH-POLICY", "SRC-ARCH-SPACES"

## Goal

A Cognee-backed server pages through a space's memories with scope filtering, cursor paging and an honest incomplete ceiling, and export, import and migration preserve content, scope and metadata between Cognee and test backends, verified by adapter unit tests under `tests/backends/test_cognee_optional.py` without a live Cognee service.

## Parent Epic

`specs/epics/noe-412-20261220-1/20261223-184928-ep-1.md` — Capability CAP-002.

## Context

This document owns the optional `list` behavior and the transfer paths that depend on it. Capability and status declarations are in `cognee-capability-declaration.md`; CAP-001 owns the core storage and read model; CAP-004 owns live conformance and proof.

## Personas

- **Cognee-backend client or operator** -> SRC-GOAL-USERS: lists, exports and imports memories through the standard memcp tools and expects paging, space isolation and honest completeness reporting.
- **memcp maintainer** -> SRC-GOAL-USERS: verifies list and transfer behavior against mocked Cognee and test backends without a live service.

## General Information

Applies to: the entire scope (all stories).

### Non-Functional Requirements

- NFR-000-2 -> SRC-GOAL-SUCCESS, SRC-GOAL-PROOF: adapter unit tests run in `make check` without a live Cognee service or Cognee environment variables.
- NFR-000-4 -> SRC-ARCH-CONTRACT, SRC-ARCH-POLICY: list and transfer failures reach callers as fixed `MemoryAPIError` codes and messages without Cognee's response text.

### Related External Components

- C-001 Cognee REST service -> SRC-GOAL-SPEC: the store behind the adapter; unit tests mock its HTTP responses and require no live service.

### Out of Scope

- Capability and status declarations, and implementing `update`, `history` or `entities`.
- Conformance fixture registration and the live Cognee proof (CAP-004).
- Operator configuration, deployment documentation and operator reference docs (CAP-003).
- New capabilities beyond the contract's optional set, batch operations and backend-specific MCP tools.
- Policy, keys, grants and 12-tool MCP surface changes.

### Assumptions

- **ASM-000-1**: Cognee 1.6.6 can enumerate a partition's memories with bounded paging and report when more memories exist or a store ceiling was reached. — *Why*: the goal lists `list` as an optional capability and export/import depend on it; the adapter may decline to declare `list` only if its contract behavior cannot be supported in adapter tests. — Confidence: MEDIUM
- **ASM-000-2**: Transfer unit tests can pair mocked Cognee with the in-memory test backend as the other side without a second live service. — *Why*: CAP-002 owns adapter unit tests without a live Cognee service. — Confidence: HIGH

### Open Questions

- None.

---

## Story ST-005 - List pages, scope filtering and incomplete ceiling on Cognee

Priority: P1

### Inherited Obligations

- OBL-001 -> SRC-GOAL-SPEC
- OBL-002 -> SRC-GOAL-SOLUTION, SRC-GOAL-USERS
- OBL-011 -> SRC-REF-OPTIONAL, SRC-ARCH-CONTRACT, SRC-ARCH-POLICY, SRC-ARCH-SPACES

### User Story

**As a** Cognee-backend client or operator, **I want to** page through a space's memories with scope filtering and an honest incomplete signal, **so that** I can browse and hand off memories without missing those beyond Cognee's list ceiling.

### Acceptance Criteria

- AC-005-1: Given memories stored in a Cognee space with content, scope, metadata, system and timestamps, when `list_memories` is called for that partition, then each listed memory carries its stored content, partition, scope values as strings, metadata, system and timestamps, and no memory from another partition, near-variant partition or non-matching scope is returned.
- AC-005-1b: Given a scope filter, when `list_memories` is called, then only memories whose stored scope contains every requested scope value are returned, comparing numeric and boolean values as their stored strings; an unknown scope key or nested boolean filter is refused with `ValueError` before any store request.
- AC-005-1c: Given a partition `validate_partition` refuses, when `list_memories` is called for it, then it raises `MemoryAPIError` 400 before any store request.
- AC-005-2: Given more memories than one page can hold, when `list_memories` is called with `limit`, then it returns at most `limit` memories with a `next_cursor` while more reachable memories remain; following `next_cursor` across pages returns every reachable memory exactly once and ends with `next_cursor` absent, and a complete read within the ceiling reports `incomplete: false`.
- AC-005-2b: Given a cursor the adapter cannot read, when `list_memories` is called with it, then it raises `ValueError` without returning a page.
- AC-005-2c: Given a space with no memories, when `list_memories` is called, then it returns an empty page with `next_cursor` absent and `incomplete: false`.
- AC-005-3: Given the adapter declares `list_ceiling` as a positive integer, when a space's memories reach or exceed that ceiling, then every page reports `incomplete: true` and paging stops at the reachable bound; when the space holds fewer memories than the ceiling, every page reports `incomplete: false` and paging ends with `next_cursor` absent.
- AC-005-3b: Given the adapter declares `list_ceiling` as `None`, when `list_memories` pages through the space, then every memory is reachable and complete reads report `incomplete: false`.

### Depends on

Implementation ordering:

- Story ST-001 - Core memory lifecycle on Cognee (CAP-001)

### Out of Scope

- Export, import and migration (ST-006), capability and status declarations, conformance fixtures, live proof, and implementing `update`, `history` or `entities`.

### Assumptions

- **ASM-005-1**: Cognee 1.6.6 can enumerate a partition's memories with bounded paging and return each memory's stored metadata and content, so listed memories can be reconstructed. — *Why*: the adapter's existing search and get paths already read stored item metadata and content. — Confidence: MEDIUM

### Open Questions

- None.

---

## Story ST-006 - Export, import and migration with Cognee

Priority: P1

### Inherited Obligations

- OBL-001 -> SRC-GOAL-SPEC
- OBL-002 -> SRC-GOAL-SOLUTION, SRC-GOAL-USERS
- OBL-011 -> SRC-REF-OPTIONAL, SRC-ARCH-CONTRACT, SRC-ARCH-POLICY, SRC-ARCH-SPACES

### User Story

**As a** Cognee-backend client or operator, **I want to** export, import and migrate memories between Cognee and another backend without losing content, scope or metadata, **so that** I can back up, restore and move spaces with honest completeness reporting.

### Acceptance Criteria

- AC-006-1: Given a Cognee space with memories, when export runs through the policy transfer path, then it follows the list `next_cursor` until the space ends or the export cap is reached, returns each reachable memory's id, timestamps, author, content, scope and metadata, and reports `truncated: false` when the read completes within the cap and no page is marked incomplete.
- AC-006-1b: Given any list page is marked incomplete or the export stops at the export cap, when export runs, then `truncated` is `true` and the payload holds only the memories read up to that point.
- AC-006-2: Given entries with content, scope and metadata, when import runs into an empty Cognee space with `skip` or `duplicate`, then each created memory stores the content verbatim without extraction, keeps scope values as strings and metadata as given, belongs to the importing partition, and carries a system stamp naming the importing writer as author and creator with the importing partition as space.
- AC-006-2b: Given existing memories in the importing Cognee space, when import runs in `skip` mode, then dedup is by content plus scope (same content in another scope is imported) and follows the list `next_cursor`; `dedup_incomplete` is `true` when the dedup list is marked incomplete or cut by the export cap and `false` for a complete dedup read.
- AC-006-2c: Given import runs with `on_conflict=duplicate`, then it writes entries without a dedup read and reports `dedup_incomplete: false`; identical content in the same scope follows Cognee's add outcome rather than creating a second copy.
- AC-006-3: Given a migration between Cognee and an in-memory test backend in either direction, when it completes, then every source memory's content, scope and metadata land in the target partition, the landed system copies the source system with `space` set to the target partition, and source and target remain isolated.
- AC-006-4: Given a migration whose source list is incomplete or cut by the cap, when it runs, then the report marks `truncated: true`; given its target dedup read is incomplete or cut by the cap, then the report marks `dedup_incomplete: true`; when both reads are complete, both flags are `false` and `errors` is empty.

### Depends on

Implementation ordering:

- Story ST-005 - List pages, scope filtering and incomplete ceiling on Cognee
- Story ST-001 - Core memory lifecycle on Cognee (CAP-001)

### Out of Scope

- Live conformance runs and fixtures, operator configuration and documentation, capability and status declarations, implementing `update`/`history`/`entities`, batch operations, backend-specific MCP tools and policy changes.

### Assumptions

- **ASM-006-1**: Mocked Cognee paired with the in-memory test backend exercises both transfer directions and the policy transfer paths without a live service. — *Why*: CAP-002 owns adapter unit tests that run in `make check` without Cognee environment variables. — Confidence: HIGH
- **ASM-006-2**: Importing with extraction disabled stores content verbatim through Cognee's existing add path. — *Why*: the core adapter's add path already stores content as given. — Confidence: HIGH

### Open Questions

- None.
