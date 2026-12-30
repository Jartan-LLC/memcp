"""Tools that describe the server and a space's memories: status, history, entities."""

from __future__ import annotations

from typing import Any

from memcp.config import Config
from memcp.policy import Policy
from memcp.tools._shared import READ_ONLY

# The version of the card's own format. Raise it when a field changes its meaning or goes
# away; a new field doesn't need it.
CARD_VERSION = 1

# The tools each backend operation makes possible, its own tool first. The modules here
# register them from the same declarations, and a test compares the two.
_TOOLS_FOR = {
    "add": ("add_memory",),
    "search": ("search_memory",),
    "get": ("get_memory",),
    "delete": ("delete_memory",),
    "delete_all": ("delete_all_memories",),
    "update": ("update_memory",),
    "list": ("list_memories", "export_memories", "import_memories"),
    "history": ("memory_history",),
    "entities": ("memory_entities",),
}


def register(mcp: Any, policy: Policy, config: Config) -> None:
    """Register the status, history and entities tools."""
    caps = policy.capabilities()

    @mcp.tool(
        annotations=READ_ONLY,
        description=(
            "What the memory backend in use can and can't do: its operations and "
            "their tools, how it searches, whether it extracts facts, valid scope "
            "keys, limits, and why anything is unsupported. No memory content."
        ),
    )
    async def memory_status() -> dict[str, Any]:
        return {
            "card_version": CARD_VERSION,
            "backend": config.backend_name,
            "backend_version": policy.store_version or "unknown",
            # memcp's own version, not the backend's.
            "version": config.version,
            "operations": {op: list(_TOOLS_FOR[op]) for op in policy.operations()},
            # get_memory and the optional operations' own tools: narrower than
            # `operations`, and kept as it was for clients that read it.
            "capabilities": sorted(_TOOLS_FOR[op][0] for op in ("get", *caps)),
            "scope_keys": policy.scope_keys(),
            # False means add_memory stores content verbatim and ignores `infer`.
            # The argument shape is the same either way, so this is the only way a
            # caller can find out.
            "extracts_facts": policy.extracts_facts,
            "retrieval": policy.retrieval,
            "list_ceiling": policy.list_ceiling,
            "limits": policy.limits(),
            # memcp can't register a backend's own tools yet, so there are none.
            "native_tools": [],
            "unsupported": policy.unsupported(),
        }

    if "history" in caps:

        @mcp.tool(
            annotations=READ_ONLY,
            description=(
                "Change log for a memory: timestamps and previous/current "
                "content per create/update event."
            ),
        )
        async def memory_history(memory_id: str) -> Any:
            entries = await policy.history(memory_id)
            return {
                "history": [
                    {
                        "action": e.action,
                        "timestamp": e.timestamp,
                        "content_before": e.content_before,
                        "content_after": e.content_after,
                        "author": e.author,
                    }
                    for e in entries
                ]
            }

    if "entities" in caps:

        @mcp.tool(
            annotations=READ_ONLY,
            description=(
                "Knowledge graph: entities and relationships from memories. "
                "incomplete: true means the counts may miss some memories. "
                "Not a search tool — use search_memory for topics."
            ),
        )
        async def memory_entities(
            scope: dict[str, Any] | None = None,
            limit: int = 100,
        ) -> Any:
            result = await policy.entities(scope=scope, limit=limit)
            return {
                "entities": result.entities,
                "relationships": result.relationships,
                "incomplete": result.incomplete,
            }
