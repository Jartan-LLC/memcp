# memcp Roadmap: a provider-neutral gateway for memory backends

memcp sits between AI clients and the systems that store their memories. It owns identity,
access, isolation, auditing and migration, and will report usage. Each backend keeps its own
way of extracting, searching and connecting memories, and memcp shows clients what that
backend can do instead of hiding it behind one fixed set of tools.

Two audiences decide what matters here: the sysadmin who runs memcp for a team, and the
developer who builds an agent on it.

**Current state (2026-12-29):** v0.2.0 is released, with the `mem0`, `sqlite` and
`in_memory` backends, keys limited to one space, an audit log, and export and import. The
`cognee` backend and the capability card, the first item of stage 1, are merged and not yet
released. One deployment serves one backend. Everything else below is planned.

## Stage 1 — Show what each backend can do

- A capability card for each backend: the operations it offers, how it searches, its limits
  and its own tools. `memory_status` returns it.
- Tools that only one backend has, registered from what it declares, as the optional shared
  tools are today. First candidates: a graph query on Cognee, and adding a whole
  conversation on mem0.
- Finer declarations: a backend says whether `update` can change content, metadata or both,
  and `memory_entities` gives way to a graph backend's own tools and to counts that memcp
  makes itself.
- Conformance tests for the cards, for native tools, and for the
  [gaps in today's tests](docs/architecture.md#what-the-tests-check-today).
  [docs/architecture.md](docs/architecture.md#what-a-backend-guarantees) lists what memcp
  demands of a backend, with the reason for each demand.

Done when: the mem0 and Cognee cards differ, a test shows that each card matches the
registered tools, and one native tool on each backend works without backend-specific code
in `memcp/policy/` or `memcp/tools/` and returns nothing from another space in a test with
two spaces. If that turns out to need such code for every operation, the gateway design has
to change before more backends are added.

## Stage 2 — Several backends behind one server

- Each space is placed on one backend. Writes go there and nowhere else.
- A failed backend gives an error. memcp never falls back to another backend silently.
- `/health` reports each backend, and the audit log names the one a call used.

Done when: tests show that a write reaches only its space's backend, and that a failed
backend causes no read or write on another one.

## Stage 3 — Move a space between backends safely

- A report of what would be lost, before anything is written.
- Export, import, a check of the result, then the switch; and a way back.
- A receipt for each step, with counts, hashes and losses but no memory content.

Done when: a space moves from mem0 to Cognee and another from Cognee to mem0, against real
services, and each receipt matches what the target holds.

## Stage 4 — Operations and administration

What a sysadmin needs to run memcp for other people:

- **OAuth sign-in for MCP clients**, beside keys. Many people use ChatGPT, and it can't send
  a key: it signs in with OAuth. Claude, Claude Code and VS Code can do either. An identity
  provider that the operator chooses will sign the user in and issue a token. memcp will
  check that token on every request and look up the space the operator gave the user. An
  operator without a provider will be able to use a hosted one, or run an open-source one from
  a Compose example that we will publish. This needs nothing from stages 1 to 3 and no
  registry, so it can ship before them.
  [docs/architecture.md](docs/architecture.md#planned-oauth-sign-in) has the design.
- **Registry** of spaces, keys, OAuth users, grants and placements, as an alternative to the
  keys file ([#112](https://github.com/Jartan-LLC/memcp/issues/112)). It includes deleting a
  whole space, and a `manager` relation that administers spaces without reading their
  memories.
- **Admin REST API** for everything in the registry, plus usage, health and the audit log.
- **Dashboard** on top of that API: spaces, keys, OAuth users, health, usage and cost, and
  recent audit records. It can create and revoke keys. It shows no memory content.
- **Usage and cost metrics** per backend, space and key: calls, errors, response time and
  volume, and what the backend spent. Where a backend reports tokens or cost, memcp records
  its figures. Where it doesn't, memcp estimates from prices the operator sets, and labels
  the result an estimate. The call metrics need no registry, so they can ship earlier.
- **Retention:** an age limit per space, after which memcp deletes memories.
- **Backup and restore** of what memcp itself stores: the registry, placements, receipts,
  usage counts and the SQLite file, with documented steps.
- **Safe retries:** an idempotency key on `add_memory`. Clients are told they may retry
  after a `timeout`, and today that can store a memory twice.
- **Deployment:** memcp and its backend started with one command
  ([#105](https://github.com/Jartan-LLC/memcp/issues/105)), a check that a deployment works
  end to end ([#106](https://github.com/Jartan-LLC/memcp/issues/106)), separate readiness
  and liveness probes, and documented rate limiting at the reverse proxy.
- **Paging** that doesn't skip or repeat a memory when the space changes between pages,
  where the store allows it.

Done when: a CI test starts memcp with two backends, creates ten spaces and their keys
through the admin API, and uses them all at once. No call reaches another space, a revoked
key is refused on its next request, a `manager` key can't read a memory, and the API, the
metrics and the dashboard all report exactly the calls the test made and the cost its prices
give. Retention, safe retries, the one-command start and a restore from a backup each have a
CI test of their own.

OAuth sign-in has one too, which runs the identity provider from the Compose example. A
client without a key signs in and uses its space, while another client uses a key on the same
server. The signed-in client can't reach another space. memcp refuses a token that the
provider didn't sign, even if it names a known user. It also refuses an expired token, a
token for another server, a token from another issuer, a token without the required scope,
and a user the operator hasn't given a space. Once the registry exists, the same test also
runs with users added through the admin API, and a removed user is refused on the next
request. Before the release that adds OAuth we also connect ChatGPT by hand. That needs a
ChatGPT account, so it isn't part of the finish line.

## Stage 5 — Backends maintained outside this repository

- memcp loads an installed adapter package by name
  ([#107](https://github.com/Jartan-LLC/memcp/issues/107)).
- A conformance package that an adapter runs in its own CI, a CI template, a guide to
  writing an adapter, and a published API reference.

Done when: we publish one adapter from a separate repository that imports only the
published package. It installs beside an unmodified memcp release, is selected by name, and
passes the conformance package in its own CI.

## Stage 6 — 1.0

1.0 is the release where stages 1 to 5 are done and the promises below take effect.

Done when: CI upgrades a deployment from the last 0.x release to 1.0 with the documented
steps, and its settings, keys, OAuth users, memories and exports still work. The conformance
tests pass against real mem0 and Cognee services. No check required of every backend is
skipped, except a partition test whose partition the backend refuses.

## What 1.0 promises

The MCP tools aren't frozen. They follow what the backend offers. Some clients read
the current list when they connect, as Claude Code normally does. Others can keep an older
copy: ChatGPT does when a workspace uses a shared tool list, until an admin publishes the
update. A client can rely on this instead:

- `memory_status` and the tool list describe the backend in use, and agree with each other.
- A tool name shared by several backends does the same job on all of them, and
  `memory_status` says where they differ: whether `add_memory` extracts facts, and how
  `search_memory` ranks. A tool that would do a different job gets a new name.
- Isolation between spaces, access rules and error codes are the same on every backend.
- The changelog names every change memcp makes to a shared tool.

Other things are written once and break later, with no tool list that shows the change. From
1.0, an incompatible change to any of these needs a major release and upgrade steps:

- the names of the package and the command;
- settings: environment variables, including those for OAuth, the keys file with its entries
  for OAuth users, and the placement of spaces;
- stored data: what memcp records with each memory, the registry with the space each OAuth
  user has, receipts and the SQLite file;
- the export format;
- the admin API, metric names and audit log fields, which scripts and alerts depend on;
- the adapter interface, which carries its own version number.

## Where other features stand

| Feature | When | Why |
|---|---|---|
| Graph queries ([#33](https://github.com/Jartan-LLC/memcp/issues/33)) | Stage 1 | Cognee builds a graph that clients can't query today. It becomes a native tool, so no `enable_graph` switch is needed |
| Whole conversations (`messages`) on add | Stage 1 | mem0 extracts facts from conversations, and memcp passes it one message at a time. A native tool can offer this without asking it of other backends |
| OAuth sign-in for MCP clients, beside keys | Stage 4 | Many people use ChatGPT, and it can't send a key. Until this exists, the way round is something in between that adds the key, such as OpenAI's tunnel client, and then everyone behind it shares that key |
| Idempotency key on `add_memory` | Stage 4 | A retried add can store a memory twice |
| Retention per space | Stage 4 | memcp has no age limit today, so a sysadmin with a retention rule has to find and delete old memories with a script |
| `manager` relation | Stage 4 | Whoever administers spaces shouldn't need to read them |
| Batch add ([#26](https://github.com/Jartan-LLC/memcp/issues/26)) | After 1.0 | `import_memories` already takes 1,000 memories per call, stored as given, so what is missing is speed and fact extraction in bulk. It moves up if stage 3 migrations prove too slow |
| Expiry date on a single memory | After 1.0 | Retention per space covers the common case, and an optional argument can be added without breaking anyone |
| OAuth sign-in to the dashboard | After 1.0 | The dashboard will take a `manager` key, and a reverse proxy can put single sign-on in front of it |
| Several spaces per key, shared spaces, users and organizations ([#112](https://github.com/Jartan-LLC/memcp/issues/112)) | After 1.0 | They add to the registry without changing existing keys. Until then, a client that needs two spaces uses two keys, and an OAuth user has one space |
| Narrower relations, such as delete-only | After 1.0 | They matter once people who don't trust each other share a space. New relations don't change existing keys |
| OpenTelemetry traces | After 1.0 | The stage 4 metrics will already show which backend is slow or failing |
| Memory browser in the dashboard | After 1.0 | It needs a rule for who may read memories; clients can already list and search their own |
| Vector search in the built-in backends ([#186](https://github.com/Jartan-LLC/memcp/issues/186)) | After 1.0 | `mem0` and `cognee` already search by meaning, and this adds an embedding model to the simplest install |
| `delete_entities` ([#29](https://github.com/Jartan-LLC/memcp/issues/29)) | After 1.0 | `delete_all_memories` already clears an agent or a run. Deleting everything about a person needs a backend that can list those memories, so it would be a native tool |
| Nested boolean filters | Only as a native option | Backends differ. mem0 v2.2.1 takes one level of `AND`, `OR` and `NOT` but finds nothing for deeper nesting, and memcp's other backends take none. memcp refuses them all today. A backend that supports them could declare them |
| Deduplication on add | Left to the backend | Deciding that two memories say the same thing is part of how a backend extracts facts. Import already skips exact copies by default |
| A sign-in service built into memcp | Not planned | Storing passwords and running sign-in pages safely is a job of its own, and existing identity providers do it. OpenAI's guide for ChatGPT strongly recommends using one |
| Client library | Not planned | Any MCP client that can send a key can use memcp, and OAuth will let in those that can't. The admin API will publish a description to generate clients from |
| Self-service signup | Not on this roadmap | It would matter for a public service, which this roadmap doesn't cover. An operator will create keys, and give OAuth users a space, through the admin API |
| Billing customers | Not on this roadmap | Usage and cost metrics will tell an operator what a backend costs. Charging someone for it is a separate question that this roadmap doesn't answer |

## Open questions

- **Which backends come after mem0 and Cognee.** Stage 1 will show how much work one takes.
- **A memory engine of our own.** It would be one more backend behind the gateway, held to
  the same checks as the others, and doesn't replace the gateway. Nothing is decided
  about it yet, and no stage waits for it.
- **The name memcp.** If it changes, it changes before 1.0, because 1.0 promises stable
  package and setting names.

## Earlier roadmap

The [roadmap as of v0.2.0](https://github.com/Jartan-LLC/memcp/blob/v0.2.0/ROADMAP.md)
aimed at one frozen interface shared by every backend. This one replaces it.
