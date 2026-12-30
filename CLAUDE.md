# memcp

Provider-neutral, multi-tenant gateway for memory backends. Python, MCP Python SDK 2.0, deployed behind a reverse proxy.

memcp shows clients what each backend can do rather than forcing every backend into one fixed set of tools. `ROADMAP.md` has the stages and what 1.0 promises.

## Rules

The project rules are in `GUARDRAILS.md`:

@GUARDRAILS.md

## Corrections

- The server class is `mcp.server.mcpserver.MCPServer` (SDK 2.0). It was `mcp.server.fastmcp.FastMCP` on SDK 1.x — that module is gone in 2.0, and the standalone `fastmcp` package was never what this uses
- Every dependency in `pyproject.toml` carries an upper bound. CI installs unpinned, so an unbounded floor lets an upstream major redden `main` on its release day
- mem0 self-hosted at v2.2.1 accepts one level of AND/OR/NOT beside a flat `user_id` in `POST /search`. Deeper nesting answers 200 with no results, and an id only inside `AND` answers 400. memcp refuses all of them (`nested_filter`)
- mem0 self-hosted list endpoint does NOT filter by metadata and does NOT paginate
- mem0 PUT /memories/{id} returns `{"message": "..."}`, not the memory — must GET after PUT
- mem0 PUT /memories/{id} merges `metadata` into the stored record and can't delete a key, and answers 400 to a body with none of `text`, `metadata` and `expiration_date`
- mem0 GET /entities mixes every tenant's user, agent and run values — `entities()` counts the tenant's own `GET /memories` instead
- mem0 single-ID endpoints (GET/PUT/DELETE/history) are global — adapter does fetch-then-verify for ownership
- The MCP SDK enables DNS-rebinding protection only when the `host` passed to `streamable_http_app` is `127.0.0.1`, `localhost` or `::1`. Every other value, including `0.0.0.0`, leaves Host and Origin unvalidated — set `MEMCP_ALLOWED_HOSTS` to turn it on
- `mem0` and `cognee` declare `entities` (the `memory_entities` tool), which only counts memories by agent and run. Cognee builds a knowledge graph that memcp doesn't expose yet; mem0 at the supported release has none. `sqlite` and `in_memory` don't declare it — `memory_status` is what agents read, so a capability list has to match the prose
- `docs/tool-surface.json` is generated from the full capability set (`ALL_CAPABILITIES`), not from whichever backend declares the most. A backend honestly dropping a capability must not look like a tool removed for everyone. The snapshot makes a change deliberate; it doesn't freeze the tools

## Skills

Project conventions go in `.claude/skills/`; list each one here, and check the relevant one
when working in an unfamiliar area.

## Verify

Run `make check` before declaring work done — it runs CI's lint, typecheck, test, build
and audit checks:

```bash
make check
```

Individual targets (`make lint`, `make test`, …) speed up the inner loop; `make help`
lists them. `tests/mem0/README.md` runs the conformance suite against a real mem0.
