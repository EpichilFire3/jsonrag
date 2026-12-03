"""Two limits of the view texts that are kept on purpose: the embedder, not the retriever, cuts a long text, and a parameter
referenced outside the component sections is named like any other (core-promotion spec, requirement 83).

The texts are read from a recording embedder, the external boundary. Each view text holds a line of its operation's method
and path.
"""

import json

from matching_fixtures import RecordingEmbedder, hello, read

from jsonrag import OpenAPI30Retriever


def list_view_texts(embedder, directory, paths):
    """The view texts a build over the paths gives the embedder."""
    document = {"openapi": "3.0.3", "info": {"title": "Pets", "version": "1.0.0"}, "paths": paths}
    recorder = RecordingEmbedder(embedder)
    OpenAPI30Retriever(json.dumps(document), embedder=recorder, cache_directory=directory)
    return recorder.list_texts("document")


def test_embedder_is_given_view_texts_longer_than_its_limit_whole(hash_embedder, tmp_path):
    # The hash embedder reads 512 tokens.
    texts = list_view_texts(hash_embedder, tmp_path, {"/pets": read("listPets", "List every pet", words=1000)})
    assert max(text.count("hello") for text in texts) == 1000
    assert any(hello(1000) in text for text in texts)


def test_parameter_referenced_outside_the_components_is_named_in_a_view(hash_embedder, tmp_path):
    done = {"200": {"description": "Done"}}
    zebra = {"name": "zebra", "in": "query", "schema": {"type": "string"}}
    paths = {
        "/pets": {"get": {"parameters": [zebra], "responses": done}},
        "/owners": {"get": {"parameters": [{"$ref": "#/paths/~1pets/get/parameters/0"}], "responses": done}},
    }
    texts = list_view_texts(hash_embedder, tmp_path, paths)
    assert any("zebra" in text for text in texts if "GET /owners" in text)
