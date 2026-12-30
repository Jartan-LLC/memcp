"""The capability card `memory_status` returns, for every bundled backend."""

from __future__ import annotations

import json
import sqlite3
from itertools import combinations
from pathlib import Path
from typing import Any

import pytest
import respx
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient
from mcp.server.mcpserver import MCPServer

from memcp import __version__
from memcp.backends.capabilities import ALL_CAPABILITIES, REQUIRED_OPERATIONS
from memcp.backends.in_memory import InMemoryBackend
from memcp.http.app import _create_backend, create_app
from memcp.identity import reset_key, set_key
from memcp.policy import Policy
from memcp.tools import register_tools
from memcp.types import MAX_QUERY_LENGTH
from tests.keys import make_key
from tests.tools.backend_cards import (
    BUNDLED,
    GENERATOR,
    SNAPSHOT_DIR,
    STORE_ADDRESS,
    STORE_KEY,
    backend_config,
    observe,
    read_card,
    snapshot,
)


@pytest.mark.parametrize("name", BUNDLED)
async def test_card_and_tools_match_the_snapshot(name: str):
    path = SNAPSHOT_DIR / f"{name}.json"
    assert path.exists(), f"{path.name} is missing: run `{GENERATOR}`"
    assert await snapshot(name) == json.loads(path.read_text(encoding="utf-8")), (
        f"the card or the tools of {name} changed. If that is intended, run `{GENERATOR}` "
        "and name the change in CHANGELOG.md."
    )


def test_there_is_a_snapshot_for_each_bundled_backend_and_no_other():
    assert {p.stem for p in SNAPSHOT_DIR.glob("*.json")} == set(BUNDLED)


def named_tools(card: dict[str, Any]) -> list[str]:
    named = [tool for tools in card["operations"].values() for tool in tools]
    return sorted([*named, *card["native_tools"], "memory_status"])


@pytest.mark.parametrize("name", BUNDLED)
async def test_the_card_names_exactly_the_registered_tools(name: str):
    card, registered = await observe(name)
    assert named_tools(card) == registered


@pytest.mark.parametrize(
    "declared",
    [
        pytest.param(set(some), id="+".join(some) or "none")
        for size in range(len(ALL_CAPABILITIES) + 1)
        for some in combinations(ALL_CAPABILITIES, size)
    ],
)
async def test_card_and_tools_agree_for_every_set_of_capabilities(declared: set[str]):
    """The bundled backends declare only a few of these sets, and all of them have `list`."""

    class Declares(InMemoryBackend):
        def capabilities(self) -> set[str]:
            return declared

    server = MCPServer("memcp")
    register_tools(server, Policy(Declares()), backend_config("in_memory"))
    card = await read_card(server)
    assert set(card["operations"]) == {*REQUIRED_OPERATIONS, *declared}
    assert named_tools(card) == sorted(t.name for t in await server.list_tools())


async def test_a_query_as_long_as_the_card_allows_is_accepted():
    card, _ = await observe("in_memory")
    assert card["limits"]["query_characters"] == MAX_QUERY_LENGTH
    assert await Policy(InMemoryBackend()).search("x" * MAX_QUERY_LENGTH) == []


@pytest.mark.parametrize("name", BUNDLED)
async def test_every_operation_is_either_offered_or_unsupported_with_a_reason(name: str):
    card, _ = await observe(name)
    offered, missing = set(card["operations"]), set(card["unsupported"])
    assert not offered & missing
    assert {*REQUIRED_OPERATIONS, *ALL_CAPABILITIES} <= offered | missing
    assert all(reason.strip() for reason in card["unsupported"].values())
    assert ("fact_extraction" in missing) is not card["extracts_facts"]
    assert ("semantic_search" in missing) is (card["retrieval"] == "keyword")


@pytest.mark.parametrize("name", BUNDLED)
async def test_every_reason_a_backend_gives_reaches_the_card(name: str):
    """A misspelt name, or a reason for something the backend offers, is never shown."""
    backend = _create_backend(backend_config(name))
    card, _ = await observe(name)
    assert backend.unsupported_reasons.items() <= card["unsupported"].items()
    await backend.close()


# What memory_status returned before the card, field by field. A client may read any of it.
KEYWORD_FIELDS: dict[str, Any] = {
    "capabilities": ["get_memory", "list_memories", "memory_history", "update_memory"],
    "extracts_facts": False,
    "retrieval": "keyword",
    "list_ceiling": None,
}
FIELDS_BEFORE_THE_CARD: dict[str, dict[str, Any]] = {
    "in_memory": KEYWORD_FIELDS,
    "sqlite": KEYWORD_FIELDS,
    "mem0": {
        "capabilities": [
            "get_memory",
            "list_memories",
            "memory_entities",
            "memory_history",
            "update_memory",
        ],
        "extracts_facts": True,
        "retrieval": "semantic",
        "list_ceiling": 1_000,
    },
    "cognee": {
        "capabilities": ["get_memory", "list_memories", "memory_entities"],
        "extracts_facts": False,
        "retrieval": "semantic",
        "list_ceiling": 1_000_000,
    },
}


@pytest.mark.parametrize("name", FIELDS_BEFORE_THE_CARD)
async def test_the_fields_from_before_the_card_are_unchanged(name: str):
    card, _ = await observe(name)
    expected = {
        "backend": name,
        "version": __version__,
        "scope_keys": ["agent_id", "run_id"],
        **FIELDS_BEFORE_THE_CARD[name],
    }
    assert {field: card.get(field, "absent") for field in expected} == expected


@pytest.mark.parametrize(
    ("name", "version"),
    [
        ("in_memory", __version__),
        ("sqlite", sqlite3.sqlite_version),
        ("mem0", "unknown"),
        ("cognee", "unknown"),
    ],
)
async def test_the_backend_version_is_the_stores_or_unknown(name: str, version: str):
    card, _ = await observe(name)
    assert card["backend_version"] == version


@respx.mock
@pytest.mark.parametrize("name", BUNDLED)
async def test_the_card_names_nothing_about_the_deployment(name: str, tmp_path: Path):
    """No request reaches the store, so nothing it answers can be in the card either."""
    # Without a route respx raises before it records a call, and an adapter's health() hides
    # that error, so the count below would stay 0.
    respx.route().respond(200, json={"version": "secret-store-answer"})
    config = backend_config(name, sqlite_path=str(tmp_path / "secret-path.sqlite3"))
    backend = _create_backend(config)
    space, content = "secret-space", "secret memory content"
    if name in ("in_memory", "sqlite"):
        await backend.add(space, content, scope={"agent_id": "secret-agent"}, infer=False)
    server = MCPServer("memcp")
    register_tools(server, Policy(backend), config)
    token = set_key(make_key(space, name="secret-key-name"))
    try:
        text = json.dumps(await read_card(server))
    finally:
        reset_key(token)
        await backend.close()
    assert "secret" not in text
    assert STORE_ADDRESS.removeprefix("http://") not in text
    assert STORE_KEY not in text
    assert str(tmp_path) not in text
    assert len(respx.calls) == 0


@pytest.mark.parametrize(
    ("name", "tool", "arguments"),
    [
        # Valid arguments, so a refusal can only be about the tool. mem0 offers every tool.
        ("in_memory", "memory_entities", {}),
        ("sqlite", "memory_entities", {}),
        ("cognee", "memory_history", {"memory_id": "some-id"}),
        ("cognee", "update_memory", {"memory_id": "some-id", "content": "changed"}),
    ],
)
async def test_calling_a_tool_the_backend_does_not_offer_is_refused(
    name: str, tool: str, arguments: dict[str, Any]
):
    app, _ = create_app(backend_config(name))
    async with (
        LifespanManager(app) as manager,
        AsyncClient(
            transport=ASGITransport(app=manager.app), base_url="http://127.0.0.1:8080"
        ) as client,
    ):
        with respx.mock(assert_all_called=False) as store:
            store.route().respond(200, json={})  # respx counts only a request with a route
            response = await client.post(
                "/mcp",
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": tool, "arguments": arguments},
                },
                headers={"Accept": "application/json, text/event-stream"},
            )
            assert len(store.calls) == 0
    assert '"isError":true' in response.text
    assert f"Unknown tool: {tool}" in response.text
