# Cognee 1.6.6 live conformance proof and protocol-friction record

Current proof date: 2026-12-24 (UTC). Live service: self-hosted Cognee 1.6.6 with
authentication enabled, reached through `COGNEE_API_BASE` with a run-scoped
credential supplied only through `COGNEE_API_KEY`. The key value is not recorded
here or in any tracked file and is revoked after verification. memcp provisioned
no Cognee containers or services.

## Post-OQ-01 rerun with all 7 Cognee pairs

Per the OQ-01 ruling (2026-12-23T23:22:33Z), the proof reran the full Cognee
selection against Cognee 1.6.6 with the layer-supplied running mem0 conformance
endpoint supplied explicitly through `MEM0_API_BASE=http://172.17.0.15:8000` and
`MEM0_API_KEY` set from the disposable stack's fixed test key in
`tests/mem0/docker-compose.yml` (key value not recorded here or in any tracked
file). memcp provisioned or tore down no containers or services and did not tear
down the supplied mem0 stack.

Proof started `2026-12-24T01:27:22Z` and ran the exact selection from
`tests/cognee/README.md` with all four variables exported:

```bash
pytest tests/conformance -q -k 'cognee' -rs
```

Result: 56 passed, 22 skipped, 228 deselected, 0 failed, exit 0, in 8166.11
seconds. No Cognee case skipped for environment reasons. All 22 skips were
capability-gated skips (`tests/conformance/test_optional.py:26: not declared in
capabilities()`): 13 `update`, 5 `history` and 4 `entities` cases for optional
capabilities the adapter honestly does not declare.

All 7 Cognee round-trip pairs were selected, ran, and passed:

| Pair | Outcome |
|------|---------|
| `in_memory-to-cognee` | passed |
| `sqlite-to-cognee` | passed |
| `mem0-to-cognee` | passed |
| `cognee-to-in_memory` | passed |
| `cognee-to-sqlite` | passed |
| `cognee-to-mem0` | passed |
| `cognee-to-cognee` | passed |

No unrun pair is reported as passed.

The Cognee service reported HTTP 200 with
`{"status":"ready","health":"healthy","version":"1.6.6"}` on
`GET $COGNEE_API_BASE/health`, the credential authenticated on
`GET $COGNEE_API_BASE/api/v1/auth/me`, and the mem0 endpoint answered HTTP 200 on
`GET $MEM0_API_BASE/openapi.json` with the supplied key.

## Configured backend health

With `MEMCP_BACKEND=cognee`, `MEMCP_HOST=127.0.0.1`, `MEMCP_PORT=18080` and the
same Cognee environment variables, a live memcp server answered
`GET http://127.0.0.1:18080/health` with HTTP 200:

```json
{"status":"healthy","backend":"cognee","latency_ms":271.2}
```

The server was stopped cleanly after the check.

## Throwaway cleanup and pre-existing data

The proof used only the conformance fixtures' unique throwaway tenant ids
(`conf_<uuid>` and `conf_other_<uuid>`) and recorded proof start
`2026-12-24T01:27:22Z`. Dataset counts were read as aggregate metadata only:

| Check | Value |
|-------|-------|
| Total datasets before proof | 50 |
| Total datasets after proof and fixture teardown | 50 |
| Proof-created datasets remaining (created at or after proof start) | 0 |
| Pre-existing datasets (`50 - 0`) | 50 |

Fixture teardown deleted every throwaway dataset through the adapter's delete
path as its memories were removed, so no separate cleanup deletion was needed.
No pre-existing dataset name, memory or content was listed, read, printed or
recorded; no pre-existing dataset or memory was modified or deleted.

## Protocol-friction record

No `MemoryBackend` protocol friction required a breaking revision. The full live
conformance run passed on Cognee 1.6.6 with the contract and adapter as delivered
by CAP-001 and CAP-002, so the one allowed breaking revision was not used.

No conformance assertion was weakened, deleted, bypassed or newly skipped for
Cognee. Skips remain limited to capability-gated tests for optional capabilities
the adapter does not declare, and the 12-tool MCP surface, keys, grants and
policy semantics are unchanged. Operator-facing limitations remain in
`docs/reference.md#Known limitations`; the proof surfaced no additional limitation
beyond those documented there.

## Earlier pre-OQ-01 run (superseded)

Before the OQ-01 ruling, the proof ran on 2026-12-23 without a mem0 endpoint and
used a narrower selection that excluded both mem0 pairs:

```bash
env -u MEM0_API_BASE -u MEM0_API_KEY \
  pytest tests/conformance -q -k 'cognee and not mem0' -rs
```

Result: 54 passed, 22 skipped, 230 deselected, 0 failed, exit 0, in 6231.10
seconds. That run exercised the 5 Cognee pairs that do not involve mem0
(`in_memory-to-cognee`, `sqlite-to-cognee`, `cognee-to-in_memory`,
`cognee-to-sqlite`, `cognee-to-cognee`); `mem0-to-cognee` and `cognee-to-mem0`
were excluded from that selection and were not run until the post-OQ-01 rerun
above. Its recorded proof start was `2026-12-23T20:07:19Z`, with 48 datasets
before and after, 0 proof-created datasets remaining, and 48 pre-existing
datasets. Its configured `/health` check answered HTTP 200 with
`{"status":"healthy","backend":"cognee","latency_ms":154.0}`. The same
protocol-friction conclusion applied: no breaking revision and no weakened
assertion.
