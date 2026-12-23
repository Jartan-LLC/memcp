# memcp product vision

memcp is a backend-agnostic, multi-tenant Model Context Protocol (MCP) memory server. AI clients connect over streamable HTTP and get persistent long-term memory, either through durable keyless local storage (`sqlite`) or through `mem0` for semantic search and a knowledge graph.

## Product commitments

- Every backend implements the `backends/base.py` contract and passes the shared conformance suite in `tests/conformance`.
- Every memory belongs to exactly one space for its life, and every key has a single `reader` or `writer` grant on one space.
- Policy decisions are made once, in `memcp/policy/`; a backend never relaxes or reinterprets them.
- The MCP tool surface is a frozen set of 12 tools for adding, searching, listing, updating and deleting memories, with flat scope filtering (`agent_id`, `run_id`).
- Secrets are stored only as bearer-token hashes, and every policy decision is written to an audit log.

## Roadmap direction

The repository roadmap moves from v0.2 (spaces, keys and a proven backend seam) through v0.3 (a fourth, Cognee backend that validates the contract, with one documented breaking protocol revision allowed) and later operations and developer-experience work to v1.0, a protocol freeze with semantic versioning. Current status is v0.2.0, with API changes allowed before v1.0.

## Provenance

Derived from `README.md`, `ROADMAP.md` and `docs/architecture.md` in this repository.
