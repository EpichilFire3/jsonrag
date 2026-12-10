"""The LangChain retriever over a built retriever: its Documents, its card and its budget.

The tests check what a Document's metadata holds and not under which keys, so they compare the values a key holds
over the Documents, whatever the key is called.
"""

import pytest
from langchain_fixtures import CARD, ORDERS, PETS, StandInRetriever, build_result, enter_specs, write_document

from jsonrag.integrations.langchain import DocumentRetriever
from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag.serialise import write

GARDEN = build_result(
    ("atoll.json#/reefs/0", "atoll.json#/zones~1outer/0"), "Coral garden", 0.75, "Coral garden\n  depth: 12", 41
)
WALL = build_result(("shoal.json#/reefs/7",), "Kelp wall", 0.5, "Kelp wall\n  depth: 30", 90, is_pruned=True)
FLAT = build_result(("atoll.json#/reefs/2",), "Anemone flat", 0.25, "Anemone flat (stub)", 7, is_stub=True)


def list_metadata_columns(documents):
    """For each metadata key, its value in every Document, in order; a tuple is read as a list."""
    return [
        [list(value) if isinstance(value, tuple) else value for value in (entry.metadata[key] for entry in documents)]
        for key in documents[0].metadata
    ]


def test_query_returns_one_document_per_result_in_rank_order():
    retriever = DocumentRetriever(StandInRetriever({("reefs", None): [GARDEN, WALL, FLAT]}))
    documents = retriever.invoke("reefs")
    assert [document.page_content for document in documents] == [
        "Coral garden\n  depth: 12",
        "Kelp wall\n  depth: 30",
        "Anemone flat (stub)",
    ]


@pytest.mark.parametrize(
    "values",
    [
        pytest.param(
            [["atoll.json#/reefs/0", "atoll.json#/zones~1outer/0"], ["shoal.json#/reefs/7"], ["atoll.json#/reefs/2"]],
            id="pointers",
        ),
        pytest.param(["Coral garden", "Kelp wall", "Anemone flat"], id="display-name"),
        pytest.param([0.75, 0.5, 0.25], id="score"),
        pytest.param([41, 90, 7], id="token-count"),
        pytest.param([False, False, True], id="stub-flag"),
        pytest.param([False, True, False], id="pruned-flag"),
    ],
)
def test_metadata_holds_what_the_result_holds(values):
    retriever = DocumentRetriever(StandInRetriever({("reefs", None): [GARDEN, WALL, FLAT]}))
    documents = retriever.invoke("reefs")
    assert values in list_metadata_columns(documents)


def test_query_with_no_result_returns_no_document():
    retriever = DocumentRetriever(StandInRetriever({("reefs", None): []}))
    assert retriever.invoke("reefs") == []


def test_document_card_is_exposed():
    assert DocumentRetriever(StandInRetriever()).card == CARD


@pytest.mark.parametrize("budget", [pytest.param(500, id="500"), pytest.param(0, id="zero-is-a-budget")])
def test_budget_is_passed_to_the_retriever(budget):
    built = StandInRetriever({("reefs", None): [GARDEN, WALL], ("reefs", budget): [FLAT]})
    documents = DocumentRetriever(built, budget=budget).invoke("reefs")
    assert [document.page_content for document in documents] == ["Anemone flat (stub)"]


@pytest.mark.parametrize("query", [pytest.param("Thanks, bye!", id="small-talk"), pytest.param("", id="empty")])
def test_every_query_retrieves(query):
    documents = DocumentRetriever(StandInRetriever({(query, None): [GARDEN]})).invoke(query)
    assert [document.page_content for document in documents] == ["Coral garden\n  depth: 12"]


def test_pointers_of_a_document_set_are_in_the_metadata_unchanged(tmp_path, monkeypatch):
    enter_specs(tmp_path, monkeypatch)
    built = OpenAPI30Retriever(
        [write_document("pets.json", PETS), write_document("orders.json", ORDERS)],
        whole_document=False,
        rest_unit=False,
        result_cap=10,
    )
    documents = DocumentRetriever(built).invoke("adoption desk")
    # Two operations in all, so both are results; which ranks first is the retriever's to say.
    columns = [sorted(column) for column in list_metadata_columns(documents) if isinstance(column[0], list)]
    assert [["specs/orders.json#/paths/~1orders/get"], ["specs/pets.json#/paths/~1pets/get"]] in columns


def test_whole_document_context_is_one_document_per_document_flagged_whole(tmp_path, monkeypatch):
    enter_specs(tmp_path, monkeypatch)
    paths = [write_document("pets.json", PETS), write_document("orders.json", ORDERS)]
    # Two one-operation documents fit beside their card in 8,000 tokens, so that Context is the whole set.
    whole = DocumentRetriever(OpenAPI30Retriever(paths), budget=8_000).invoke("adoption desk")
    ranked_built = OpenAPI30Retriever(paths, whole_document=False, rest_unit=False, result_cap=10)
    ranked = DocumentRetriever(ranked_built, budget=8_000).invoke("adoption desk")
    # A document of a set is named by the id of its root, `<document>#`, on the line above its serialisation.
    texts = {document.page_content.split("\n", 1)[0]: document.page_content for document in whole}
    assert (
        sorted(texts),
        texts.get("specs/pets.json#", "").endswith(write(PETS)),
        texts.get("specs/orders.json#", "").endswith(write(ORDERS)),
        [document.metadata["is_whole_document"] for document in whole],
        [document.metadata["is_whole_document"] for document in ranked],
    ) == (["specs/orders.json#", "specs/pets.json#"], True, True, [True, True], [False, False])
