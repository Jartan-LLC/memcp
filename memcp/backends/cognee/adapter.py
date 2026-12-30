"""Cognee REST API adapter: memcp's backend contract mapped onto Cognee's API.

One Cognee dataset holds one (partition, stored scope) pair. Cognee deduplicates
identical content inside a dataset, so separate datasets keep identical content in
different scopes distinct; the dataset name is a hash of the partition's UTF-8 bytes
and the canonical scope-as-text, which also keeps near-variant partitions apart.
Scope matching is subset matching over the stored scope in each item's
`externalMetadata`.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import time
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Any, cast

from memcp.backends.base import MemoryBackend, refuse_partition, refuse_reserved_metadata
from memcp.backends.cognee.client import CogneeClient
from memcp.types import (
    AddResult,
    EntitiesResult,
    HealthStatus,
    ListResult,
    Memory,
    MemoryAPIError,
    System,
    is_wildcard,
    reject_nested_filters,
    scope_as_text,
    scope_text,
    strip_reserved_metadata,
)

logger = logging.getLogger(__name__)

SCOPE_KEYS = ("agent_id", "run_id")
_DATA_PAGE_SIZE = 1_000
_MAX_DATA_OFFSET = 1_000_000
_DEFAULT_TIMEOUT = 120.0
_COGNIFY_DONE = frozenset({"PipelineRunCompleted", "PipelineRunAlreadyCompleted"})


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _partition_prefix(partition: str) -> str:
    return f"memcp_{_digest(partition)}_"


def _canonical_scope(scope: dict[str, Any]) -> str:
    return json.dumps(
        scope_as_text(scope), sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )


def _dataset_name(partition: str, scope: dict[str, Any]) -> str:
    return _partition_prefix(partition) + _digest(_canonical_scope(scope))


def _content_hash(content: str) -> str:
    return hashlib.md5(content.encode("utf-8")).hexdigest()


def _check_scope(scope: dict[str, Any] | None) -> None:
    if not scope:
        return
    reject_nested_filters(scope)
    unknown = set(scope) - set(SCOPE_KEYS)
    if unknown:
        raise ValueError(f"Unknown scope keys: {sorted(unknown)}. Valid keys: {list(SCOPE_KEYS)}")


def _require_delete_scope(scope: dict[str, Any]) -> None:
    try:
        reject_nested_filters(scope)
    except ValueError as e:
        raise MemoryAPIError(400, str(e)) from e
    if not scope:
        raise MemoryAPIError(400, "delete_all requires a non-empty scope")
    unknown = set(scope) - set(SCOPE_KEYS)
    if unknown:
        raise MemoryAPIError(
            400, f"delete_all scope keys must be among {list(SCOPE_KEYS)}, got {sorted(unknown)}"
        )
    for key, value in scope.items():
        if not isinstance(value, (str, int, float, bool)) or is_wildcard(value):
            raise MemoryAPIError(
                400, f"delete_all scope value for {key!r} must be a concrete string or number"
            )


def _scope_matches(stored: dict[str, Any], wanted: dict[str, Any] | None) -> bool:
    if not wanted:
        return True
    return all(
        key in stored and scope_text(stored[key]) == scope_text(value)
        for key, value in wanted.items()
    )


def _split_external_metadata(
    raw: Any,
) -> tuple[str, dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Partition, scope, metadata and system recovered from an item's externalMetadata."""
    value = raw
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            value = {}
    if isinstance(value, list):
        value = next((item for item in value if isinstance(item, dict)), {})
    if not isinstance(value, dict):
        value = {}
    partition = value.get("partition")
    scope_raw = value.get("scope")
    metadata_raw = value.get("metadata")
    system_raw = value.get("system")
    stored_partition = partition if isinstance(partition, str) else ""
    stored_scope = (
        {str(key): scope_text(val) for key, val in scope_raw.items()}
        if isinstance(scope_raw, dict)
        else {}
    )
    stored_metadata = (
        strip_reserved_metadata(cast(dict[str, Any], metadata_raw))
        if isinstance(metadata_raw, dict)
        else {}
    )
    stored_system: dict[str, Any] = (
        dict(cast(dict[str, Any], system_raw)) if isinstance(system_raw, dict) else {}
    )
    return stored_partition, stored_scope, stored_metadata, stored_system


def _memory_from_dto(dto: dict[str, Any], content: str, *, score: float | None = None) -> Memory:
    partition, scope, metadata, system = _split_external_metadata(dto.get("externalMetadata"))
    updated_at = dto.get("updatedAt")
    return Memory(
        id=str(dto.get("id", "")),
        content=content,
        score=score,
        scope=scope,
        metadata=metadata,
        created_at=str(dto.get("createdAt") or ""),
        updated_at=str(updated_at) if updated_at is not None else None,
        partition=partition,
        system=cast(System, system),
    )


def _parse_cursor(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        return int(cursor)
    except ValueError:
        raise ValueError(f"Invalid cursor: {cursor}") from None


def _relevance_score(distance: Any) -> float:
    """Cognee CHUNKS reports cosine distance; memcp's contract wants a 0..1 similarity."""
    try:
        value = float(distance)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(value):
        return 0.0
    return max(0.0, min(1.0, 1.0 - value))


def _first_data_id(result: Any) -> str | None:
    if not isinstance(result, dict):
        return None
    ids = result.get("data_ids")
    if isinstance(ids, list):
        for value in ids:
            if isinstance(value, str) and value:
                return value
    ingestion = result.get("data_ingestion_info")
    if isinstance(ingestion, list):
        for entry in ingestion:
            if not isinstance(entry, dict):
                continue
            value = entry.get("data_id")
            if isinstance(value, str) and value:
                return value
    return None


def _effective_system(stored: dict[str, Any], requested: System | None) -> dict[str, Any]:
    """System fields for an add reported as update: keeps the stored creator and space."""
    effective = dict(requested or {})
    for key in ("created_by", "space"):
        if key in stored:
            effective[key] = stored[key]
        else:
            effective.pop(key, None)
    return effective


def _earliest_and_latest(values: list[Any]) -> tuple[str | None, str | None]:
    """The earliest and latest ISO timestamps, skipping missing or invalid ones."""
    dated: list[tuple[datetime, str]] = []
    for value in values:
        if value is None:
            continue
        try:
            parsed = datetime.fromisoformat(str(value))
        except ValueError:
            continue
        dated.append((parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC), str(value)))
    if not dated:
        return None, None
    return min(dated)[1], max(dated)[1]


def _entity_rows(items: list[tuple[str, dict[str, Any]]]) -> list[dict[str, Any]]:
    """Count the space's memories per agent and run, in the shared entity row shape.

    Cognee's cognify graph has its own extracted nodes, not memcp scope values, and its
    graph summary spans every dataset the key can read, so the adapter counts the space's
    own stored memories by scope value — the same shape the mem0 adapter produces.
    """
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for _, dto in items:
        _, scope, _, _ = _split_external_metadata(dto.get("externalMetadata"))
        for entity_type, key in (("agent", "agent_id"), ("run", "run_id")):
            if scope.get(key):
                groups.setdefault((entity_type, str(scope[key])), []).append(dto)
    rows: list[dict[str, Any]] = []
    for entity_type, entity_id in sorted(groups):
        group = groups[(entity_type, entity_id)]
        created_at, _ = _earliest_and_latest([dto.get("createdAt") for dto in group])
        _, updated_at = _earliest_and_latest(
            [dto.get("updatedAt") or dto.get("createdAt") for dto in group]
        )
        rows.append(
            {
                "id": entity_id,
                "type": entity_type,
                "total_memories": len(group),
                "created_at": created_at,
                "updated_at": updated_at,
            }
        )
    return rows


class CogneeBackend(MemoryBackend):
    """Adapter for a Cognee REST API."""

    # Cognee's add stores the content verbatim and cognify builds a knowledge graph of
    # extracted entities and relationships from it, but never rewrites or removes the
    # stored memory rows — so add(infer=True) stores content verbatim.
    extracts_facts = False
    retrieval = "semantic"
    # List stops at this many reachable memories and marks every page incomplete
    # once a space reaches it, since memory beyond the bound may exist.
    list_ceiling: int | None = _MAX_DATA_OFFSET
    unsupported_reasons = MappingProxyType(
        {
            "update": (
                "Cognee can replace a memory's text but not the metadata stored with it, "
                "which update_memory has to change too. Add a new memory and delete the "
                "old one."
            ),
            "history": "Cognee's API has no change log for a memory.",
            "fact_extraction": (
                "add_memory stores the content as given and ignores infer. Cognee extracts "
                "entities and relationships into its own graph, not into memories."
            ),
        }
    )

    def __init__(self, base_url: str, api_key: str, *, timeout: float = _DEFAULT_TIMEOUT):
        self._client = CogneeClient(base_url, api_key, timeout=timeout)

    # --- store helpers ---

    async def _datasets(self) -> list[dict[str, Any]]:
        raw = await self._client.request("GET", "/api/v1/datasets")
        if not isinstance(raw, list):
            raise MemoryAPIError(502, "Unexpected Cognee datasets response")
        return [item for item in raw if isinstance(item, dict)]

    async def _partition_datasets(self, partition: str) -> list[dict[str, Any]]:
        prefix = _partition_prefix(partition)
        datasets = [
            dataset
            for dataset in await self._datasets()
            if isinstance(dataset.get("id"), str)
            and isinstance(dataset.get("name"), str)
            and dataset["name"].startswith(prefix)
        ]
        datasets.sort(key=lambda dataset: str(dataset["name"]))
        return datasets

    async def _find_dataset(self, name: str) -> dict[str, Any] | None:
        for dataset in await self._datasets():
            if dataset.get("name") == name:
                return dataset
        return None

    async def _data_page(
        self,
        dataset_id: str,
        *,
        limit: int = _DATA_PAGE_SIZE,
        offset: int = 0,
        content_hash: str | None = None,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if content_hash is not None:
            params["content_hash"] = content_hash
        raw = await self._client.request(
            "GET", f"/api/v1/datasets/{dataset_id}/data", params=params
        )
        if not isinstance(raw, list):
            raise MemoryAPIError(502, "Unexpected Cognee dataset data response")
        return [item for item in raw if isinstance(item, dict)]

    async def _all_dataset_data(self, dataset_id: str) -> tuple[list[dict[str, Any]], bool]:
        items: list[dict[str, Any]] = []
        offset = 0
        while offset <= _MAX_DATA_OFFSET:
            page = await self._data_page(dataset_id, limit=_DATA_PAGE_SIZE, offset=offset)
            items.extend(page)
            if len(page) < _DATA_PAGE_SIZE:
                return items, False
            offset += _DATA_PAGE_SIZE
        return items, True

    async def _data_by_hash(self, dataset_id: str, content_hash: str) -> dict[str, Any] | None:
        items = await self._data_page(
            dataset_id, limit=_DATA_PAGE_SIZE, offset=0, content_hash=content_hash
        )
        for item in items:
            stored_hash = item.get("contentHash")
            if stored_hash is None or stored_hash == content_hash:
                return item
        return None

    async def _find_data(
        self, partition: str, memory_id: str
    ) -> tuple[dict[str, Any], dict[str, Any]] | None:
        for dataset in await self._partition_datasets(partition):
            dataset_id = str(dataset["id"])
            offset = 0
            while offset <= _MAX_DATA_OFFSET:
                page = await self._data_page(dataset_id, limit=_DATA_PAGE_SIZE, offset=offset)
                for item in page:
                    if item.get("id") == memory_id:
                        return dataset, item
                if len(page) < _DATA_PAGE_SIZE:
                    break
                offset += _DATA_PAGE_SIZE
        return None

    async def _raw_content(self, dataset_id: str, data_id: str) -> str:
        return await self._client.get_text(f"/api/v1/datasets/{dataset_id}/data/{data_id}/raw")

    async def _cognify(self, dataset_name: str) -> None:
        result = await self._client.request(
            "POST", "/api/v1/cognify", json={"datasets": [dataset_name]}
        )
        if not isinstance(result, dict):
            raise MemoryAPIError(502, "Unexpected Cognee cognify response")
        statuses: list[Any] = []
        for entry in result.values():
            status = entry.get("status") if isinstance(entry, dict) else None
            if status not in _COGNIFY_DONE:
                raise MemoryAPIError(502, f"Cognee cognify did not complete: {status}")
            statuses.append(status)
        if not statuses:
            raise MemoryAPIError(502, "Cognee cognify returned no dataset status")

    async def _store_content(
        self,
        dataset_name: str,
        content: str,
        external: dict[str, Any],
    ) -> tuple[str, str]:
        """Add one item, build its graph, and return (memory id, created_at)."""
        result = await self._client.request(
            "POST",
            "/api/v1/add",
            data={
                "raw_data": content,
                "datasetName": dataset_name,
                "external_metadata": json.dumps([external], ensure_ascii=False),
            },
        )
        if not isinstance(result, dict):
            raise MemoryAPIError(502, "Unexpected Cognee add response")
        data_id = _first_data_id(result)
        if not data_id:
            raise MemoryAPIError(502, "Cognee add returned no data id")
        dataset_id = result.get("dataset_id")
        if not isinstance(dataset_id, str) or not dataset_id:
            found = await self._find_dataset(dataset_name)
            dataset_id = str(found["id"]) if found and found.get("id") else ""
        if not dataset_id:
            raise MemoryAPIError(502, "Cognee add returned no dataset id")

        await self._cognify(dataset_name)
        dto = await self._data_by_hash(dataset_id, _content_hash(content))
        if dto is None:
            raise MemoryAPIError(502, "Cognee stored data could not be read back")
        stored_id = str(dto.get("id") or data_id)
        return stored_id, str(dto.get("createdAt") or "")

    async def _delete_data(self, dataset_id: str, data_id: str) -> bool:
        result = await self._client.request(
            "DELETE", f"/api/v1/datasets/{dataset_id}/data/{data_id}"
        )
        return not (isinstance(result, dict) and result.get("status") == "not_found")

    async def _delete_dataset_if_empty(self, dataset_id: str) -> None:
        try:
            remaining = await self._data_page(dataset_id, limit=1, offset=0)
        except MemoryAPIError as e:
            if e.status == 404:
                return
            raise
        if remaining:
            return
        try:
            await self._client.request("DELETE", f"/api/v1/datasets/{dataset_id}")
        except MemoryAPIError as e:
            if e.status != 404:
                raise

    async def _list_items(
        self, partition: str, scope: dict[str, Any] | None
    ) -> tuple[list[tuple[str, dict[str, Any]]], bool]:
        """Reachable (partition, scope)-matching items up to the declared list ceiling."""
        ceiling = self.list_ceiling
        items: list[tuple[str, dict[str, Any]]] = []
        incomplete = False
        for dataset in await self._partition_datasets(partition):
            if ceiling is not None and len(items) >= ceiling:
                incomplete = True
                break
            dataset_id = str(dataset["id"])
            sample = await self._data_page(dataset_id, limit=1, offset=0)
            if not sample:
                continue
            _, sample_scope, _, _ = _split_external_metadata(sample[0].get("externalMetadata"))
            if scope and not _scope_matches(sample_scope, scope):
                continue
            offset = 0
            while offset <= _MAX_DATA_OFFSET:
                remaining = None if ceiling is None else ceiling - len(items)
                if remaining is not None and remaining <= 0:
                    incomplete = True
                    break
                fetch_limit = (
                    _DATA_PAGE_SIZE if remaining is None else min(_DATA_PAGE_SIZE, remaining)
                )
                page = await self._data_page(dataset_id, limit=fetch_limit, offset=offset)
                if not page:
                    break
                for dto in page:
                    stored_partition, stored_scope, _, _ = _split_external_metadata(
                        dto.get("externalMetadata")
                    )
                    if stored_partition != partition:
                        continue
                    if scope and not _scope_matches(stored_scope, scope):
                        continue
                    items.append((dataset_id, dto))
                    if ceiling is not None and len(items) >= ceiling:
                        incomplete = True
                        break
                if incomplete:
                    break
                if len(page) < fetch_limit:
                    break
                offset += len(page)
            else:
                incomplete = True
            if incomplete:
                break
        if ceiling is not None and len(items) >= ceiling:
            incomplete = True
        return items, incomplete

    # --- required ---

    async def add(
        self,
        partition: str,
        content: str,
        *,
        scope: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
        infer: bool = True,
        system: System | None = None,
    ) -> list[AddResult]:
        refuse_partition(self, partition)
        _check_scope(scope)
        refuse_reserved_metadata(metadata or {})
        stored_scope = scope_as_text(scope or {})
        stored_metadata = dict(metadata or {})
        name = _dataset_name(partition, stored_scope)
        content_hash = _content_hash(content)

        dataset = await self._find_dataset(name)
        if dataset is not None:
            dataset_id = str(dataset["id"])
            existing = await self._data_by_hash(dataset_id, content_hash)
            if existing is not None:
                existing_id = str(existing.get("id", ""))
                existing_partition, _, existing_metadata, existing_system = (
                    _split_external_metadata(existing.get("externalMetadata"))
                )
                effective_system = _effective_system(existing_system, system)
                if existing_metadata == stored_metadata and existing_system == effective_system:
                    return [
                        AddResult(
                            id=existing_id,
                            status="ready",
                            created_at=str(existing.get("createdAt") or ""),
                            event="update",
                        )
                    ]
                # Cognee has no in-place externalMetadata update, and its add would
                # deduplicate back to the old row, so replace the row to store the new
                # metadata/system while keeping the stored creator and space.
                if existing_id:
                    await self._delete_data(dataset_id, existing_id)
                external = {
                    "partition": existing_partition or partition,
                    "scope": stored_scope,
                    "metadata": stored_metadata,
                    "system": effective_system,
                }
                stored_id, created_at = await self._store_content(name, content, external)
                return [
                    AddResult(id=stored_id, status="ready", created_at=created_at, event="update")
                ]

        external = {
            "partition": partition,
            "scope": stored_scope,
            "metadata": stored_metadata,
            "system": dict(system or {}),
        }
        stored_id, created_at = await self._store_content(name, content, external)
        return [AddResult(id=stored_id, status="ready", created_at=created_at, event="add")]

    async def search(
        self,
        partition: str,
        query: str,
        *,
        scope: dict[str, Any] | None = None,
        limit: int = 10,
        threshold: float = 0.0,
    ) -> list[Memory]:
        refuse_partition(self, partition)
        _check_scope(scope)

        matching_datasets: list[dict[str, Any]] = []
        for dataset in await self._partition_datasets(partition):
            dataset_id = str(dataset["id"])
            sample = await self._data_page(dataset_id, limit=1, offset=0)
            if not sample:
                continue
            _, stored_scope, _, _ = _split_external_metadata(sample[0].get("externalMetadata"))
            if _scope_matches(stored_scope, scope):
                matching_datasets.append(dataset)
        if not matching_datasets:
            return []

        result = await self._client.request(
            "POST",
            "/api/v1/search",
            json={
                "searchType": "CHUNKS",
                "datasets": [str(dataset["name"]) for dataset in matching_datasets],
                "query": query,
                "topK": limit,
            },
        )
        groups = result if isinstance(result, list) else []
        id_by_name = {str(dataset["name"]): str(dataset["id"]) for dataset in matching_datasets}
        allowed_ids = set(id_by_name.values())

        candidates: dict[tuple[str, str], float] = {}
        for group in groups:
            if not isinstance(group, dict):
                continue
            dataset_id = group.get("dataset_id")
            if not isinstance(dataset_id, str) or dataset_id not in allowed_ids:
                name = group.get("dataset_name")
                resolved = id_by_name.get(name) if isinstance(name, str) else None
                if resolved is None:
                    continue
                dataset_id = resolved
            rows = group.get("search_result")
            if not isinstance(rows, list):
                continue
            for row in rows:
                if not isinstance(row, dict):
                    continue
                document_id = row.get("document_id")
                if not isinstance(document_id, str) or not document_id:
                    continue
                row_partition, row_scope, _, _ = _split_external_metadata(
                    row.get("external_metadata")
                )
                if row_partition and row_partition != partition:
                    continue
                if scope and row_scope and not _scope_matches(row_scope, scope):
                    continue
                score = _relevance_score(row.get("score"))
                key = (dataset_id, document_id)
                previous = candidates.get(key)
                if previous is None or score > previous:
                    candidates[key] = score
        if not candidates:
            return []

        dtos_by_dataset: dict[str, dict[str, dict[str, Any]]] = {}
        for dataset_id in {key[0] for key in candidates}:
            dtos, _ = await self._all_dataset_data(dataset_id)
            dtos_by_dataset[dataset_id] = {
                str(dto["id"]): dto for dto in dtos if isinstance(dto.get("id"), str)
            }

        ranked: list[tuple[float, str, str, dict[str, Any]]] = []
        for (dataset_id, document_id), score in candidates.items():
            dto = dtos_by_dataset.get(dataset_id, {}).get(document_id)
            if dto is None:
                continue
            stored_partition, stored_scope, _, _ = _split_external_metadata(
                dto.get("externalMetadata")
            )
            if stored_partition != partition:
                continue
            if not _scope_matches(stored_scope, scope):
                continue
            ranked.append((score, document_id, dataset_id, dto))
        ranked.sort(key=lambda item: (-item[0], item[1]))
        if threshold > 0.0:
            ranked = [item for item in ranked if item[0] >= threshold]
        ranked = ranked[:limit]

        memories: list[Memory] = []
        for score, document_id, dataset_id, dto in ranked:
            content = await self._raw_content(dataset_id, document_id)
            memories.append(_memory_from_dto(dto, content, score=score))
        return memories

    async def delete(self, partition: str, memory_id: str) -> bool:
        refuse_partition(self, partition)
        found = await self._find_data(partition, memory_id)
        if found is None:
            raise MemoryAPIError(404, "Not found")
        dataset, dto = found
        stored_partition, _, _, _ = _split_external_metadata(dto.get("externalMetadata"))
        if stored_partition != partition:
            raise MemoryAPIError(404, "Not found")
        dataset_id = str(dataset["id"])
        if not await self._delete_data(dataset_id, memory_id):
            raise MemoryAPIError(404, "Not found")
        await self._delete_dataset_if_empty(dataset_id)
        return True

    async def delete_all(self, partition: str, scope: dict[str, Any]) -> int:
        refuse_partition(self, partition)
        _require_delete_scope(scope)

        plan: list[tuple[str, list[str]]] = []
        for dataset in await self._partition_datasets(partition):
            dataset_id = str(dataset["id"])
            sample = await self._data_page(dataset_id, limit=1, offset=0)
            if not sample:
                continue
            _, sample_scope, _, _ = _split_external_metadata(sample[0].get("externalMetadata"))
            if not _scope_matches(sample_scope, scope):
                continue
            dtos, truncated = await self._all_dataset_data(dataset_id)
            if truncated:
                raise MemoryAPIError(
                    502, "Cognee dataset is too large to enumerate completely for delete_all"
                )
            matching_ids = [
                str(dto["id"])
                for dto in dtos
                if isinstance(dto.get("id"), str)
                and _scope_matches(_split_external_metadata(dto.get("externalMetadata"))[1], scope)
            ]
            if matching_ids:
                plan.append((dataset_id, matching_ids))

        deleted = 0
        for dataset_id, ids in plan:
            for data_id in ids:
                if await self._delete_data(dataset_id, data_id):
                    deleted += 1
            await self._delete_dataset_if_empty(dataset_id)
        return deleted

    async def health(self) -> HealthStatus:
        start = time.monotonic()
        try:
            await self._client.request("GET", "/api/v1/datasets")
            latency = (time.monotonic() - start) * 1000
            return HealthStatus(status="healthy", backend="cognee", latency_ms=round(latency, 1))
        except Exception:
            logger.warning("Health check failed", exc_info=True)
            latency = (time.monotonic() - start) * 1000
            return HealthStatus(status="unhealthy", backend="cognee", latency_ms=round(latency, 1))

    def capabilities(self) -> set[str]:
        return {"list", "entities"}

    def scope_keys(self) -> list[str]:
        return list(SCOPE_KEYS)

    def validate_partition(self, partition: str) -> None:
        """Accepts every partition: the dataset name hashes its UTF-8 bytes exactly."""

    async def get(self, partition: str, memory_id: str) -> Memory | None:
        refuse_partition(self, partition)
        found = await self._find_data(partition, memory_id)
        if found is None:
            return None
        dataset, dto = found
        stored_partition, _, _, _ = _split_external_metadata(dto.get("externalMetadata"))
        if stored_partition != partition:
            return None
        dataset_id = str(dataset["id"])
        try:
            content = await self._raw_content(dataset_id, memory_id)
        except MemoryAPIError as e:
            if e.status == 404:
                return None
            raise
        return _memory_from_dto(dto, content)

    async def list_memories(
        self,
        partition: str,
        *,
        scope: dict[str, Any] | None = None,
        limit: int = 100,
        cursor: str | None = None,
    ) -> ListResult:
        refuse_partition(self, partition)
        _check_scope(scope)
        start = _parse_cursor(cursor)
        items, incomplete = await self._list_items(partition, scope)
        page_items = items[start : start + limit]
        next_cursor = str(start + limit) if start + limit < len(items) else None
        memories: list[Memory] = []
        for dataset_id, dto in page_items:
            content = await self._raw_content(dataset_id, str(dto.get("id", "")))
            memories.append(_memory_from_dto(dto, content))
        return ListResult(memories=memories, next_cursor=next_cursor, incomplete=incomplete)

    async def entities(
        self,
        partition: str,
        *,
        scope: dict[str, Any] | None = None,
        limit: int = 100,
    ) -> EntitiesResult:
        # Cognee's graph endpoints are keyed by dataset and its graph summary spans every
        # dataset the key can read, and their nodes are extracted entities rather than
        # memcp's scope values. Count the space's own memories by scope value instead,
        # as the mem0 adapter does; the graph's relationships are left out.
        refuse_partition(self, partition)
        _check_scope(scope)
        items, incomplete = await self._list_items(partition, scope)
        return EntitiesResult(entities=_entity_rows(items)[:limit], incomplete=incomplete)

    # --- lifecycle ---

    async def close(self) -> None:
        await self._client.close()
