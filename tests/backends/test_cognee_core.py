"""CogneeBackend core contract tests: adapter logic without a live Cognee service.

Uses respx to mock httpx requests. Covers dataset naming, exact partition and scope
isolation, system/metadata round-trip, truthful add events, score conversion and
sorting, ownership checks, error mapping and health.
"""

from __future__ import annotations

import hashlib
import json
import unicodedata
from collections.abc import Mapping
from typing import Any
from urllib.parse import parse_qsl

import httpx
import pytest
import respx

from memcp.backends.capabilities import ALL_CAPABILITIES
from memcp.backends.cognee import CogneeBackend
from memcp.backends.cognee.adapter import (
    _dataset_name,
    _partition_prefix,
    _relevance_score,
)
from memcp.types import MemoryAPIError, System

BASE = "https://cognee.test/cognee-api"
KEY = "test-key"
PARTITION = "partition-one"


@pytest.fixture
async def backend():
    instance = CogneeBackend(BASE, KEY)
    yield instance
    await instance.close()


def _external(
    *,
    partition: str = PARTITION,
    scope: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
    system: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "partition": partition,
        "scope": scope or {},
        "metadata": metadata or {},
        "system": dict(system or {}),
    }


def _dto(
    data_id: str,
    content: str,
    *,
    partition: str = PARTITION,
    scope: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
    system: Mapping[str, Any] | None = None,
    created_at: str = "2026-01-01T00:00:00",
    updated_at: str | None = "2026-01-01T00:00:05",
) -> dict[str, Any]:
    return {
        "id": data_id,
        "createdAt": created_at,
        "updatedAt": updated_at,
        "externalMetadata": _external(
            partition=partition, scope=scope, metadata=metadata, system=system
        ),
        "contentHash": hashlib.md5(content.encode("utf-8")).hexdigest(),
    }


def _form(request: httpx.Request) -> dict[str, str]:
    return dict(parse_qsl(request.content.decode()))


def _data_route(
    dataset_id: str,
    *,
    sample: list[dict[str, Any]],
    full: list[dict[str, Any]],
) -> None:
    """Mock dataset data: a `limit=1` sample call gets `sample`, others get `full`."""

    def response(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("limit") == "1":
            return httpx.Response(200, json=sample)
        return httpx.Response(200, json=full)

    respx.get(f"{BASE}/api/v1/datasets/{dataset_id}/data").mock(side_effect=response)


# ---------------------------------------------------------------------------
# dataset naming, declarations and scope validation
# ---------------------------------------------------------------------------


def test_dataset_name_is_deterministic_and_partition_exact():
    assert _dataset_name("a", {"agent_id": "one", "run_id": "r"}) == _dataset_name(
        "a", {"run_id": "r", "agent_id": "one"}
    )
    assert _dataset_name("a", {}) != _dataset_name(" a", {})
    composed = unicodedata.normalize("NFC", "x\u00e9")
    decomposed = unicodedata.normalize("NFD", composed)
    assert _partition_prefix(composed) != _partition_prefix(decomposed)
    assert _dataset_name("a", {"agent_id": "one"}) != _dataset_name("a", {"agent_id": "two"})
    assert _dataset_name("a", {"run_id": True}).endswith(
        hashlib.sha256(b'{"run_id":"true"}').hexdigest()
    )


def test_validate_partition_accepts_near_variants_the_hashes_keep_apart():
    backend = CogneeBackend(BASE, KEY)
    for partition in ("", "*", " a ", "a ", "\t"):
        assert backend.validate_partition(partition) is None


@pytest.mark.parametrize(
    ("distance", "score"),
    [(0.2, 0.8), (0.0, 1.0), (1.5, 0.0), (-0.2, 1.0), (None, 0.0), ("bad", 0.0)],
)
def test_relevance_score_turns_distance_into_similarity(distance: object, score: float):
    assert _relevance_score(distance) == score


async def test_declarations_and_undeclared_operations(backend: CogneeBackend):
    assert isinstance(backend.capabilities(), set)
    assert backend.capabilities() <= set(ALL_CAPABILITIES)
    assert backend.retrieval == "semantic"
    assert backend.scope_keys() == ["agent_id", "run_id"]
    with pytest.raises(NotImplementedError):
        await backend.update(PARTITION, "x", "new")
    with pytest.raises(NotImplementedError):
        await backend.history(PARTITION, "x")
    with pytest.raises(NotImplementedError):
        await backend.entities(PARTITION)


@respx.mock
async def test_add_and_search_refuse_unknown_or_nested_scope_keys(backend: CogneeBackend):
    route = respx.route().mock(return_value=httpx.Response(200, json=[]))
    with pytest.raises(ValueError):
        await backend.add(PARTITION, "content", scope={"other": "x"})
    with pytest.raises(ValueError):
        await backend.search(PARTITION, "query", scope={"AND": [{"agent_id": "a"}]})
    assert not route.called


# ---------------------------------------------------------------------------
# add
# ---------------------------------------------------------------------------


@respx.mock
async def test_add_stores_external_metadata_then_cognifies(backend: CogneeBackend):
    content = "conformance add content"
    scope = {"agent_id": "a"}
    system: System = {"space": PARTITION, "author": "writer", "created_by": "writer"}
    name = _dataset_name(PARTITION, scope)
    stored = _dto("data-1", content, scope=scope, metadata={"k": "v"}, system=system)
    listing = respx.get(f"{BASE}/api/v1/datasets").mock(return_value=httpx.Response(200, json=[]))
    added = respx.post(f"{BASE}/api/v1/add").mock(
        return_value=httpx.Response(200, json={"data_ids": ["data-1"], "dataset_id": "ds-1"})
    )
    cognified = respx.post(f"{BASE}/api/v1/cognify").mock(
        return_value=httpx.Response(200, json={"ds-1": {"status": "PipelineRunCompleted"}})
    )
    respx.get(f"{BASE}/api/v1/datasets/ds-1/data").mock(
        side_effect=lambda request: httpx.Response(
            200,
            json=[stored]
            if request.url.params.get("content_hash") == stored["contentHash"]
            else [],
        )
    )

    results = await backend.add(
        PARTITION, content, scope=scope, metadata={"k": "v"}, system=system, infer=False
    )

    assert [(r.id, r.event, r.created_at) for r in results] == [
        ("data-1", "add", "2026-01-01T00:00:00")
    ]
    assert listing.called
    request = added.calls.last.request
    assert request.headers["X-Api-Key"] == KEY
    assert request.url.path == "/cognee-api/api/v1/add"
    form = _form(request)
    assert form["datasetName"] == name
    assert form["raw_data"] == content
    assert json.loads(form["external_metadata"]) == [
        _external(partition=PARTITION, scope=scope, metadata={"k": "v"}, system=system)
    ]
    assert json.loads(cognified.calls.last.request.content) == {"datasets": [name]}


@respx.mock
async def test_add_existing_content_same_fields_reports_update_without_rewriting(
    backend: CogneeBackend,
):
    content = "already stored opening line"
    scope = {"agent_id": "a"}
    system: System = {"space": PARTITION, "author": "writer", "created_by": "writer"}
    name = _dataset_name(PARTITION, scope)
    stored = _dto(
        "data-1",
        content,
        scope=scope,
        metadata={"k": "v"},
        system=system,
        created_at="2026-01-02T00:00:00",
    )
    respx.get(f"{BASE}/api/v1/datasets").mock(
        return_value=httpx.Response(200, json=[{"id": "ds-1", "name": name}])
    )
    respx.get(f"{BASE}/api/v1/datasets/ds-1/data").mock(
        side_effect=lambda request: httpx.Response(
            200,
            json=[stored]
            if request.url.params.get("content_hash") == stored["contentHash"]
            else [],
        )
    )
    added = respx.post(f"{BASE}/api/v1/add").mock(return_value=httpx.Response(500))
    cognified = respx.post(f"{BASE}/api/v1/cognify").mock(return_value=httpx.Response(500))

    results = await backend.add(
        PARTITION, content, scope=scope, metadata={"k": "v"}, system=system, infer=False
    )

    assert [(r.id, r.event, r.created_at) for r in results] == [
        ("data-1", "update", "2026-01-02T00:00:00")
    ]
    assert not added.called
    assert not cognified.called


@respx.mock
async def test_add_existing_content_with_new_fields_replaces_row_and_keeps_creator(
    backend: CogneeBackend,
):
    content = "already stored opening line"
    scope = {"agent_id": "a"}
    name = _dataset_name(PARTITION, scope)
    old_system: System = {"space": PARTITION, "author": "first", "created_by": "first"}
    stored = _dto("data-1", content, scope=scope, metadata={"k": "old"}, system=old_system)
    requested_system: System = {"space": "ignored", "author": "second", "created_by": "second"}
    new_external = _external(
        partition=PARTITION,
        scope=scope,
        metadata={"k": "new"},
        system={"space": PARTITION, "author": "second", "created_by": "first"},
    )
    refreshed = _dto(
        "data-2",
        content,
        scope=scope,
        metadata={"k": "new"},
        system={"space": PARTITION, "author": "second", "created_by": "first"},
        created_at="2026-01-03T00:00:00",
    )
    respx.get(f"{BASE}/api/v1/datasets").mock(
        return_value=httpx.Response(200, json=[{"id": "ds-1", "name": name}])
    )
    data_lookups = [[stored], [refreshed]]
    respx.get(f"{BASE}/api/v1/datasets/ds-1/data").mock(
        side_effect=lambda request: httpx.Response(
            200, json=data_lookups.pop(0) if data_lookups else []
        )
    )
    removed = respx.delete(f"{BASE}/api/v1/datasets/ds-1/data/data-1").mock(
        return_value=httpx.Response(200, json={"status": "success"})
    )
    added = respx.post(f"{BASE}/api/v1/add").mock(
        return_value=httpx.Response(200, json={"data_ids": ["data-2"], "dataset_id": "ds-1"})
    )
    respx.post(f"{BASE}/api/v1/cognify").mock(
        return_value=httpx.Response(200, json={"ds-1": {"status": "PipelineRunCompleted"}})
    )

    results = await backend.add(
        PARTITION,
        content,
        scope=scope,
        metadata={"k": "new"},
        system=requested_system,
        infer=False,
    )

    assert [(r.id, r.event, r.created_at) for r in results] == [
        ("data-2", "update", "2026-01-03T00:00:00")
    ]
    assert removed.called
    assert added.called
    form = _form(added.calls.last.request)
    assert json.loads(form["external_metadata"]) == [new_external]


@respx.mock
async def test_add_refuses_reserved_metadata_before_any_request(backend: CogneeBackend):
    route = respx.route().mock(return_value=httpx.Response(200, json=[]))
    with pytest.raises(MemoryAPIError) as refused:
        await backend.add(PARTITION, "content", metadata={"role": "x"})
    assert refused.value.status == 400
    assert "role" in refused.value.body
    assert not route.called


# ---------------------------------------------------------------------------
# search and get
# ---------------------------------------------------------------------------


@respx.mock
async def test_search_filters_scope_sorts_scores_and_rebuilds_memories(
    backend: CogneeBackend,
):
    stored_scope = {"agent_id": "a", "run_id": "r"}
    query_scope = {"agent_id": "a"}
    system: System = {"space": PARTITION, "author": "writer", "created_by": "writer"}
    name_a = _dataset_name(PARTITION, stored_scope)
    name_b = _dataset_name(PARTITION, {"agent_id": "b"})
    dto_one = _dto(
        "data-1", "full content one", scope=stored_scope, metadata={"m": "1"}, system=system
    )
    dto_two = _dto("data-2", "full content two", scope=stored_scope, metadata={"m": "2"})
    dto_three = _dto("data-3", "full content three", scope=stored_scope)
    dto_out = _dto("data-out", "other partition", partition="other")

    respx.get(f"{BASE}/api/v1/datasets").mock(
        return_value=httpx.Response(
            200,
            json=[
                {"id": "ds-a", "name": name_a},
                {"id": "ds-b", "name": name_b},
            ],
        )
    )
    _data_route("ds-a", sample=[dto_one], full=[dto_one, dto_two, dto_three, dto_out])
    _data_route("ds-b", sample=[_dto("data-b", "b", scope={"agent_id": "b"})], full=[])
    searched = respx.post(f"{BASE}/api/v1/search").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "dataset_id": "ds-a",
                    "dataset_name": name_a,
                    "search_result": [
                        {
                            "document_id": "data-2",
                            "score": 0.7,
                            "external_metadata": json.dumps(dto_two["externalMetadata"]),
                        },
                        {
                            "document_id": "data-1",
                            "score": 0.2,
                            "external_metadata": json.dumps(dto_one["externalMetadata"]),
                        },
                        {
                            "document_id": "data-1",
                            "score": 0.6,
                            "external_metadata": json.dumps(dto_one["externalMetadata"]),
                        },
                        {
                            "document_id": "data-3",
                            "score": 1.5,
                            "external_metadata": json.dumps(dto_three["externalMetadata"]),
                        },
                        {
                            "document_id": "data-out",
                            "score": 0.0,
                            "external_metadata": json.dumps(dto_out["externalMetadata"]),
                        },
                    ],
                }
            ],
        )
    )
    respx.get(f"{BASE}/api/v1/datasets/ds-a/data/data-1/raw").mock(
        return_value=httpx.Response(200, text="full content one")
    )
    respx.get(f"{BASE}/api/v1/datasets/ds-a/data/data-2/raw").mock(
        return_value=httpx.Response(200, text="full content two")
    )
    respx.get(f"{BASE}/api/v1/datasets/ds-a/data/data-3/raw").mock(
        return_value=httpx.Response(200, text="full content three")
    )

    hits = await backend.search(PARTITION, "query", scope=query_scope, limit=5)

    assert [(m.id, m.content, round(m.score or 0.0, 6)) for m in hits] == [
        ("data-1", "full content one", 0.8),
        ("data-2", "full content two", 0.3),
        ("data-3", "full content three", 0.0),
    ]
    assert hits[0].metadata == {"m": "1"}
    assert hits[0].partition == PARTITION
    assert hits[0].scope == stored_scope
    assert hits[0].system == system
    assert hits[0].created_at == "2026-01-01T00:00:00"
    scores = [m.score for m in hits if m.score is not None]
    assert all(0.0 <= s <= 1.0 for s in scores)
    assert scores == sorted(scores, reverse=True)
    body = json.loads(searched.calls.last.request.content)
    assert body == {
        "searchType": "CHUNKS",
        "datasets": [name_a],
        "query": "query",
        "topK": 5,
    }

    limited = await backend.search(PARTITION, "query", scope=query_scope, limit=2, threshold=0.25)
    assert [m.id for m in limited] == ["data-1", "data-2"]
    assert json.loads(searched.calls.last.request.content)["topK"] == 2


@respx.mock
async def test_search_skips_empty_partitions(backend: CogneeBackend):
    listing = respx.get(f"{BASE}/api/v1/datasets").mock(return_value=httpx.Response(200, json=[]))
    assert await backend.search(PARTITION, "anything") == []
    assert listing.called


@respx.mock
async def test_get_reads_dto_and_raw_content(backend: CogneeBackend):
    scope = {"agent_id": "a"}
    name = _dataset_name(PARTITION, scope)
    system = {"space": PARTITION, "author": "w"}
    dto = _dto("data-1", "stored text", scope=scope, system=system, metadata={"k": "v"})
    respx.get(f"{BASE}/api/v1/datasets").mock(
        return_value=httpx.Response(
            200,
            json=[
                {"id": "ds-1", "name": name},
                {"id": "ds-other", "name": _dataset_name("another", scope)},
            ],
        )
    )
    respx.get(f"{BASE}/api/v1/datasets/ds-1/data").mock(
        return_value=httpx.Response(200, json=[dto])
    )
    respx.get(f"{BASE}/api/v1/datasets/ds-other/data").mock(
        return_value=httpx.Response(200, json=[])
    )
    respx.get(f"{BASE}/api/v1/datasets/ds-1/data/data-1/raw").mock(
        return_value=httpx.Response(200, text="stored text")
    )

    memory = await backend.get(PARTITION, "data-1")

    assert memory is not None
    assert (memory.id, memory.content, memory.partition) == ("data-1", "stored text", PARTITION)
    assert memory.metadata == {"k": "v"}
    assert memory.system == system
    assert memory.created_at == "2026-01-01T00:00:00"
    assert await backend.get("another", "data-1") is None
    assert await backend.get("another-partition", "data-1") is None


@respx.mock
async def test_get_returning_none_when_stored_partition_differs_or_raw_is_gone(
    backend: CogneeBackend,
):
    name = _dataset_name(PARTITION, {})
    mismatched = _dto("data-1", "text", partition="elsewhere")
    respx.get(f"{BASE}/api/v1/datasets").mock(
        return_value=httpx.Response(200, json=[{"id": "ds-1", "name": name}])
    )
    respx.get(f"{BASE}/api/v1/datasets/ds-1/data").mock(
        return_value=httpx.Response(200, json=[mismatched])
    )
    raw = respx.get(f"{BASE}/api/v1/datasets/ds-1/data/data-1/raw").mock(
        return_value=httpx.Response(500)
    )
    assert await backend.get(PARTITION, "data-1") is None
    assert not raw.called


# ---------------------------------------------------------------------------
# delete and delete_all
# ---------------------------------------------------------------------------


@respx.mock
async def test_delete_removes_data_and_its_empty_dataset(backend: CogneeBackend):
    scope = {"agent_id": "a"}
    name = _dataset_name(PARTITION, scope)
    dto = _dto("data-1", "delete me", scope=scope)
    state = {"deleted": False}

    def data_response(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[] if state["deleted"] else [dto])

    respx.get(f"{BASE}/api/v1/datasets").mock(
        return_value=httpx.Response(200, json=[{"id": "ds-1", "name": name}])
    )
    respx.get(f"{BASE}/api/v1/datasets/ds-1/data").mock(side_effect=data_response)

    def delete_data(request: httpx.Request) -> httpx.Response:
        state["deleted"] = True
        return httpx.Response(200, json={"status": "success", "dataRecordFound": True})

    remove_data = respx.delete(f"{BASE}/api/v1/datasets/ds-1/data/data-1").mock(
        side_effect=delete_data
    )
    remove_dataset = respx.delete(f"{BASE}/api/v1/datasets/ds-1").mock(
        return_value=httpx.Response(200, json={})
    )

    assert await backend.delete(PARTITION, "data-1") is True
    assert remove_data.called
    assert remove_dataset.called


@respx.mock
async def test_delete_missing_or_other_partition_raises_404_without_deleting(
    backend: CogneeBackend,
):
    name = _dataset_name(PARTITION, {})
    respx.get(f"{BASE}/api/v1/datasets").mock(
        return_value=httpx.Response(200, json=[{"id": "ds-1", "name": name}])
    )
    respx.get(f"{BASE}/api/v1/datasets/ds-1/data").mock(
        return_value=httpx.Response(200, json=[_dto("data-1", "x")])
    )
    delete_data = respx.delete(f"{BASE}/api/v1/datasets/ds-1/data/data-1").mock(
        return_value=httpx.Response(200)
    )
    delete_dataset = respx.delete(f"{BASE}/api/v1/datasets/ds-1").mock(
        return_value=httpx.Response(200)
    )
    with pytest.raises(MemoryAPIError) as missing:
        await backend.delete(PARTITION, "missing-id")
    assert missing.value.status == 404
    with pytest.raises(MemoryAPIError) as crossed:
        await backend.delete("another-partition", "data-1")
    assert crossed.value.status == 404
    assert not delete_data.called
    assert not delete_dataset.called


@respx.mock
async def test_delete_receipt_not_found_raises_404(backend: CogneeBackend):
    name = _dataset_name(PARTITION, {})
    respx.get(f"{BASE}/api/v1/datasets").mock(
        return_value=httpx.Response(200, json=[{"id": "ds-1", "name": name}])
    )
    respx.get(f"{BASE}/api/v1/datasets/ds-1/data").mock(
        return_value=httpx.Response(200, json=[_dto("data-1", "x")])
    )
    respx.delete(f"{BASE}/api/v1/datasets/ds-1/data/data-1").mock(
        return_value=httpx.Response(200, json={"status": "not_found"})
    )
    delete_dataset = respx.delete(f"{BASE}/api/v1/datasets/ds-1").mock(
        return_value=httpx.Response(200)
    )
    with pytest.raises(MemoryAPIError) as missing:
        await backend.delete(PARTITION, "data-1")
    assert missing.value.status == 404
    assert not delete_dataset.called


@respx.mock
async def test_delete_all_refuses_empty_wildcard_unknown_or_nested_scope_before_request(
    backend: CogneeBackend,
):
    route = respx.route().mock(return_value=httpx.Response(200, json=[]))
    bad_scopes: list[dict[str, Any]] = [
        {},
        {"agent_id": ""},
        {"agent_id": " "},
        {"agent_id": "*"},
        {"agent_id": None},
        {"agent_id": ["a"]},
        {"user_id": "u"},
        {"unknown": "x"},
        {"AND": [{"agent_id": "a"}]},
    ]
    for scope in bad_scopes:
        with pytest.raises(MemoryAPIError) as refused:
            await backend.delete_all(PARTITION, scope)
        assert refused.value.status == 400
    assert not route.called


@respx.mock
async def test_delete_all_only_deletes_matching_scope(backend: CogneeBackend):
    wanted = {"agent_id": "wanted"}
    name_a = _dataset_name(PARTITION, wanted)
    name_b = _dataset_name(PARTITION, {"agent_id": "other"})
    name_other_partition = _dataset_name("other-partition", wanted)
    drop_one = _dto("data-drop-1", "drop one", scope=wanted)
    drop_two = _dto("data-drop-2", "drop two", scope=wanted)
    keep = _dto("data-keep", "keep", scope={"agent_id": "other"})
    removed = {"value": False}

    respx.get(f"{BASE}/api/v1/datasets").mock(
        return_value=httpx.Response(
            200,
            json=[
                {"id": "ds-a", "name": name_a},
                {"id": "ds-b", "name": name_b},
                {"id": "ds-other", "name": name_other_partition},
            ],
        )
    )

    def data_a(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("limit") == "1":
            return httpx.Response(200, json=[] if removed["value"] else [drop_one])
        return httpx.Response(200, json=[] if removed["value"] else [drop_one, drop_two])

    respx.get(f"{BASE}/api/v1/datasets/ds-a/data").mock(side_effect=data_a)
    data_b = respx.get(f"{BASE}/api/v1/datasets/ds-b/data").mock(
        return_value=httpx.Response(200, json=[keep])
    )
    data_other = respx.get(f"{BASE}/api/v1/datasets/ds-other/data").mock(
        return_value=httpx.Response(200, json=[])
    )

    def delete_data(request: httpx.Request) -> httpx.Response:
        removed["value"] = True
        return httpx.Response(200, json={"status": "success"})

    remove_one = respx.delete(f"{BASE}/api/v1/datasets/ds-a/data/data-drop-1").mock(
        side_effect=delete_data
    )
    remove_two = respx.delete(f"{BASE}/api/v1/datasets/ds-a/data/data-drop-2").mock(
        side_effect=delete_data
    )
    remove_a = respx.delete(f"{BASE}/api/v1/datasets/ds-a").mock(
        return_value=httpx.Response(200, json={})
    )
    remove_b = respx.delete(f"{BASE}/api/v1/datasets/ds-b").mock(return_value=httpx.Response(200))
    remove_other = respx.delete(f"{BASE}/api/v1/datasets/ds-other").mock(
        return_value=httpx.Response(200)
    )

    count = await backend.delete_all(PARTITION, wanted)

    assert count == 2
    assert remove_one.called and remove_two.called
    assert remove_a.called
    assert not remove_b.called
    assert not remove_other.called
    assert data_b.called
    assert not data_other.called


# ---------------------------------------------------------------------------
# partition isolation across data methods
# ---------------------------------------------------------------------------


@respx.mock
async def test_near_partition_never_reads_or_changes_another_partitions_memory(
    backend: CogneeBackend,
):
    scope = {"agent_id": "a"}
    name = _dataset_name(PARTITION, scope)
    dto = _dto("data-1", "stored", scope=scope)
    respx.get(f"{BASE}/api/v1/datasets").mock(
        return_value=httpx.Response(200, json=[{"id": "ds-1", "name": name}])
    )
    data_route = respx.get(f"{BASE}/api/v1/datasets/ds-1/data").mock(
        return_value=httpx.Response(200, json=[dto])
    )
    search_route = respx.post(f"{BASE}/api/v1/search").mock(
        return_value=httpx.Response(200, json=[])
    )
    delete_route = respx.delete(f"{BASE}/api/v1/datasets/ds-1/data/data-1").mock(
        return_value=httpx.Response(200)
    )

    probe = f" {PARTITION}"
    assert await backend.get(probe, "data-1") is None
    assert await backend.search(probe, "stored") == []
    with pytest.raises(MemoryAPIError) as missing:
        await backend.delete(probe, "data-1")
    assert missing.value.status == 404
    assert await backend.delete_all(probe, scope) == 0
    assert not data_route.called
    assert not search_route.called
    assert not delete_route.called


# ---------------------------------------------------------------------------
# errors, health and close
# ---------------------------------------------------------------------------


@respx.mock
async def test_http_error_maps_to_memory_api_error_without_store_response(
    backend: CogneeBackend,
):
    respx.get(f"{BASE}/api/v1/datasets").mock(
        return_value=httpx.Response(500, text="Internal Server Error secret-store-body")
    )
    with pytest.raises(MemoryAPIError) as exc_info:
        await backend.get(PARTITION, "data-1")
    assert exc_info.value.status == 500
    assert str(exc_info.value) == "Backend API 500"
    assert "secret-store-body" not in str(exc_info.value)
    assert exc_info.value.client_message == "The memory backend failed (status 500)."


@respx.mock
async def test_timeout_and_network_errors_map_to_fixed_statuses(backend: CogneeBackend):
    route = respx.get(f"{BASE}/api/v1/datasets").mock(side_effect=httpx.ReadTimeout("timed out"))
    with pytest.raises(MemoryAPIError) as timed_out:
        await backend.get(PARTITION, "data-1")
    assert timed_out.value.status == 408
    assert timed_out.value.timed_out
    assert str(timed_out.value) == "Backend API 408"

    route.mock(side_effect=httpx.ConnectError("refused"))
    with pytest.raises(MemoryAPIError) as network:
        await backend.get(PARTITION, "data-1")
    assert network.value.status == 503
    assert str(network.value) == "Backend API 503"


@respx.mock
async def test_a_2xx_body_that_isnt_json_is_a_backend_error(backend: CogneeBackend):
    respx.get(f"{BASE}/api/v1/datasets").mock(
        return_value=httpx.Response(
            200, content=b"<html>proxy error</html>", headers={"content-type": "text/html"}
        )
    )
    with pytest.raises(MemoryAPIError) as exc_info:
        await backend.get(PARTITION, "data-1")
    assert exc_info.value.status == 502
    assert "proxy error" not in str(exc_info.value)


@respx.mock
async def test_health_healthy_and_unhealthy(backend: CogneeBackend):
    route = respx.get(f"{BASE}/api/v1/datasets").mock(return_value=httpx.Response(200, json=[]))
    healthy = await backend.health()
    assert (healthy.status, healthy.backend) == ("healthy", "cognee")
    assert healthy.latency_ms is not None
    route.mock(side_effect=httpx.ConnectError("down"))
    unhealthy = await backend.health()
    assert (unhealthy.status, unhealthy.backend) == ("unhealthy", "cognee")
    assert unhealthy.latency_ms is not None


async def test_close_closes_the_http_client(backend: CogneeBackend):
    await backend.close()
    assert backend._client._http.is_closed
