"""What the capability card works out from a backend's declarations."""

from __future__ import annotations

from types import MappingProxyType

import pytest

from memcp.backends.capabilities import ALL_CAPABILITIES, OTHER_GAPS
from memcp.backends.in_memory import InMemoryBackend
from memcp.policy import Policy
from memcp.policy.card import limits, unsupported
from memcp.types import MAX_EXPORT, MAX_IMPORT


@pytest.mark.parametrize(
    ("list_ceiling", "exported"),
    [(None, MAX_EXPORT), (MAX_EXPORT + 1, MAX_EXPORT), (MAX_EXPORT - 1, MAX_EXPORT - 1)],
)
def test_an_export_stops_at_the_lower_of_the_cap_and_the_list_ceiling(
    list_ceiling: int | None, exported: int
):
    result = limits({"list"}, list_ceiling)
    assert (result["export_memories"], result["import_memories"]) == (exported, MAX_IMPORT)


def test_a_backend_without_list_has_no_export_or_import_limit():
    assert not {"export_memories", "import_memories"} & set(limits({"update"}, None))


def test_a_backend_that_lacks_everything_gets_a_general_reason_for_each():
    result = unsupported(set(), extracts_facts=False, retrieval="keyword", reasons={})
    assert set(result) == {*ALL_CAPABILITIES, "fact_extraction", "semantic_search"}
    assert result["update"] == "The backend doesn't offer this operation."
    assert result["semantic_search"] == OTHER_GAPS["semantic_search"]


def test_overwriting_on_import_is_unsupported_with_list_but_no_update():
    declared = {"extracts_facts": True, "retrieval": "semantic", "reasons": {}}
    assert set(unsupported({"list", "history", "entities"}, **declared)) == {
        "update",
        "import_overwrite",
    }
    assert unsupported(set(ALL_CAPABILITIES), **declared) == {}


def test_a_reason_for_something_the_backend_offers_is_not_shown():
    class Contradictory(InMemoryBackend):
        unsupported_reasons = MappingProxyType({"update": "no update here", "history": ""})

        def capabilities(self) -> set[str]:
            return {"update", "list"}

    policy = Policy(Contradictory())
    assert "update" in policy.operations()
    assert "update" not in policy.unsupported()
    assert policy.unsupported()["history"] == "The backend doesn't offer this operation."
