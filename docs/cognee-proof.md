# Cognee 1.6.6 live conformance proof and protocol-friction record

Proof date: 2026-12-23 (UTC). Live service: self-hosted Cognee 1.6.6 with
authentication enabled, reached through `COGNEE_API_BASE` with a run-scoped
credential supplied only through `COGNEE_API_KEY`. The key value is not recorded
here or in any tracked file and is revoked after verification. memcp provisioned
no Cognee containers or services.

## Live conformance result

Run from the proof worktree using the runbook in `tests/cognee/README.md`:

```bash
env -u MEM0_API_BASE -u MEM0_API_KEY \
  pytest tests/conformance -q -k 'cognee and not mem0' -rs
```

Result: 54 passed, 22 skipped, 230 deselected, 0 failed, exit 0, in
6231.10 seconds. No Cognee case skipped for environment reasons. All 22 skips
were capability-gated skips (`tests/conformance/test_optional.py:26: not declared
in capabilities()`) for optional capabilities the adapter honestly does not
declare: `update`, `history` and `entities`. Required conformance tests, declared
`list` tests and every round-trip pair involving Cognee over the test backends
(including cognee-to-cognee) passed.

The Cognee service reported HTTP 200 with
`{"status":"ready","health":"healthy","version":"1.6.6"}` on
`GET $COGNEE_API_BASE/health`.

## Configured backend health

With `MEMCP_BACKEND=cognee`, `MEMCP_HOST=127.0.0.1`, `MEMCP_PORT=18080` and the
same Cognee environment variables, a live memcp server answered
`GET http://127.0.0.1:18080/health` with HTTP 200:

```json
{"status":"healthy","backend":"cognee","latency_ms":154.0}
```

The server was stopped cleanly after the check.

## Throwaway cleanup and pre-existing data

The proof used only the conformance fixtures' unique throwaway tenant ids
(`conf_<uuid>` and `conf_other_<uuid>`) and recorded proof start
`2026-12-23T20:07:19Z`. Dataset counts were read as aggregate metadata only:

| Check | Value |
|-------|-------|
| Total datasets before proof | 48 |
| Total datasets after proof and fixture teardown | 48 |
| Proof-created datasets remaining (created at or after proof start) | 0 |
| Pre-existing datasets (`48 - 0`) | 48 |

Fixture teardown deleted every throwaway dataset through the adapter's delete
path as its memories were removed, so no separate cleanup deletion was needed.
No pre-existing dataset name, memory or content was listed, read, printed or
recorded; no pre-existing dataset or memory was modified or deleted.

## Protocol-friction record

No `MemoryBackend` protocol friction required a breaking revision. The live
conformance run passed on Cognee 1.6.6 with the contract and adapter as delivered
by CAP-001 and CAP-002, so the one allowed breaking revision was not used.

No conformance assertion was weakened, deleted, bypassed or newly skipped for
Cognee. Skips remain limited to capability-gated tests for optional capabilities
the adapter does not declare, and the 12-tool MCP surface, keys, grants and
policy semantics are unchanged. Operator-facing limitations remain in
`docs/reference.md#Known limitations`; the proof surfaced no additional limitation
beyond those documented there.
