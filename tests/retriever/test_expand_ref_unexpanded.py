"""expand_ref answers as P3's tool does for a component that fits 4,000 tokens as written and no deeper (core-promotion
spec, requirement 25): the component as it is, with every `$ref` and the keys beside it.

Folder has two references. The record behind one is 5,000 tokens, so one hop already passes the cap. The key beside that
reference is one the record lacks (`title`), so it cannot replace the record's description and make the hop small.
"""

import json

import pytest
from matching_fixtures import hello, read, reference

from jsonrag.embedding_cache import FileEmbeddingCache
from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag_eval.pinned import ToolCall
from p1_retrieval.indexes import Embeddings
from p3_agent.tools import OperationIndex, answer_call

BESIDE_THE_REFERENCE = "Signed on arrival"
ARCHIVE = {
    "openapi": "3.0.3",
    "info": {"title": "Archive", "version": "1.0.0"},
    "paths": {"/folders": read("readFolder", "Read one folder", schema="Folder")},
    "components": {
        "schemas": {
            "Folder": {
                "type": "object",
                "properties": {
                    "record": {**reference("Record"), "title": BESIDE_THE_REFERENCE},
                    "owner": reference("Owner"),
                },
            },
            "Record": {"type": "string", "description": hello(5000)},
            "Owner": {"type": "object", "properties": {"email": {"type": "string"}}},
        }
    },
}
ARGUMENTS = json.dumps({"pointer": "/components/schemas/Folder"})


@pytest.fixture(scope="module")
def answer(make_hash_embedder):
    retriever = OpenAPI30Retriever(json.dumps(ARCHIVE), embedder=make_hash_embedder())
    return retriever.call_tool("expand_ref", ARGUMENTS, measured=True, schema=False)


def test_component_no_hop_of_which_fits_is_answered_as_the_experiment_tool(
    answer, build_original_graph, make_hash_embedder, tmp_path
):
    vectors = Embeddings(make_hash_embedder(), FileEmbeddingCache(tmp_path))
    original = OperationIndex(build_original_graph(ARCHIVE), vectors)
    call = ToolCall(id="call-1", name="expand_ref", arguments=ARGUMENTS)
    # The last argument builds the list of P3's retriever tool, which is not called here.
    assert tuple(answer) == tuple(answer_call(call, ("expand_ref",), original, str))


def test_component_no_hop_of_which_fits_keeps_its_references_and_the_keys_beside_them(answer):
    kept = [reference("Record")["$ref"], BESIDE_THE_REFERENCE, reference("Owner")["$ref"]]
    assert ([text for text in kept if text not in answer.text], answer.is_error) == ([], False)
