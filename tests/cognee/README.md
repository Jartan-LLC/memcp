# Live Cognee 1.6.6 proof runbook

Runs memcp's shared conformance suite and configured backend against a self-hosted
Cognee 1.6.6 instance with authentication enabled. memcp provisions no Cognee
containers or services; the proof uses only throwaway datasets and data created
during the run and deletes them afterward.

## Prerequisites

- A running Cognee 1.6.6 service, reachable through `COGNEE_API_BASE`.
- A run-scoped Cognee credential supplied only through `COGNEE_API_KEY`. Never
  write the key value into a tracked file, command output, log or proof record.
- A memcp checkout installed with its test dependencies (`make install`).

Export `COGNEE_API_BASE` and `COGNEE_API_KEY` in the shell that runs the proof,
then confirm both are non-empty without printing the key:

```bash
test -n "$COGNEE_API_BASE" && test -n "$COGNEE_API_KEY" && echo "cognee env ready"
```

## Preflight

Check Cognee's health and that the credential authenticates:

```bash
curl -sS "$COGNEE_API_BASE/health"
curl -sS -H "X-Api-Key: $COGNEE_API_KEY" "$COGNEE_API_BASE/api/v1/auth/me"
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

Select every Cognee backend and round-trip case without requiring a mem0 service.
The `-k 'cognee and not mem0'` selection excludes the mem0-to-cognee pairs because
this proof does not stand up the mem0 stack, so no environment skip occurs for a
side that is outside the proof.

```bash
env -u MEM0_API_BASE -u MEM0_API_KEY \
  pytest tests/conformance -q -k 'cognee and not mem0' -rs
```

Expected result on Cognee 1.6.6:

- Zero failures and zero environment skips.
- Skips only for capability-gated tests of optional capabilities the Cognee
  adapter honestly does not declare (`update`, `history`, `entities` while
  `capabilities()` is `{"list"}`).
- Required conformance tests, declared `list` tests and all round-trip pairs
  involving Cognee (including cognee-to-cognee) pass.
- If `COGNEE_API_BASE` or `COGNEE_API_KEY` is unset, Cognee cases skip cleanly.
  If both are set but the instance is unreachable or rejects the credential, the
  cases fail rather than skip; that is a proof failure, not an environment skip.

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

## Clean-run check without Cognee variables

The proof must not require a live Cognee service for `make check`. Confirm the
gate from a shell with the Cognee variables unset:

```bash
env -u COGNEE_API_BASE -u COGNEE_API_KEY make check
```

Expected: exit 0, with Cognee conformance cases skipped cleanly and no other
backend affected.

## Credentials

`COGNEE_API_KEY` is a run-scoped credential supplied by the environment and is
revoked after verification. Never pass it as a literal in commands, commit it, or
record it in `docs/cognee-proof.md` or any tracked file.
