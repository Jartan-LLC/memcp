# Live Cognee 1.6.6 proof runbook

Runs memcp's shared conformance suite and configured backend against a self-hosted
Cognee 1.6.6 instance with authentication enabled. memcp provisions no Cognee
containers or services; the proof uses only throwaway datasets and data created
during the run and deletes them afterward.

The full selection also runs the mem0-to-cognee round-trip pair against the
layer-supplied mem0 conformance endpoint (`tests/mem0/README.md` describes the
disposable stack). memcp provisions and tears down no mem0 service either, and the
proof must not tear down the supplied mem0 stack; the layer removes it after
verification.

## Prerequisites

- A running Cognee 1.6.6 service, reachable through `COGNEE_API_BASE`.
- A run-scoped Cognee credential supplied only through `COGNEE_API_KEY`. Never
  write the key value into a tracked file, command output, log or proof record.
- The layer-supplied mem0 conformance endpoint for the mem0 side, reachable at
  `MEM0_API_BASE=http://172.17.0.15:8000`.
- `MEM0_API_KEY` set in the shell from the fixed test key in
  `tests/mem0/docker-compose.yml` (the `ADMIN_API_KEY` value of the `mem0`
  service). Export it without printing it or writing its value into any tracked
  file.
- A memcp checkout installed with its test dependencies (`make install`).

Export all four variables in the shell that runs the proof, then confirm they are
non-empty without printing any value:

```bash
export MEM0_API_BASE=http://172.17.0.15:8000
# set MEM0_API_KEY from the fixed test key in tests/mem0/docker-compose.yml
test -n "$COGNEE_API_BASE" && test -n "$COGNEE_API_KEY" && \
  test -n "$MEM0_API_BASE" && test -n "$MEM0_API_KEY" && echo "proof env ready"
```

## Preflight

Check Cognee's health and that the credential authenticates:

```bash
curl -sS "$COGNEE_API_BASE/health"
curl -sS -H "X-Api-Key: $COGNEE_API_KEY" "$COGNEE_API_BASE/api/v1/auth/me"
```

Confirm the mem0 endpoint answers with the supplied key without printing the key:

```bash
curl -sS -o /dev/null -w '%{http_code}\n' \
  -H "X-API-Key: $MEM0_API_KEY" "$MEM0_API_BASE/openapi.json"
```

Record the proof start time in UTC and the aggregate count of datasets before the
run. This count is the only pre-existing metadata read; the proof never lists,
prints or reads pre-existing dataset names, memories or contents:

```bash
export PROOF_STARTED_UTC="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
python3 - <<'PY'
import json, os, urllib.request

base = os.environ["COGNEE_API_BASE"].rstrip("/")
key = os.environ["COGNEE_API_KEY"]
request = urllib.request.Request(f"{base}/api/v1/datasets", headers={"X-Api-Key": key})
with urllib.request.urlopen(request, timeout=30) as response:
    datasets = json.loads(response.read())
print("proof_started_utc=" + os.environ["PROOF_STARTED_UTC"])
print("total_datasets_before=" + str(len(datasets)))
PY
```

Record `total_datasets_before`.

## Run the live conformance proof

Per the OQ-01 ruling (2026-12-23T23:22:33Z), run the full Cognee selection with
all four variables exported explicitly. Do not use `-k 'cognee and not mem0'` and
do not unset any mem0 variable: both `mem0-to-cognee` and `cognee-to-mem0` are
part of the proof.

```bash
pytest tests/conformance -q -k 'cognee' -rs
```

This selection exercises all 7 Cognee round-trip pairs:

- `in_memory-to-cognee`
- `sqlite-to-cognee`
- `mem0-to-cognee`
- `cognee-to-in_memory`
- `cognee-to-sqlite`
- `cognee-to-mem0`
- `cognee-to-cognee`

Expected result on Cognee 1.6.6:

- Zero failures and zero environment skips.
- Skips only for capability-gated tests of optional capabilities the Cognee
  adapter honestly does not declare (`update`, `history`, `entities` while
  `capabilities()` is `{"list"}`).
- Required conformance tests, declared `list` tests and all 7 Cognee round-trip
  pairs pass.
- If `COGNEE_API_BASE` or `COGNEE_API_KEY` is unset, Cognee cases skip cleanly.
  If both are set but the instance is unreachable or rejects the credential, the
  cases fail rather than skip; that is a proof failure, not an environment skip.
- If a pair cannot run, record that honestly in `docs/cognee-proof.md`; never
  claim an unrun pair passed.

## Confirm the configured backend reports healthy

With the same `COGNEE_API_BASE` and `COGNEE_API_KEY` exported, start memcp on a
loopback port:

```bash
MEMCP_BACKEND=cognee MEMCP_HOST=127.0.0.1 MEMCP_PORT=18080 python -m memcp
```

In another terminal, check `/health`:

```bash
curl -sS http://127.0.0.1:18080/health
```

Expected: HTTP 200 with JSON containing `"status": "healthy"` and
`"backend": "cognee"` (plus a numeric `latency_ms`). Stop memcp with Ctrl-C.

## Cleanup and pre-existing data check

After the conformance run and health check, count datasets again and identify any
dataset created at or after `PROOF_STARTED_UTC`. Compute the pre-existing count as
the total count minus the proof-created count, so no pre-existing dataset names or
memory data enter the record:

```bash
python3 - <<'PY'
import datetime, json, os, urllib.request

base = os.environ["COGNEE_API_BASE"].rstrip("/")
key = os.environ["COGNEE_API_KEY"]
start = datetime.datetime.fromisoformat(
    os.environ["PROOF_STARTED_UTC"].replace("Z", "+00:00")
)
request = urllib.request.Request(f"{base}/api/v1/datasets", headers={"X-Api-Key": key})
with urllib.request.urlopen(request, timeout=30) as response:
    datasets = json.loads(response.read())

def created_at(dataset):
    raw = dataset.get("createdAt")
    if not isinstance(raw, str):
        return None
    parsed = datetime.datetime.fromisoformat(raw.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=datetime.timezone.utc)

proof_created = [
    dataset
    for dataset in datasets
    if dataset.get("id")
    and (timestamp := created_at(dataset)) is not None
    and timestamp >= start
]
total = len(datasets)
print("total_datasets_after=" + str(total))
print("proof_created=" + str(len(proof_created)))
print("pre_existing=" + str(total - len(proof_created)))
for dataset in proof_created:
    print("proof_created_id=" + str(dataset["id"]))
PY
```

Fixture teardown normally deletes each throwaway dataset as its memories are
removed, so `proof_created` is 0. If any proof-created datasets remain, delete
only the printed `proof_created_id` values through Cognee's dataset delete
endpoint, then rerun the count above and confirm `proof_created=0` and
`pre_existing` equals `total_datasets_before`:

```bash
curl -sS -X DELETE -H "X-Api-Key: $COGNEE_API_KEY" \
  "$COGNEE_API_BASE/api/v1/datasets/<proof_created_id>"
```

Record the final counts in `docs/cognee-proof.md`: the proof shows
`proof_created=0` after cleanup and `pre_existing` unchanged from
`total_datasets_before`.

## Clean-run check without Cognee and mem0 variables

The proof must not require a live Cognee or mem0 service for `make check`.
Confirm the gate from a shell with all four proof variables unset:

```bash
env -u COGNEE_API_BASE -u COGNEE_API_KEY -u MEM0_API_BASE -u MEM0_API_KEY make check
```

Expected: exit 0, with Cognee conformance cases skipped cleanly and no other
backend affected.

## Credentials

`COGNEE_API_KEY` is a run-scoped credential supplied by the environment and is
revoked after verification. `MEM0_API_KEY` is the disposable stack's fixed test
key from `tests/mem0/docker-compose.yml` and belongs only in the proof shell. Never
commit or record either key value in `docs/cognee-proof.md` or any tracked file.
