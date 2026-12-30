"""The parts of the capability card that follow from what a backend declares: its limits,
and what it can't do."""

from __future__ import annotations

from collections.abc import Mapping, Set

from memcp.backends.base import Retrieval
from memcp.backends.capabilities import ALL_CAPABILITIES, OTHER_GAPS
from memcp.types import (
    MAX_CONTENT_LENGTH,
    MAX_EXPORT,
    MAX_IMPORT,
    MAX_LIMIT,
    MAX_METADATA_BYTES,
    MAX_METADATA_KEY_LENGTH,
    MAX_QUERY_LENGTH,
    MAX_SCOPE_VALUE_LENGTH,
)


def limits(capabilities: Set[str], list_ceiling: int | None) -> dict[str, int]:
    """The sizes past which a call is refused, or an export is cut off."""
    result = {
        "content_characters": MAX_CONTENT_LENGTH,
        "query_characters": MAX_QUERY_LENGTH,
        "scope_value_characters": MAX_SCOPE_VALUE_LENGTH,
        "metadata_key_characters": MAX_METADATA_KEY_LENGTH,
        "metadata_bytes": MAX_METADATA_BYTES,
        "results_per_call": MAX_LIMIT,
    }
    if "list" in capabilities:
        result["import_memories"] = MAX_IMPORT
        result["export_memories"] = (
            MAX_EXPORT if list_ceiling is None else min(MAX_EXPORT, list_ceiling)
        )
    return result


def unsupported(
    capabilities: Set[str],
    *,
    extracts_facts: bool,
    retrieval: Retrieval,
    reasons: Mapping[str, str],
) -> dict[str, str]:
    """What the backend lacks, each with its own reason for it or a general one.

    Worked out from the declarations, so a reason for something the backend does offer is
    never shown.
    """
    missing = [name for name in ALL_CAPABILITIES if name not in capabilities]
    if not extracts_facts:
        missing.append("fact_extraction")
    if retrieval != "semantic":
        missing.append("semantic_search")
    if "list" in capabilities and "update" not in capabilities:
        missing.append("import_overwrite")
    return {
        name: reasons.get(name)
        or OTHER_GAPS.get(name, "The backend doesn't offer this operation.")
        for name in missing
    }
