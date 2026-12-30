# Architecture

How memcp is divided, what each part owns, and the rules a change is checked against.
For running memcp, see [deployment.md](deployment.md); for settings and tools,
[reference.md](reference.md).

This is the design memcp's restructure builds to, from the package move in
[#116](https://github.com/Jartan-LLC/memcp/issues/116) on. A file, check or setting it names
that isn't in the tree belongs to that design, not to the code.

memcp is a gateway: it sits between AI clients and memory backends, owns identity, access,
isolation, auditing and migration, and leaves each backend its own way of extracting,
searching and connecting memories. Parts marked "planned" are not implemented;
[ROADMAP.md](../ROADMAP.md) gives their order.

## Terms

| Term | Meaning |
|---|---|
| Store | The database or service that holds memories: a mem0 server, a SQLite file, process memory. |
| Backend | memcp's class for one kind of store, implementing `backends/base.py`. |
| Space | Where memories live, and the unit of isolation. Every memory belongs to exactly one space, for life. |
| Partition | The string a backend stores to mark a memory's space. Opaque to the backend, and never shown to a client. A space's partition is its name in the keys file. |
| Key | A configured identity: a name, one or more secrets (SHA-256 hashes of its bearer tokens), and one grant. Every request is made by one key. Planned: an entry for an OAuth user, which names a user at an identity provider in place of secrets. |
| Grant | A key's permission to use one space with one relation. |
| Relation | `reader` (read memories) or `writer` (read, add, change and delete any memory in the space). |
| Scope | `agent_id` and `run_id`: labels that organize memories inside a space. Not a security boundary. |
| System fields | `system["space"]` (the partition), `system["author"]` (name of the key that last wrote the memory) and `system["created_by"]` (name of the key that created it). Set only by policy. |
| Policy decision | A decision about what memcp accepts from a client or returns to it: the space a call reaches, what a key's grant allows, scope, authorship, metadata and limits. |
| Policy object | The instance of `policy.Policy` that `http/app.py` builds around the backend; `tools/` calls only it. |
| Capabilities | What a backend declares about itself: its optional operations (`update`, `list`, `history`, `entities`), its retrieval kind, whether it extracts facts, and its list ceiling (the most memories its `list` can reach), if it has one. It may add its store's version, and its reasons for what it can't do. |
| Placement | Planned: the one backend that holds a space. Today one deployment runs one backend, set by `MEMCP_BACKEND`. |
| Capability card | What `memory_status` returns about a backend: its name and version, the operations and native tools it offers, retrieval kind, whether it extracts facts, scope keys, limits, and what it can't do. [reference.md](reference.md#capability-card) lists the fields. |
| Native tool | Planned: an MCP tool that only one backend offers, declared by that backend. |
| Receipt | Planned: memcp's permanent record of one step of a migration: counts, hashes and losses, never memory content or secrets. |

## Packages

Calls go down the table, never up.

| Package | Owns | Never |
|---|---|---|
| `memcp/http/` | HTTP, Host checks, `/health`, resolving a bearer token to its key; `app.py` builds the backend and the policy object at startup | Calls a backend method |
| `memcp/tools/` | The MCP tools: names, argument schemas, error responses, and result shapes, which leave out the partition and every system field but the author. Calls the policy object it is given, and reads the backend's capabilities from it | Makes a policy decision, or holds a backend |
| `memcp/policy/` | Every policy decision, including what each key may do; import, export and migration; the only caller of a backend method | Knows a store's API |
| `memcp/backends/` | One backend per kind of store (mem0, sqlite, in_memory, cognee): storing, searching, fetching, history | Makes a policy decision |

Shared by all of them and importing nothing else from memcp: `types.py` (`Memory`,
`HistoryEntry`, result types, `MemoryAPIError`, `PolicyError`), `identity.py` (key, grant,
the current request's key, which has no default: reading it when no key is set raises) and
`config.py`.

```text
memcp/
  __main__.py, config.py, types.py, identity.py
  http/       app.py, auth.py (keys file, token resolution), hosts.py, logging.py
  tools/      __init__.py (register_tools), memories.py, bulk.py, transfer.py, insight.py, surface.py,
              _shared.py (annotations, error responses)
  policy/     __init__.py (one method per operation), access.py, scope.py, metadata.py,
              space.py (the space check), transfer.py, audit.py,
              card.py (limits, and what a backend can't do)
  backends/   base.py (the contract), capabilities.py, keyword.py, in_memory.py, sqlite.py,
              mem0/ (client.py, adapter.py), cognee/ (client.py, adapter.py)
```

Tests mirror the packages (`tests/http/`, `tests/tools/`, `tests/policy/`,
`tests/backends/`); `tests/conformance/` holds every backend to its contract.

Planned modules in `memcp/policy/` will choose the backend for a space, keep migration
receipts and count usage.

## Rules for changes

1. Make each policy decision once, in `memcp/policy/`. A backend also enforces the store
   invariants listed under "Required of every backend"; don't remove them as duplicates of
   policy's checks. A backend never relaxes or reinterprets a policy decision.
2. A module imports only from packages below it in the table, or from `types.py`,
   `identity.py` and `config.py`. Modules inside one package may import each other. A test
   fails on any other import.
3. In the server, only `http/app.py` constructs a backend, and only `policy/` calls a
   backend method, health and shutdown included. The tool-surface generator constructs its
   own backend and wraps it in a policy object, as `http/app.py` does. Only tests call a
   backend directly. A test fails on any other construction or call.
4. To add a backend, write one class that implements `backends/base.py` and declares its
   optional capabilities. Outside `backends/`, change only the backend setting in
   `config.py` and its construction in `http/app.py`. If `tools/` or `policy/` would need
   an edit, extend the contract instead.
5. Policy validates every argument except `cursor`, which only a backend can read, before
   calling a backend, and checks every result it can on the way back (the checks are listed
   per operation below).
6. Each policy decision has a test that calls `policy/` directly with input that breaks it.
   Each guarantee under "Required of every backend" has a test in `tests/conformance`, run
   against every backend; each check under "Checks for what a backend declares" runs only
   where the operation is declared. The tests still missing are listed under
   [What the tests check today](#what-the-tests-check-today).
7. Tools are registered from what a backend declares. Neither `tools/` nor `policy/` branches
   on which backend is in use.

## Keys and access

Keys are configured in a TOML file whose path `MEMCP_KEYS_FILE` gives:

```toml
[[keys]]
name = "laptop-claude"
secrets = ["sha256:<64 hex digits>"]  # two entries during a rotation
grants = [{ space = "team-notes", relation = "writer" }]

[[keys]]
name = "ci-reader"
secrets = ["sha256:<64 hex digits>"]
grants = [{ space = "team-notes", relation = "reader" }]
```

- A token is generated with `openssl rand -hex 32` or an equivalent random source. The file
  holds its SHA-256, so it holds nothing that grants access and can be version-controlled:

  ```bash
  printf 'sha256:%s\n' "$(printf %s "$TOKEN" | sha256sum | cut -d' ' -f1)"
  ```

- Names are unique and required, so every write has an author. A key's name never changes
  and is never given to another key, since stored memories record it. All of a key's
  secrets have the same access.
- Each key has exactly one grant.
- Planned in [#112](https://github.com/Jartan-LLC/memcp/issues/112): a registry of spaces,
  keys and grants managed through an API or UI, several grants per key, choosing a space
  per call, reads across spaces, a `manager` relation for administering a space, deleting
  a whole space with each
  backend declaring how completely it erases, users and organizations, and shared spaces.
  The registry resolves tokens to the same keys and grants, so policy doesn't change; a
  deployment uses the keys file or the registry, never both.
- **When `MEMCP_KEYS_FILE` is unset,** memcp runs as a single local key named `local` with
  `writer` on the space `default_user`, and refuses to bind any interface other than
  loopback.
- **When it is set,** a request with no token, or one that resolves to no key, is refused
  with 401; nothing falls back to a default key.

Startup refuses:

- `MEMCP_AUTH_TOKENS` or `MEMCP_AUTH_SEATS` set, since the keys file replaces them;
- `MEMCP_KEYS_FILE` set to a file that is missing or isn't valid TOML;
- an unknown field;
- a name outside `[A-Za-z0-9_.-]{1,64}`, or a duplicate name;
- a secret not of the form `sha256:` plus 64 lowercase hex digits, or one listed under two
  keys;
- a key with no grant or more than one;
- a relation other than `reader` or `writer`;
- a space named `*` or empty, or one the configured backend's `validate_partition` refuses
  (policy checks each granted space when `http/app.py` builds the policy object).

A space name that isn't portable to every backend (whitespace, control characters, more
than 128 characters) or that starts with `spc_` or `__` is logged as a warning and served.

### Relation needed per tool

| Tool | Relation |
|---|---|
| `search_memory`, `list_memories`, `get_memory`, `memory_history`, `memory_entities`, `export_memories` | `reader` or `writer` |
| `add_memory`, `update_memory`, `delete_memory`, `delete_all_memories`, `import_memories` | `writer` |
| `memory_status` | any key |

A key without the relation gets `forbidden`. A memory in another space and a missing
memory both get `not_found`.

## Spaces

memcp keeps spaces apart itself, whatever the store supports. On mem0, the backend also maps
the partition to mem0's `user_id`, so mem0's own filter applies to search, list and bulk
delete; mem0's by-id calls don't check ownership, so there memcp's checks are the only
isolation.

### How policy keeps spaces apart

The space comes from the key's grants: no argument, metadata or import payload can reach a
space the key isn't granted. With one grant per key, that is always the granted space.
Every backend call names exactly one partition.

The **space check** on a memory: its stored partition, and its `system["space"]` when it
has one, equal the partition policy asked for. A failed space check fails the request; an
`isolation_violation` event is logged without content, and the client gets the error code
`internal_error`.

| Operation | Before calling the backend | After |
|---|---|---|
| add | Set the partition; set `system` to `{space, author, created_by}`, author and creator both the calling key; refuse caller-supplied `system` or reserved metadata | For each item: one whose `event` is `add` or `update` is fetched and space-checked (an `update` item keeps its stored `created_by`, which the backend guarantees); a `delete` item is audited by id |
| search, list, export | Scope validated; partition set | Space check on every memory. A memory whose scope doesn't contain the requested scope is dropped, with a warning |
| get | — | Space check |
| update | Fetch the memory and space-check it; send `system` with its stored `created_by` (absent if it has none), `author` set to the calling key, and `space` | Space check on the updated memory |
| delete, history | Fetch the memory and space-check it | — |
| delete_all | Refuse an empty scope or an empty, null or wildcard value | Nothing can be checked after a bulk delete; the backend's store invariants are the protection |
| entities | Partition set | Entity rows carry no partition, so the backend's filter is the protection; the partition is never returned as an entity |
| import | As add for a new memory; as update for an overwrite; dedup reads the space's memories through list | As add and update |
| status, health | — | — |

**Import and export:** export returns each memory in the space with its id, timestamps,
author, content, scope and metadata; import reads only content, scope and metadata, writes into the
importing key's space, writes content as given (`infer=False`), and stamps each memory as
that key's write. Export, import's dedup read and `migrate()` follow `next_cursor` until
the list ends or memcp's export cap (`MAX_EXPORT`) is reached. An export or migration that
stops at the cap, or reads a list the backend marked incomplete, reports `truncated`. An
import or migration whose dedup read does either reports `dedup_incomplete`.
`list_memories` and `memory_entities` pass the backend's mark to the client as
`incomplete`.

**Migration:** `migrate()` is an operator function for moving memories between backends.
It isn't reachable by a client. It takes source and target partitions directly, refused
as a granted space would be (`*`, empty, or refused by that backend's
`validate_partition`); space-checks every memory it reads from the source; and writes each
to the target as given (`infer=False`), with `system` copied from the source and `space`
set to the target partition. It is audited as the operation `migrate`; its caller passes an
operator name, which the audit records as the key name. It also refuses a blank operator,
and logging that would drop its audit record.

**Trust within a space:** all keys with `writer` on one space trust each other. On a backend
that extracts facts (`infer=True`), `system["author"]` records the key that called add, not
whose words the facts came from.

## What a backend guarantees

`backends/base.py` is the contract. memcp demands something of a backend only when a named
party breaks without it: another space's data leaks, a client loses data without being told,
or memcp's own checks stop working. Anything else a backend declares, and clients read.

### Required of every backend

A backend:

- takes `partition: str` on every data method and stores it byte for byte;
- filters search, list, entities and bulk delete by exact equality on the partition, ANDed
  with the scope, and raises on a scope key it doesn't support rather than ignoring it;
- returns, on every memory, the partition it stored and the `system` fields it stored, as
  stored, never copied from the request;
- stores `system` as policy passes it, on add and on update, except that an add item it
  reports as `update` keeps the memory's stored `created_by` and `space`;
- refuses a metadata key under `_memcp_` or in the reserved set with `MemoryAPIError` 400,
  on add and on update, whether the key is set or removed;
- implements the required methods: `add`, `search`, `get`, `delete`, `delete_all`,
  `scope_keys`, `validate_partition`, `health` and, if it holds anything open, `close`;
- for an id that is missing or belongs to another partition, returns `None` from `get` and
  raises `MemoryAPIError` 404 from `update`, `delete` and `history`;
- never changes a memory's partition;
- returns scope values as strings, compared byte for byte;
- returns search results sorted by `score`, a number from 0 to 1 where higher is better.
  policy should apply a client's `threshold` to that score, but today it only passes it on:
  cognee applies it to the score, mem0 to its own similarity before it works out the score,
  and sqlite and in_memory ignore it. Planned: a backend that ranks without scores declares
  that, and its `search_memory` takes no `threshold`, so it never has to invent a number;
- reports each add item's `event`: `add`, `update` or `delete`;
- refuses a partition its store can't match by exact equality, on every call
  (`validate_partition`);
- refuses `delete_all` with an empty scope or an empty, null or wildcard value. Planned:
  `delete_all` itself becomes optional, and memcp lists and deletes one by one on a
  backend that offers `list` but no bulk delete. Where a list ceiling hides memories, it
  reports that some may remain. A backend with neither doesn't offer `delete_all_memories`;
- declares its optional capabilities by operation name (`update`, `list`, `history`,
  `entities`), its retrieval kind (keyword or semantic), whether it extracts facts, and its
  list ceiling if it has one, and raises `NotImplementedError` for an operation it doesn't
  declare;
- maps store errors to `MemoryAPIError`, keeping the store's response out of the message.

Where each backend keeps the system fields: a `system` column on sqlite, a field on
in_memory entries, the metadata key `_memcp_system` on mem0, and the item's external
metadata, outside the caller's metadata, on cognee.

On mem0, a removed key is written as `null` (only when the key is stored), since mem0
can't delete a metadata key. The mem0 backend drops null-valued keys from everything it
returns.

The reserved metadata set is defined once, in `backends/base.py`, and the `_memcp_`
prefix and the wildcard and empty-value check in `types.py`; nothing else keeps a copy.

Why these are demanded:

| Guarantee | Who breaks without it |
|---|---|
| `add`, `search`, `get` and `delete` | The client, which couldn't store, find or take back a memory, and policy, which reads a memory back with `get` to check its space |
| `scope_keys`, `health` and `close` | The client that must know which labels work, and the operator who must know whether the store is up and shut it down cleanly |
| Exact partition matching, `validate_partition`, `None` or 404 for another space's id, a partition that never changes | Every other space: its memories could be read, changed or deleted, or shown to exist |
| Returning the stored partition and `system`, never the requested ones | policy's space check, which would compare a request with itself and always pass |
| Storing `system` as passed | Anyone who relies on `author` to know which key wrote a memory |
| Refusing an unknown scope key, and an empty or wildcard `delete_all` | The client that asked for one agent's memories and deleted or read them all. policy refuses them first; this is the second lock |
| Refusing reserved metadata keys | Every space on a store that keeps `system` in metadata, where a client could forge it. policy refuses them first; this is the second lock |
| Scope values as strings | policy's scope filter and import's duplicate check, which compare text |
| Best-first search results, scored from 0 to 1 | The client that asks for the top few, and reads the score to judge a match |
| An `event` for each add | policy, which must know whether a memory is left to check, and the client that was told what changed |
| Declaring what is optional, and raising for the rest | The client that picks a tool that can't work |
| Fixed store errors | The operator, whose store's address and responses could reach a client |

### Checks for what a backend declares

No backend has to offer these operations. One that does is held to this much:

| Operation | Demanded | Who breaks without it | Declared instead |
|---|---|---|---|
| `update` | Changes only what the call names: other metadata keys and the content stay, and a removed key doesn't come back | The client that sets one key and silently loses the rest | Planned: whether it can change content, metadata or both, so a backend that can only replace text can still offer that |
| `list` | Returns each memory once while the space doesn't change, gives a `next_cursor` while more can be reached, and marks the result incomplete when some can't be | A client can't tell a cut-off list from a full one, and an export or migration loses memories without saying so | Its list ceiling |
| `history` | Has an entry for each change, oldest first | The client looking for what was overwritten, which would read a gap as "nothing changed" | Planned: which fields its entries have. memcp only passes them on, so no shared shape is needed. Until then every backend that offers it returns the same fields, and `author` is `null` where the store can't record it |

**`entities` is to be retired.** On mem0 and Cognee it only counts memories by agent and run,
which memcp can work out from `list`. The tests expect those rows, and real graph results
don't fit them. Planned: a graph backend offers its own query tools instead, and memcp
offers the counts by agent and run itself wherever a backend has `list`. Until then a row
must never contain the partition, and `incomplete` marks a count that may miss memories.

**The capability card asks nothing more of a backend.** memcp builds the card and
registers the tools from the same declarations, and a test compares them for each bundled
backend. For what memcp can't derive, such as the retrieval kind, it relies on the backend's
own tests. A backend may declare two more things for the card. Without its store's version,
the card says `unknown`; memcp makes no request to find out, so `memory_status` works while
the store is down and carries nothing the store sent. Without a reason for something it
can't do, the card gives a general one.

### Left to each backend

How a backend extracts facts, ranks results and builds a graph, and how it works around its
store's limits, belongs in that backend's own tests and is never compared across backends.
Both adapters have mocked tests. mem0 also runs against the stack in `tests/mem0/README.md`,
whose stand-in model extracts nothing, and Cognee in the live run in
`tests/cognee/README.md`. Neither mem0's fact extraction nor the content of Cognee's graph
is tested today.

### What the tests check today

`tests/conformance` runs the same checks on every backend that declares what they need. CI
runs them on in_memory, sqlite and a real mem0; Cognee needs a server that CI doesn't have.
They cover:

- isolation between two spaces for every operation, and between partitions where one is
  a prefix of the other, that differ only by case, Unicode normalization or whitespace at
  either end, or that are `*` or empty, unless the backend refuses one of them;
- every data method refusing, with a 400, a partition `validate_partition` refuses;
- a memory written to one partition and fetched by id from another returning `None`, which
  catches a backend that copies the requested partition into its results;
- paging past the page size, with each memory returned once;
- on update, a key outside the patch survives, a removed key reads back absent from get,
  list and search, removing a missing key does nothing, and a content-only or
  metadata-only update leaves the other unchanged;
- a `_memcp_` or reserved key refused on add and on update;
- scope values returned as strings, scores in range and sorted.

These checks are missing from the shared suite and planned for it:

- the incomplete mark at the list ceiling, which only the mem0 and Cognee adapters' own
  tests cover;
- the order of history entries;
- refusing an unknown scope key, and an empty or wildcard `delete_all`. Only cognee refuses
  all of these itself today; on the other backends policy's refusal is the only full one;
- a second key's add that updates an existing memory leaving its `created_by` unchanged. A
  test exists, but no bundled backend updates a memory in it;
- a store error's response absent from the `MemoryAPIError` message, which only unit tests
  cover;
- the `event` of each added item. It matters for isolation: policy skips the space check
  on an item reported as `delete`;
- scope values that differ only by case being kept apart.

The suite checks that a backend declares its retrieval kind, but not that this
declaration, or the one about extracting facts, is true. That is left to the backend's
own tests.

A test is skipped when the backend doesn't declare an operation the test needs, when
`validate_partition` refuses one of the test's partitions, or when no server is configured
for mem0 or Cognee. No other test may be. `tests/tools/test_capability_card.py` compares
each bundled backend's card with the registered tools. A test with two spaces for each
native tool is planned.

## Policy beyond spaces

- **Scope:** one function validates every scope before any backend call: allowed keys,
  value types and lengths, key count, `agent_id` normalization. It refuses `user_id`,
  nested filters, and empty, null or wildcard values. `agent_id` is normalized first; any
  other value with whitespace at either end, or a `run_id` with whitespace inside it, is
  refused (mem0 trims the ends and refuses inner whitespace).
- **Metadata:** a flat map of keys to strings, numbers, booleans or lists of strings. On
  update, `metadata` is a patch: a key with a value is set, a key set to `null` is removed,
  and keys left out are kept; a client never sees `null`. Policy refuses, with a
  `validation_error` naming the key, a `null` value outside an update's patch, a nested
  object, a list holding anything but strings, a number that isn't finite, a key under the
  prefix `_memcp_`, and a key in the reserved set (`backends/base.py`), the same on every
  backend.
  `update_memory`'s `content` is optional. An update must give `content`, a non-empty
  `metadata`, or both; otherwise it gets `validation_error`. `_memcp_` keys are removed
  from output.
- **Limits:** page sizes, result counts and import sizes outside their ranges are refused,
  and so is metadata past 16 KiB as JSON or with a key past 64 characters, except that an
  update that doesn't grow the metadata, or only removes keys, is accepted.
- **Errors:** policy raises `PolicyError(code, message)` for a request it refuses, and turns a
  backend 404 or 410 into `not_found` on a by-id call (`get`, `update`, `delete`,
  `history`). A tool handler catches nothing: `translate_errors` returns `PolicyError` and
  `MemoryAPIError` as the error object in [reference.md](reference.md#errors). A backend
  error reaches the client as a fixed code and message; the store's response goes to the
  server log only.
- **Audit:** every memory operation is logged to the structured logger `memcp.audit`:
  operation, key name (never a token), space, memory ids or scope and count, relation,
  outcome, and for a migration its source space. Never content, a query or metadata. The
  fields are in [reference.md](reference.md#audit-log).
- **Capabilities:** a tool exists only when the backend declares the operation behind it;
  export and import need `list`, and import with `on_conflict=overwrite` also needs
  `update`.
  `memory_status` returns the capability card, which names every tool with the operation
  behind it. The limits on it are policy's own, except that an export also stops at the
  backend's list ceiling.

## Planned: several backends

- **Placement:** each space is on one backend. Writes go only there, and so do reads. A call
  that names a backend the space isn't on is refused. `policy/` decides.
- **Failure:** a backend that can't be reached, or fails, gives `timeout` or `backend_error`.
  memcp doesn't try another backend. `/health` says which backend is unhealthy, and the
  audit record names the backend used.
- **Migration:** memcp compares the two capability cards and reports what would be lost,
  pauses writes to the space, exports, imports, reads the result back, and then changes the
  placement. The source is kept, so going back is a second change of placement; writes made
  to the target in between are not merged back. A cut-off read, an incomplete duplicate
  check or a failed memory stops the switch unless the operator overrides it, and the
  receipt records the override. Repeating a migration with the same id does nothing new.

## Planned: OAuth sign-in

Keys stay. OAuth sign-in will be a second way in, for MCP clients that can't send a key, such
as ChatGPT. It will follow the
[MCP authorization specification](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization),
so that it isn't tied to one client. It will cover the MCP endpoint only; the admin API and
the dashboard will take keys.

- **Who does what:** the operator's identity provider will sign users in, register clients and
  issue tokens. memcp will tell a client which provider to use, in a metadata document that
  its 401 responses point to, and check the tokens. It will store no password and no OAuth
  token, and never pass a token on to a backend.
- **Checks on every request:** the token's signature against the provider's published keys, its
  issuer, its audience (this memcp server), its expiry and the required scope. A missing scope
  will get 403, and any other failure 401. memcp will accept only tokens it can check this
  way, which means signed ones (JWTs).
- **From a user to a space:** the operator will add an entry to the keys file with a name, the
  user's issuer and subject (`iss` and `sub`) in place of `secrets`, and one grant. An email
  address won't do, because it can change or pass to someone else. A valid token will resolve
  to its entry as a key's token does, so policy doesn't change, and `author`, the audit log
  and usage will show the entry's name. The grant alone will decide the space and the
  relation; a scope never adds to it. Every client the user signs in with will reach the same
  space.
- **A user without an entry** will get 403, and no space will be created. Removing an entry
  will shut the user out even while their token is still valid; with the keys file that takes
  a restart, as for a key.
- **Beside keys:** both arrive as bearer tokens. One that matches a key's secret is that key;
  memcp will check any other as an OAuth token.
- **Settings:** the provider's issuer address, memcp's own public address and the required
  scope. With none of them set, OAuth will be off. Startup will refuse a configuration with
  only some of them, OAuth settings without a keys file, an entry for an OAuth user while
  OAuth is off, and an entry whose issuer isn't the configured provider.
- **Without a provider,** keys will work as they do today. For OAuth, an operator will be able
  to use a hosted provider or run an open-source one beside memcp. The deployment guide will
  have a Compose example with one, and the CI test will use the same one. The provider has to
  support PKCE with S256, issue signed access tokens (JWTs) bound to one server, and offer a
  way to register clients. Its accounts need a backup of their own: an account that is created
  again can get a new subject, and then its entry has to be changed.

None of this needs several backends or the registry. When the registry comes, it will hold
the same entries.

## Planned: administration and usage

- **Admin REST API and dashboard:** the API manages the registry from
  [#112](https://github.com/Jartan-LLC/memcp/issues/112) and reads health, usage and the
  audit log. The dashboard uses only that API. Both need a key with the `manager` relation,
  which doesn't allow reading memories, and every change goes through `policy/` and is
  audited. A manager can still create a key that reads a space, and the audit log shows it.
- **Usage:** memcp counts what passes through it, by backend, space, key and operation:
  calls, errors, response time, and the number and size of memories. It never records
  content or queries. The counts are served as metrics and through the admin API; both need
  authorization, because they name spaces and keys.
- **Cost:** memcp can't see the model calls a backend makes. A backend that reports tokens or
  cost declares it, and memcp records those figures. For the others the operator can set
  prices per call or per volume, and memcp labels the result an estimate. With neither, the
  cost is reported as unknown, not as zero. No bundled backend's adapter reads such figures
  today. This tells an operator what a backend costs; it doesn't bill anyone.
- **Retention:** memcp deletes memories older than a space's limit through `list` and
  `delete`. Where a list ceiling hides memories, it reports that some may remain. A move
  gives each memory a new date, so its age limit starts again, and the loss report says so.
  A space on a backend without `list` can't have a limit. mem0 keeps the text of a deleted
  memory in its own history, which its API can't clear for one memory.

## Planned: native tools

A backend can offer MCP tools beyond the shared ones when its store can do something they
can't express, such as a graph backend answering "what's connected to project X?".

The backend declares each tool's name, argument schema, the relation it needs, a handler,
result type and version. `tools/` registers it under a name prefixed with the backend
(`mem0_…`) and refuses a name that collides with another tool. Each call goes through
`policy/`, which checks the relation, calls the handler with the authorized partition, and
applies the space check to every memory the handler returns. Other results, such as a graph
node, carry no partition to check, so there the handler's own filter is the only protection.
memcp therefore demands that a native tool reads and changes nothing outside the partition
it is given, and a conformance test with two spaces shows it for each tool. It demands
nothing else: a bug in the schema or in the quality of an answer affects only the clients
that call the tool, and is for the backend's own tests to catch.

`docs/tool-surface.json` records the shared tools, so a change to one is deliberate and
reaches the changelog. It doesn't freeze them. `docs/backend-cards/` records each bundled
backend's card and tool list in the same way, and will include its native tools.
[What 1.0 promises](../ROADMAP.md#what-10-promises) says what clients and operators can rely
on.

Planned in [#107](https://github.com/Jartan-LLC/memcp/issues/107), with the other parts of
the contract a third-party backend needs: an `open_space` hook for stores that create their
own ids for a space, a trusted bulk-delete capability with a list-and-delete fallback, and
refusing a backend that hasn't passed the conformance suite.
