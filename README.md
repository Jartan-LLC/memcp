# memcp

[![PyPI](https://img.shields.io/pypi/v/memcp-server)](https://pypi.org/project/memcp-server/)
[![CI](https://github.com/Jartan-LLC/memcp/actions/workflows/ci.yml/badge.svg)](https://github.com/Jartan-LLC/memcp/actions/workflows/ci.yml)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/Jartan-LLC/memcp/badge)](https://scorecard.dev/viewer/?uri=github.com/Jartan-LLC/memcp)
[![License](https://img.shields.io/badge/license-AGPL--3.0-blue)](https://github.com/Jartan-LLC/memcp/blob/main/LICENSE)

A provider-neutral, multi-tenant gateway for memory backends. AI clients connect
over MCP (streamable HTTP) and get persistent long-term memory from the backend you
choose. memcp handles keys, access, isolation and auditing; the backend keeps its own
way of storing and searching.

## Quickstart

Start memcp on `127.0.0.1:8080` with the `sqlite` backend, using Docker or pip. For
search by meaning and fact extraction, [use mem0](https://github.com/Jartan-LLC/memcp/blob/main/docs/deployment.md#use-mem0) instead.

### With Docker

Needs Docker. The command names your key and its space after your login, `$USER`. A key
name holds only letters, digits, `_`, `.` and `-`: if your login has anything else, or
`USER` is unset, replace `$USER` with such a name.

```bash
mkdir memcp && cd memcp &&
  curl -fsSLO https://raw.githubusercontent.com/Jartan-LLC/memcp/main/docker-compose.yml &&
  curl -fsSL -o .env https://raw.githubusercontent.com/Jartan-LLC/memcp/main/.env.example &&
  chmod 600 .env &&
  TOKEN=$(openssl rand -hex 32) && echo "$TOKEN" &&
  printf '[[keys]]\nname = "%s"\nsecrets = ["sha256:%s"]\ngrants = [{ space = "%s", relation = "writer" }]\n' \
    "$USER" "$(printf %s "$TOKEN" | sha256sum | cut -d' ' -f1)" "$USER" > keys.toml
```

Keep the token that printed; `keys.toml` holds only its hash (on macOS, use
`shasum -a 256` in place of `sha256sum`). Then start it:

```bash
docker compose up -d --wait
```

### With pip

Needs Python 3.12 or later.

```bash
pip install memcp-server
MEMCP_BACKEND=sqlite MEMCP_SQLITE_PATH="$HOME/.memcp/memcp.sqlite3" MEMCP_HOST=127.0.0.1 memcp
```

Where the system Python refuses `pip install` (an "externally managed" environment),
use `pipx install memcp-server`. With no `MEMCP_KEYS_FILE`, memcp serves one key on
loopback and clients connect without a token.

## Connect from Claude Code

With the token you generated:

```bash
claude mcp add --scope user --transport http memcp http://localhost:8080/mcp \
  --header "Authorization: Bearer YOUR_TOKEN"
```

Behind a reverse proxy, the URL is `https://<your-host>/mcp`. A server started with
`memcp` on loopback and no `MEMCP_KEYS_FILE` takes no `--header`.

## Try it

Ask Claude to remember something:

> "Remember that I prefer Python 3.12 and use ruff for linting."

In a new conversation, ask:

> "What linter do I use?"

Claude searches memory automatically and uses the stored context. On the quickstart's
`sqlite` backend this works because `linter` and `linting` share a stem — matching is
lexical, so a question phrased in words that do not appear in the memory will not
find it. The `mem0` and `cognee` backends match on meaning.

## What it does

- Durable, keyless local storage (`sqlite`), or `mem0` or `cognee` for semantic search (`cognee` isn't in v0.2.0; it comes with the next release)
- Add, search, get, list, update and delete memories over MCP
- Only the tools the backend supports are offered, and `memory_status` tells a client which backend it has and what that backend can do
- Flat scope-based filtering (`agent_id`, `run_id`)
- Bearer-token keys, each read-only or read-write on one space, stored as hashes
- Stateless HTTP transport — safe behind reverse proxies

## Documentation

| Document | What it covers |
|---|---|
| [deployment.md](https://github.com/Jartan-LLC/memcp/blob/main/docs/deployment.md) | Running memcp with Docker Compose — backends, keys, reverse proxies, and running the server without Docker |
| [reference.md](https://github.com/Jartan-LLC/memcp/blob/main/docs/reference.md) | Environment variables, the MCP tools, and known limitations per backend |
| [architecture.md](https://github.com/Jartan-LLC/memcp/blob/main/docs/architecture.md) | How memcp is divided into packages, how it keeps spaces apart, and what a backend must guarantee |
| [ROADMAP.md](https://github.com/Jartan-LLC/memcp/blob/main/ROADMAP.md) | What comes next, and what 1.0 will promise |
| [CONTRIBUTING.md](https://github.com/Jartan-LLC/memcp/blob/main/CONTRIBUTING.md) | Working on memcp itself — setup and the check loop |
| [tests/mem0/README.md](https://github.com/Jartan-LLC/memcp/blob/main/tests/mem0/README.md) | Running the conformance suite against a real mem0 |
| [CHANGELOG.md](https://github.com/Jartan-LLC/memcp/blob/main/CHANGELOG.md) | What changed, per release |

## Status

v0.2.0 — suitable for development and early adoption. Tools, settings and stored data may
change before 1.0.

Today one deployment serves one backend. Planned before 1.0: tools specific to a backend,
several backends behind one server, moving a space between backends safely, an admin API
and dashboard, usage and cost metrics, adapters installed as separate packages, and OAuth
sign-in for clients that can't send a key, such as ChatGPT. See the
[roadmap](https://github.com/Jartan-LLC/memcp/blob/main/ROADMAP.md).

## License

AGPL-3.0 — see [LICENSE](https://github.com/Jartan-LLC/memcp/blob/main/LICENSE).
