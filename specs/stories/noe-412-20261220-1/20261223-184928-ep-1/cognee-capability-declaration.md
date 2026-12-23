# User Stories: Truthful capability, retrieval, fact-extraction and ceiling declarations

Status: review

---

## Part 1 — Story Review

*For the intent owner. Verify the user-visible behavior before coding starts.*

### Promise

**Before these stories:** a memcp server using Cognee as its backend declares no optional capabilities and reports no list ceiling, so clients cannot tell which optional operations and transfer tools it serves, and code calling an unserved operation has no clean refusal contract.

**After these stories:** `memory_status` and the registered tools show exactly what Cognee serves — semantic retrieval, its fact-extraction flag, its list ceiling and the optional capabilities it actually implements — and every undeclared optional operation raises `NotImplementedError` before touching Cognee, while the 12-tool surface and other backends stay unchanged.

### Behavior Map

| Story | User-visible change | Source intent captured | Main exclusion |
|-------|---------------------|-----------------------|----------------|
| ST-007 — Truthful capability, retrieval, fact-extraction and ceiling declarations on Cognee | An agent or operator sees Cognee's real capabilities, retrieval kind, fact-extraction flag and list ceiling in `memory_status`, and only tools Cognee can serve are registered | SRC-GOAL-SPEC; SRC-ARCH-CONTRACT; SRC-REF-OPTIONAL; SRC-ARCH-POLICY | Implementing `update`, `history` or `entities`; changing the 12-tool surface or other backends |
| ST-008 — Undeclared optional operations refuse cleanly | Calling an optional operation Cognee does not serve raises `NotImplementedError` without touching Cognee | SRC-ARCH-CONTRACT; SRC-REF-OPTIONAL; SRC-GOAL-SOLUTION | Declaring or implementing new optional operations; live conformance |

### Example Walkthrough

A Cognee-backend client and maintainer would:

1. Connect to a Cognee-backed memcp server and call `memory_status`, seeing backend `cognee`, retrieval `semantic`, `extracts_facts` matching how add behaves, the adapter's declared `list_ceiling`, and the capability tools derived from its declared capabilities.
2. See `list_memories`, `export_memories` and `import_memories` registered for the declared `list` capability, and no `update_memory`, `memory_history` or `memory_entities`.
3. Call `list_memories` and `export_memories` successfully, while an import requesting `on_conflict=overwrite` is refused as `not_supported` because `update` is not declared.
4. Call `update`, `history` or `entities` directly on the adapter and receive `NotImplementedError` before any Cognee request; the maintainer's adapter unit tests confirm all of this without a live Cognee service.

### Interpretation Decisions

| Source signal | Story interpretation | Confidence | Verify? |
|---------------|---------------------|------------|---------|
| "The capability-declaration story owns deciding which of `update`, `history` and `entities` the adapter declares" | The adapter declares only `list`; it omits `update`, `history` and `entities` because their contract behavior (stable-id updates with metadata-key removal, per-memory change history, graph entities) is not served, and their methods inherit `NotImplementedError` | HIGH | Yes |
| "A client or operator reading `memory_status` sees ... its list ceiling" | `memory_status` exposes the adapter's declared `list_ceiling` as a status field; tool names, input schemas and capability-gated registration behavior stay unchanged | HIGH | Yes |
| "Declaring `extracts_facts` and `retrieval` follows observed Cognee behavior" | The adapter declares retrieval `semantic` and `extracts_facts: false` while its add path stores content verbatim; live conformance remains CAP-004 | MEDIUM | Yes |

### Review Questions

- [ ] Is declaring only `list` and omitting `update`, `history` and `entities` the right honest boundary for Cognee 1.6.6?
- [ ] Should `memory_status` expose `list_ceiling` as a field for every backend, or only for backends that declare a ceiling?
- [ ] Should `extracts_facts` remain `false` while Cognee's add path stores content verbatim, even though cognify builds a graph?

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

A Cognee-backed server truthfully declares its optional capabilities, semantic retrieval, fact-extraction flag and list ceiling in `memory_status` and the registered tool set, and every undeclared optional operation raises `NotImplementedError`, verified by adapter unit tests under `tests/backends/test_cognee_optional.py` without a live Cognee service.

## Parent Epic

`specs/epics/noe-412-20261220-1/20261223-184928-ep-1.md` — Capability CAP-002.

## Context

This document owns capability and status declarations, the `update`/`history`/`entities` declaration decision, and undeclared-operation refusals. List paging and transfer behavior are in `cognee-list-paging-transfer.md`; CAP-004 owns live conformance. Exposing the declared list ceiling through `memory_status` needs a read-only pass-through in `memcp/policy/` and `memcp/tools/insight.py`; it adds no tool, changes no input schema and changes no capability-gated registration rule.

## Personas

- **Cognee-backend client or operator** -> SRC-GOAL-USERS: reads `memory_status` and uses only the tools the server exposes.
- **memcp maintainer** -> SRC-GOAL-USERS: checks that declarations match implementation and that no unserved tool is registered.

## General Information

Applies to: the entire scope (all stories).

### Non-Functional Requirements

- NFR-000-2 -> SRC-GOAL-SUCCESS, SRC-GOAL-PROOF: adapter unit tests run in `make check` without a live Cognee service or Cognee environment variables.

### Related External Components

- C-001 Cognee REST service -> SRC-GOAL-SPEC: the store the declarations describe; unit tests mock its HTTP responses.

### Out of Scope

- Implementing or declaring `update`, `history` or `entities`.
- Changing the 12-tool MCP surface, tool input schemas or capability-gated registration behavior.
- Conformance fixture registration and the live Cognee proof (CAP-004).
- Operator configuration and documentation (CAP-003).
- New capabilities beyond the contract's optional set, batch operations and backend-specific MCP tools.

### Assumptions

- **ASM-000-1**: Cognee 1.6.6 supports bounded list paging in adapter tests, so the adapter can declare `list`; if its contract behavior cannot be supported in adapter tests, `list` must not be declared. — *Why*: the goal lists `list` as an optional capability and export/import depend on it; the epic permits declining `list` only when adapter tests cannot support it. — Confidence: MEDIUM
- **ASM-000-2**: `update`, `history` and `entities` may be honestly omitted from `capabilities()` because their contract behavior cannot be supported in adapter tests. — *Why*: the goal names them optional and requires undeclared capabilities to behave like other backends. — Confidence: HIGH
- **ASM-000-3**: Declaring `extracts_facts` and `retrieval` follows observed Cognee behavior and the contract's declarations; no new tool or policy branch is needed. — *Why*: `memory_status` reads backend declarations already. — Confidence: HIGH

### Open Questions

- None.

---

## Story ST-007 - Truthful capability, retrieval, fact-extraction and ceiling declarations on Cognee

Priority: P1

### Inherited Obligations

- OBL-001 -> SRC-GOAL-SPEC
- OBL-002 -> SRC-GOAL-SOLUTION, SRC-GOAL-USERS
- OBL-011 -> SRC-REF-OPTIONAL, SRC-ARCH-CONTRACT, SRC-ARCH-POLICY, SRC-ARCH-SPACES

### User Story

**As a** Cognee-backend client or operator, **I want to** see Cognee's true optional capabilities, retrieval kind, fact-extraction flag and list ceiling in `memory_status` and the registered tools, **so that** I rely only on operations the server actually serves.

### Acceptance Criteria

- AC-007-1: Given the Cognee adapter, when its declarations are read, then `retrieval` is `semantic`, `extracts_facts` matches its add behavior and is `false` while content is stored verbatim, `list_ceiling` is a positive integer or `None` consistent with its list reach, and `capabilities()` is `{"list"}` — declaring `list` and omitting `update`, `history` and `entities`.
- AC-007-2: Given a Cognee-backed server, when `memory_status` is called, then it reports backend `cognee`, `retrieval: "semantic"`, `extracts_facts` matching the adapter declaration, `list_ceiling` matching the adapter's declared ceiling, and a capabilities list naming `list_memories` for the declared `list` capability plus `get_memory`, with no tool named for an undeclared capability.
- AC-007-3: Given the MCP tools registered for Cognee, then `list_memories`, `export_memories` and `import_memories` are present while `update_memory`, `memory_history` and `memory_entities` are absent; every capability tool named by `memory_status` is registered and no tool exists for an undeclared capability; the 12-tool surface snapshot and other backends' registered tool sets are unchanged.
- AC-007-3b: Given Cognee declares no `update` capability, when import requests `on_conflict=overwrite`, then it is refused with `not_supported` without changing existing memories.

### Depends on

Implementation ordering:

- Story ST-005 - List pages, scope filtering and incomplete ceiling on Cognee

### Out of Scope

- Implementing `update`, `history` or `entities`; changing the 12-tool surface, input schemas or registration rules; live conformance; operator configuration and documentation.

### Assumptions

- **ASM-007-1**: `update`, `history` and `entities` may be omitted because their contract behavior is not supported in adapter tests. — Confidence: HIGH
- **ASM-007-2**: `extracts_facts` and `retrieval` declarations follow observed Cognee behavior without adding a tool or policy branch. — Confidence: HIGH

### Open Questions

- None.

---

## Story ST-008 - Undeclared optional operations refuse cleanly

Priority: P1

### Inherited Obligations

- OBL-001 -> SRC-GOAL-SPEC
- OBL-002 -> SRC-GOAL-SOLUTION, SRC-GOAL-USERS
- OBL-011 -> SRC-REF-OPTIONAL, SRC-ARCH-CONTRACT

### User Story

**As a** memcp maintainer, **I want to** have every optional operation Cognee does not declare raise `NotImplementedError` before touching the store, **so that** clients and tests never mistake an unserved operation for a working one.

### Acceptance Criteria

- AC-008-1: Given Cognee's declared capabilities omit `update`, `history` and `entities`, when `update`, `history` or `entities` is called directly on the adapter, then it raises `NotImplementedError` and no Cognee HTTP request is made.
- AC-008-1b: Given an optional capability in `ALL_CAPABILITIES` that is absent from `capabilities()`, when its corresponding backend method is called, then it raises `NotImplementedError`, so the check dynamically covers every undeclared optional operation rather than a hard-coded subset.
- AC-008-2: Given the adapter declares `list`, when `list_memories` is called, then it does not raise `NotImplementedError` and serves pages as ST-005 requires.

### Depends on

Implementation ordering:

- Story ST-005 - List pages, scope filtering and incomplete ceiling on Cognee
- Story ST-007 - Truthful capability, retrieval, fact-extraction and ceiling declarations on Cognee

### Out of Scope

- Implementing any undeclared optional operation, changing tool registration, live conformance and operator documentation.

### Assumptions

- None.

### Open Questions

- None.
