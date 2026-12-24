"""CogneeBackend optional-capability tests without a live Cognee service.

Covers list paging, scope filtering, cursor and incomplete-ceiling signaling,
export/import/migration against test backends, capability/status declarations and
undeclared optional operations refusing with NotImplementedError.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import AsyncIterator, Mapping
from typing import Any
from urllib.parse import parse_qsl

import httpx
import pytest
import respx

from memcp.backends.capabilities import ALL_CAPABILITIES
from memcp.backends.cognee import CogneeBackend
from memcp.backends.cognee.adapter import _dataset_name
from memcp.backends.in_memory import InMemoryBackend
from memcp.config import Config
from memcp.policy import Policy
from memcp.policy.transfer import export_payload, import_payload, migrate
from memcp.tools import register_tools
from memcp.types import MemoryAPIError, PolicyError, System, scope_as_text

BASE = "https://cognee.test/cognee-api"
KEY = "test-key"
PARTITION = "tenant_a"
TENANT = PARTITION
OTHER = "tenant_b"


class FakeCognee:
    """Stateful in-memory stand-in for the Cognee endpoints the adapter calls."""

    def __init__(self) -> None:
        self.datasets: dict[str, dict[str, str]] = {}
        self.items: dict[str, list[dict[str, Any]]] = {}
        self.raw: dict[str, str] = {}
        self.requests: list[tuple[str, str]] = []
        self._next_dataset = 1
        self._next_data = 1
        self._ticks = 0

    def install(self) -> None:
        respx.route().mock(side_effect=self._handle)

    def _ensure_dataset(self, name: str) -> str:
        for dataset_id, dataset in self.datasets.items():
            if dataset["name"] == name:
                return dataset_id
        dataset_id = f"ds-{self._next_dataset}"
        self._next_dataset += 1
        self.datasets[dataset_id] = {"id": dataset_id, "name": name}
        self.items[dataset_id] = []
        return dataset_id

    def _store(
        self,
        dataset_id: str,
        content: str,
        external: dict[str, Any],
        *,
        created_at: str | None = None,
    ) -> dict[str, Any]:
        self._ticks += 1
        data_id = f"data-{self._next_data}"
        self._next_data += 1
        created = created_at or f"2026-01-01T00:00:{self._ticks:02d}"
        dto = {
            "id": data_id,
            "createdAt": created,
            "updatedAt": created,
            "externalMetadata": external,
            "contentHash": hashlib.md5(content.encode("utf-8")).hexdigest(),
        }
        self.items[dataset_id].append(dto)
        self.raw[data_id] = content
        return dto

    def seed(
        self,
        partition: str,
        scope: Mapping[str, Any] | None,
        entries: list[Mapping[str, Any]],
    ) -> list[str]:
        stored_scope = scope_as_text(dict(scope or {}))
        dataset_id = self._ensure_dataset(_dataset_name(partition, stored_scope))
        ids: list[str] = []
        for entry in entries:
            dto = self._store(
                dataset_id,
                str(entry["content"]),
                {
                    "partition": partition,
                    "scope": stored_scope,
                    "metadata": dict(entry.get("metadata") or {}),
                    "system": dict(entry.get("system") or {}),
                },
                created_at=entry.get("created_at"),
            )
            ids.append(dto["id"])
        return ids

    def _handle(self, request: httpx.Request) -> httpx.Response:
        method = request.method
        path = request.url.path
        prefix = "/cognee-api"
        if path.startswith(prefix):
            path = path[len(prefix) :]
        segments = [part for part in path.split("/") if part]
        self.requests.append((method, path))

        if method == "GET" and segments == ["api", "v1", "datasets"]:
            return httpx.Response(200, json=list(self.datasets.values()))
        if (
            method == "GET"
            and len(segments) == 5
            and segments[:3] == ["api", "v1", "datasets"]
            and segments[4] == "data"
        ):
            dataset_id = segments[3]
            if dataset_id not in self.items:
                return httpx.Response(404, json={"detail": "not found"})
            items = list(self.items[dataset_id])
            content_hash = request.url.params.get("content_hash")
            if content_hash:
                items = [item for item in items if item.get("contentHash") == content_hash]
            limit = int(request.url.params.get("limit", "1000"))
            offset = int(request.url.params.get("offset", "0"))
            return httpx.Response(200, json=items[offset : offset + limit])
        if (
            method == "GET"
            and len(segments) == 7
            and segments[:3] == ["api", "v1", "datasets"]
            and segments[4] == "data"
            and segments[6] == "raw"
        ):
            data_id = segments[5]
            if data_id not in self.raw:
                return httpx.Response(404, text="missing")
            return httpx.Response(200, text=self.raw[data_id])
        if method == "POST" and segments == ["api", "v1", "add"]:
            form = dict(parse_qsl(request.content.decode()))
            dataset_id = self._ensure_dataset(form["datasetName"])
            external_raw = json.loads(form.get("external_metadata") or "[{}]")
            external = external_raw[0] if isinstance(external_raw, list) and external_raw else {}
            dto = self._store(dataset_id, form["raw_data"], dict(external))
            return httpx.Response(200, json={"data_ids": [dto["id"]], "dataset_id": dataset_id})
        if method == "POST" and segments == ["api", "v1", "cognify"]:
            body = json.loads(request.content.decode())
            result: dict[str, dict[str, str]] = {}
            for name in body.get("datasets", []):
                dataset_id = self._ensure_dataset(str(name))
                result[dataset_id] = {"status": "PipelineRunCompleted"}
            return httpx.Response(200, json=result)
        if (
            method == "DELETE"
            and len(segments) == 6
            and segments[:3] == ["api", "v1", "datasets"]
            and segments[4] == "data"
        ):
            dataset_id, data_id = segments[3], segments[5]
            items = self.items.get(dataset_id, [])
            remaining = [item for item in items if item["id"] != data_id]
            if len(remaining) == len(items):
                return httpx.Response(200, json={"status": "not_found"})
            self.items[dataset_id] = remaining
            self.raw.pop(data_id, None)
            return httpx.Response(200, json={"status": "success"})
        if method == "DELETE" and len(segments) == 4 and segments[:3] == ["api", "v1", "datasets"]:
            dataset_id = segments[3]
            if dataset_id not in self.datasets:
                return httpx.Response(404, text="missing")
            self.datasets.pop(dataset_id, None)
            self.items.pop(dataset_id, None)
            return httpx.Response(200, json={})
        return httpx.Response(404, text=f"unhandled {method} {path}")


class FakeMCP:
    """Minimal MCP server stand-in for tool registration and calls."""

    def __init__(self) -> None:
        self._tools: dict[str, Any] = {}

    def tool(self, **kwargs: Any) -> Any:
        def decorator(fn: Any) -> Any:
            self._tools[fn.__name__] = fn
            return fn

        return decorator

    async def call(self, name: str, **kwargs: Any) -> Any:
        return await self._tools[name](**kwargs)

    @property
    def tool_names(self) -> set[str]:
        return set(self._tools)


@pytest.fixture
async def cognee() -> AsyncIterator[tuple[CogneeBackend, FakeCognee]]:
    backend = CogneeBackend(BASE, KEY)
    yield backend, FakeCognee()
    await backend.close()


def _cognee_config() -> Config:
    return Config.model_construct(memcp_backend="cognee", host="127.0.0.1")


async def _call_optional(backend: CogneeBackend, capability: str) -> object:
    if capability == "update":
        return await backend.update(PARTITION, "missing-id", "new content")
    if capability == "list":
        return await backend.list_memories(PARTITION)
    if capability == "history":
        return await backend.history(PARTITION, "missing-id")
    if capability == "entities":
        return await backend.entities(PARTITION)
    raise AssertionError(f"no caller for {capability}")


# ---------------------------------------------------------------------------
# capability declarations, memory_status and tool registration
# ---------------------------------------------------------------------------


async def test_declares_list_semantic_extraction_and_ceiling(cognee):
    backend, _ = cognee
    assert backend.capabilities() == {"list", "entities"}
    assert backend.retrieval == "semantic"
    assert backend.extracts_facts is False
    assert backend.list_ceiling is not None
    assert backend.list_ceiling > 0


@respx.mock
async def test_undeclared_optional_operations_raise_before_http(cognee):
    backend, fake = cognee
    fake.install()
    for capability in ("update", "history"):
        assert capability not in backend.capabilities()
        with pytest.raises(NotImplementedError):
            await _call_optional(backend, capability)
    assert fake.requests == []


@respx.mock
@pytest.mark.parametrize("capability", sorted(ALL_CAPABILITIES))
async def test_every_undeclared_optional_capability_raises_not_implemented(
    cognee, capability: str
):
    backend, fake = cognee
    fake.install()
    if capability in backend.capabilities():
        pytest.skip(f"{capability} is declared and served")
    with pytest.raises(NotImplementedError):
        await _call_optional(backend, capability)
    assert fake.requests == []


async def test_memory_status_and_tools_match_declarations(cognee):
    backend, _ = cognee
    mcp = FakeMCP()
    register_tools(mcp, Policy(backend), _cognee_config())
    status = await mcp.call("memory_status")
    assert status["backend"] == "cognee"
    assert status["retrieval"] == "semantic"
    assert status["extracts_facts"] is False
    assert status["list_ceiling"] == backend.list_ceiling
    assert set(status["capabilities"]) == {"get_memory", "list_memories", "memory_entities"}
    assert set(status["capabilities"]) <= mcp.tool_names
    assert {
        "list_memories",
        "export_memories",
        "import_memories",
        "memory_entities",
    } <= mcp.tool_names
    assert not ({"update_memory", "memory_history"} & mcp.tool_names)


@respx.mock
async def test_import_overwrite_refused_without_update_capability(cognee):
    backend, fake = cognee
    fake.install()
    policy = Policy(backend)
    with pytest.raises(PolicyError) as refused:
        await policy.import_memories([{"content": "x"}], on_conflict="overwrite")
    assert refused.value.code == "not_supported"
    assert fake.requests == []


# ---------------------------------------------------------------------------
# list paging, scope filtering and ceiling signaling
# ---------------------------------------------------------------------------


@respx.mock
async def test_list_returns_stored_fields_and_isolates_partitions(cognee):
    backend, fake = cognee
    fake.install()
    scope = {"agent_id": "a"}
    system: System = {"space": PARTITION, "author": "writer", "created_by": "writer"}
    ids = fake.seed(
        PARTITION,
        scope,
        [
            {
                "content": "first",
                "metadata": {"k": "v"},
                "system": system,
                "created_at": "2026-01-01T00:00:00",
            },
            {"content": "second"},
        ],
    )
    fake.seed("partition-other", scope, [{"content": "elsewhere"}])
    fake.seed(f" {PARTITION}", scope, [{"content": "near variant"}])

    result = await backend.list_memories(PARTITION)

    assert result.incomplete is False
    assert result.next_cursor is None
    by_id = {memory.id: memory for memory in result.memories}
    assert set(by_id) == set(ids)
    first = by_id[ids[0]]
    assert (first.content, first.partition, first.scope, first.metadata, first.system) == (
        "first",
        PARTITION,
        {"agent_id": "a"},
        {"k": "v"},
        system,
    )
    assert first.created_at == "2026-01-01T00:00:00"
    assert {memory.content for memory in result.memories} == {"first", "second"}


@respx.mock
async def test_list_filters_by_scope_and_refuses_bad_scope_before_store(cognee):
    backend, fake = cognee
    fake.install()
    fake.seed(PARTITION, {"agent_id": "wanted"}, [{"content": "wanted"}])
    fake.seed(PARTITION, {"agent_id": "other"}, [{"content": "other"}])
    fake.seed(PARTITION, {"agent_id": "wanted", "run_id": 7}, [{"content": "wanted run"}])

    result = await backend.list_memories(PARTITION, scope={"agent_id": "wanted"})
    assert {memory.content for memory in result.memories} == {"wanted", "wanted run"}
    numeric = await backend.list_memories(PARTITION, scope={"run_id": "7"})
    assert [memory.content for memory in numeric.memories] == ["wanted run"]

    fake.requests.clear()
    for bad in ({"unknown": "x"}, {"AND": [{"agent_id": "a"}]}):
        with pytest.raises(ValueError):
            await backend.list_memories(PARTITION, scope=bad)
    assert fake.requests == []


@respx.mock
async def test_list_refuses_refused_partition_before_store(cognee, monkeypatch):
    backend, fake = cognee
    fake.install()

    def refuse(partition: str) -> None:
        if partition == PARTITION:
            raise ValueError("this store cannot match the partition exactly")

    monkeypatch.setattr(backend, "validate_partition", refuse)
    with pytest.raises(MemoryAPIError) as refused:
        await backend.list_memories(PARTITION)
    assert refused.value.status == 400
    assert fake.requests == []


@respx.mock
async def test_list_paginates_with_cursor_and_reaches_each_memory_once(cognee):
    backend, fake = cognee
    fake.install()
    ids = fake.seed(PARTITION, {"agent_id": "a"}, [{"content": f"entry {i}"} for i in range(5)])

    seen: list[str] = []
    cursor: str | None = None
    pages = 0
    while True:
        page = await backend.list_memories(PARTITION, limit=2, cursor=cursor)
        assert page.incomplete is False
        assert len(page.memories) <= 2
        if page.next_cursor is not None:
            assert len(page.memories) == 2
        seen.extend(memory.id for memory in page.memories)
        pages += 1
        cursor = page.next_cursor
        if cursor is None:
            break

    assert pages == 3
    assert sorted(seen) == sorted(ids)


@respx.mock
async def test_list_pages_across_scope_datasets(cognee):
    backend, fake = cognee
    fake.install()
    ids_a = fake.seed(PARTITION, {"agent_id": "a"}, [{"content": "a1"}, {"content": "a2"}])
    ids_b = fake.seed(PARTITION, {"agent_id": "b"}, [{"content": "b1"}])

    seen: list[str] = []
    cursor: str | None = None
    while True:
        page = await backend.list_memories(PARTITION, limit=1, cursor=cursor)
        assert page.incomplete is False
        seen.extend(memory.id for memory in page.memories)
        cursor = page.next_cursor
        if cursor is None:
            break
    assert sorted(seen) == sorted(ids_a + ids_b)


@respx.mock
async def test_list_refuses_unreadable_cursor_before_store(cognee):
    backend, fake = cognee
    fake.install()
    with pytest.raises(ValueError, match="Invalid cursor"):
        await backend.list_memories(PARTITION, cursor="not-a-cursor")
    assert fake.requests == []


@respx.mock
async def test_list_empty_space_returns_empty_complete_page(cognee):
    backend, fake = cognee
    fake.install()
    result = await backend.list_memories(PARTITION)
    assert (result.memories, result.next_cursor, result.incomplete) == ([], None, False)


@respx.mock
async def test_list_marks_every_page_incomplete_at_the_ceiling(cognee):
    backend, fake = cognee
    fake.install()
    fake.seed(PARTITION, {}, [{"content": f"m{i}"} for i in range(5)])
    backend.list_ceiling = 3

    first = await backend.list_memories(PARTITION, limit=2)
    assert len(first.memories) == 2
    assert first.next_cursor is not None
    assert first.incomplete is True

    second = await backend.list_memories(PARTITION, limit=2, cursor=first.next_cursor)
    assert len(second.memories) == 1
    assert second.next_cursor is None
    assert second.incomplete is True
    assert len(first.memories) + len(second.memories) == 3


@respx.mock
async def test_list_at_exact_ceiling_is_incomplete_and_below_is_complete(cognee):
    backend, fake = cognee
    fake.install()
    fake.seed(PARTITION, {}, [{"content": "m0"}, {"content": "m1"}])
    backend.list_ceiling = 3
    below = await backend.list_memories(PARTITION, limit=2)
    assert len(below.memories) == 2
    assert below.next_cursor is None
    assert below.incomplete is False

    backend.list_ceiling = 2
    exact = await backend.list_memories(PARTITION, limit=2)
    assert len(exact.memories) == 2
    assert exact.next_cursor is None
    assert exact.incomplete is True


# ---------------------------------------------------------------------------
# entities
# ---------------------------------------------------------------------------


@respx.mock
async def test_entities_counts_scope_values_and_isolates_partitions(cognee):
    backend, fake = cognee
    fake.install()
    fake.seed(PARTITION, {"agent_id": "own"}, [{"content": "own one"}, {"content": "own two"}])
    fake.seed(PARTITION, {"agent_id": "own", "run_id": "r1"}, [{"content": "own run"}])
    fake.seed("other-partition", {"agent_id": "elsewhere"}, [{"content": "other"}])

    result = await backend.entities(PARTITION)

    assert result.incomplete is False
    assert result.relationships == []
    by_id = {row["id"]: row for row in result.entities}
    assert set(by_id) == {"own", "r1"}
    assert by_id["own"]["type"] == "agent"
    assert by_id["own"]["total_memories"] == 3
    assert by_id["r1"]["type"] == "run"
    assert by_id["r1"]["total_memories"] == 1
    assert all(row["id"] != PARTITION for row in result.entities)


@respx.mock
async def test_entities_empty_space_returns_no_rows(cognee):
    backend, fake = cognee
    fake.install()
    result = await backend.entities(PARTITION)
    assert (result.entities, result.relationships, result.incomplete) == ([], [], False)


# ---------------------------------------------------------------------------
# export, import and migration against test backends
# ---------------------------------------------------------------------------


@respx.mock
async def test_export_preserves_content_scope_metadata_and_system(cognee):
    backend, fake = cognee
    fake.install()
    system: System = {"space": TENANT, "author": "writer", "created_by": "creator"}
    fake.seed(
        TENANT,
        {"agent_id": "a"},
        [
            {
                "content": "exported one",
                "metadata": {"k": "v"},
                "system": system,
                "created_at": "2026-01-01T00:00:00",
            },
            {"content": "exported two"},
        ],
    )
    fake.seed(TENANT, {"agent_id": "b"}, [{"content": "exported b"}])

    payload = await export_payload(backend, TENANT)

    assert payload.count == 3
    assert payload.truncated is False
    by_content = {entry["content"]: entry for entry in payload.memories}
    assert set(by_content) == {"exported one", "exported two", "exported b"}
    entry = by_content["exported one"]
    assert entry["scope"] == {"agent_id": "a"}
    assert entry["metadata"] == {"k": "v"}
    assert entry["author"] == "writer"
    assert entry["created_at"] == "2026-01-01T00:00:00"


@respx.mock
async def test_export_reports_cap_and_incomplete_ceiling(cognee):
    backend, fake = cognee
    fake.install()
    fake.seed(TENANT, {}, [{"content": "one"}, {"content": "two"}])

    capped = await export_payload(backend, TENANT, limit=1)
    assert (capped.count, capped.truncated) == (1, True)

    backend.list_ceiling = 1
    incomplete = await export_payload(backend, TENANT)
    assert (incomplete.count, incomplete.truncated) == (1, True)


@respx.mock
async def test_import_preserves_content_scope_metadata_and_stamp(cognee):
    backend, fake = cognee
    fake.install()

    def stamp(_index: int, _stored: System | None) -> System:
        return {"space": TENANT, "author": "importer", "created_by": "importer"}

    outcome = await import_payload(
        backend,
        TENANT,
        [
            {"content": "imported one", "scope": {"agent_id": "a"}, "metadata": {"k": "v"}},
            {"content": "imported two", "scope": {"agent_id": "b"}},
        ],
        stamp=stamp,
    )

    assert outcome.errors == []
    assert len(outcome.imported) == 2
    assert outcome.dedup_incomplete is False
    listed = await backend.list_memories(TENANT)
    by_content = {memory.content: memory for memory in listed.memories}
    assert set(by_content) == {"imported one", "imported two"}
    one = by_content["imported one"]
    assert one.partition == TENANT
    assert one.scope == {"agent_id": "a"}
    assert one.metadata == {"k": "v"}
    assert one.system == {
        "space": TENANT,
        "author": "importer",
        "created_by": "importer",
    }


@respx.mock
async def test_import_dedups_by_content_and_scope(cognee):
    backend, fake = cognee
    fake.install()
    entries = [
        {"content": "shared", "scope": {"agent_id": "a"}},
        {"content": "shared", "scope": {"agent_id": "b"}},
    ]

    first = await import_payload(backend, TENANT, entries)
    assert len(first.imported) == 2

    second = await import_payload(backend, TENANT, entries)
    assert second.imported == []
    assert len(second.skipped) == 2
    assert second.dedup_incomplete is False


@respx.mock
async def test_import_reports_incomplete_dedup_read_at_ceiling(cognee):
    backend, fake = cognee
    fake.install()
    fake.seed(TENANT, {}, [{"content": "existing"}])
    backend.list_ceiling = 1

    outcome = await import_payload(backend, TENANT, [{"content": "new entry"}])

    assert outcome.dedup_incomplete is True
    assert len(outcome.imported) == 1


@respx.mock
async def test_import_duplicate_mode_skips_dedup_read(cognee):
    backend, fake = cognee
    fake.install()
    fake.seed(TENANT, {}, [{"content": "same"}])
    backend.list_ceiling = 1

    outcome = await import_payload(
        backend, TENANT, [{"content": "different entry"}], on_conflict="duplicate"
    )

    assert outcome.dedup_incomplete is False
    assert len(outcome.imported) == 1


@respx.mock
async def test_migrate_cognee_to_in_memory_preserves_fields_and_system(cognee):
    backend, fake = cognee
    fake.install()
    source_system: System = {
        "space": TENANT,
        "author": "writer",
        "created_by": "creator",
    }
    fake.seed(
        TENANT,
        {"agent_id": "a"},
        [
            {
                "content": "migrated one",
                "metadata": {"k": "v"},
                "system": source_system,
            },
            {"content": "migrated two"},
        ],
    )
    memory = InMemoryBackend()

    report = await migrate(
        backend,
        memory,
        TENANT,
        operator="tester",
        target_partition=OTHER,
        source_name="cognee",
        target_name="memory",
    )

    assert (
        report.exported,
        report.imported,
        report.skipped,
        report.truncated,
        report.dedup_incomplete,
        report.errors,
    ) == (2, 2, 0, False, False, [])
    landed = await memory.list_memories(OTHER)
    by_content = {memory_item.content: memory_item for memory_item in landed.memories}
    assert set(by_content) == {"migrated one", "migrated two"}
    assert by_content["migrated one"].scope == {"agent_id": "a"}
    assert by_content["migrated one"].metadata == {"k": "v"}
    assert by_content["migrated one"].system == {
        "space": OTHER,
        "author": "writer",
        "created_by": "creator",
    }
    assert by_content["migrated two"].system == {"space": OTHER}
    assert (await memory.list_memories(TENANT)).memories == []


@respx.mock
async def test_migrate_in_memory_to_cognee_preserves_fields_and_system(cognee):
    backend, fake = cognee
    fake.install()
    memory = InMemoryBackend()
    source_system: System = {
        "space": TENANT,
        "author": "writer",
        "created_by": "creator",
    }
    await memory.add(
        TENANT,
        "moved to cognee",
        scope={"agent_id": "a"},
        metadata={"k": "v"},
        system=source_system,
        infer=False,
    )

    report = await migrate(
        memory,
        backend,
        TENANT,
        operator="tester",
        target_partition=OTHER,
        source_name="memory",
        target_name="cognee",
    )

    assert (report.exported, report.imported, report.skipped, report.errors) == (
        1,
        1,
        0,
        [],
    )
    listed = await backend.list_memories(OTHER)
    assert len(listed.memories) == 1
    landed = listed.memories[0]
    assert (landed.content, landed.scope, landed.metadata) == (
        "moved to cognee",
        {"agent_id": "a"},
        {"k": "v"},
    )
    assert landed.partition == OTHER
    assert landed.system == {
        "space": OTHER,
        "author": "writer",
        "created_by": "creator",
    }
    assert (await backend.list_memories(TENANT)).memories == []


@respx.mock
async def test_migrate_reports_truncated_source_and_incomplete_target_dedup(cognee):
    backend, fake = cognee
    fake.install()
    backend.list_ceiling = 1
    fake.seed(TENANT, {}, [{"content": "one"}, {"content": "two"}])
    target = InMemoryBackend()

    truncated = await migrate(
        backend,
        target,
        TENANT,
        operator="tester",
        target_partition=OTHER,
    )
    assert truncated.truncated is True
    assert truncated.exported == 1
    assert truncated.imported == 1

    fake.seed(OTHER, {}, [{"content": "already there"}])
    source = InMemoryBackend()
    await source.add(TENANT, "third", infer=False)
    dedup = await migrate(
        source,
        backend,
        TENANT,
        operator="tester",
        target_partition=OTHER,
    )
    assert dedup.truncated is False
    assert dedup.dedup_incomplete is True
    assert dedup.imported == 1
