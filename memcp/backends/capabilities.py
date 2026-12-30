"""The operations a backend offers: the required ones, and the optional ones it declares.

A capability names an optional `MemoryBackend` operation: what `capabilities()` returns,
and what policy and the tools layer gate on.
"""

from __future__ import annotations

from types import MappingProxyType

# Named like the capabilities, as `memory_status` reports both.
REQUIRED_OPERATIONS: tuple[str, ...] = ("add", "search", "get", "delete", "delete_all")

# capability name -> the MemoryBackend method it gates
OPTIONAL_CAPABILITIES = MappingProxyType(
    {
        "update": "update",
        "list": "list_memories",
        "history": "history",
        "entities": "entities",
    }
)

ALL_CAPABILITIES: tuple[str, ...] = tuple(sorted(OPTIONAL_CAPABILITIES))

# What a backend can lack besides an operation, and the reason a client gets when the
# backend gives none of its own.
OTHER_GAPS = MappingProxyType(
    {
        "fact_extraction": "add_memory stores the content as given and ignores infer.",
        "semantic_search": "search_memory matches words, not meaning.",
        "import_overwrite": (
            "import_memories refuses on_conflict=overwrite, because the backend has no update."
        ),
    }
)
