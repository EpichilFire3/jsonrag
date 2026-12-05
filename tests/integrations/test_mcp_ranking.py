"""The MCP server's `--ranking` option, which takes "hybrid", "dense" or "lexical": a server started with
`--ranking lexical` serves a retriever that embeds nothing.

A child process has no fake default embedder, so it is given a caller's class, RefusingRetriever, in a module written
beside the document. Its embedder raises at the first text it is asked to embed, and the module replaces the default
embedder's loader with one that raises too; both errors carry REFUSED. A run whose stderr announces the build and holds
no REFUSED embedded nothing and loaded no model. The dense, hybrid and default runs embed, so their stderr holds it.

start_retriever, which the command line calls, is checked in this process too, on a document and on a saved lexical
build, with each load of the default embedder kept in a list.
"""

from types import SimpleNamespace

import pytest
from mcp_fixtures import run_server, saved_builds

from jsonrag import OpenAPI30Retriever
from jsonrag import retriever as product_retriever
from jsonrag.integrations.mcp import start_retriever

REFUSED = "REFUSED-BY-THE-RANKING-TEST"
REFUSING_CLASS = "refusing_retrievers:RefusingRetriever"
REFUSING_MODULE = f'''"""A caller's class whose embedder refuses to embed, with no default embedder to load."""

from pathlib import Path

from saved_build_fixtures import NamedEmbedder

from jsonrag import OpenAPI30Retriever
from jsonrag import retriever as product_retriever


class EmbeddingRefused(Exception):
    """What the embedder and the default loader raise."""


class RefusingEmbedder(NamedEmbedder):
    def embed(self, texts, mode):
        raise EmbeddingRefused("{REFUSED}: the embedder was asked for texts")


def refuse_to_load(*arguments, **options):
    raise EmbeddingRefused("{REFUSED}: the default embedder was loaded")


product_retriever.load_default_embedder = refuse_to_load

OWN = {{"embedder": RefusingEmbedder(), "cache_directory": Path(__file__).parent / "vectors"}}


class RefusingRetriever(OpenAPI30Retriever):
    def __init__(self, document, **options):
        super().__init__(document, **{{**options, **OWN}})
'''


@pytest.fixture(scope="module")
def refusing(tmp_path_factory):
    """A directory a caller runs the server in: the module of RefusingRetriever and PETS."""
    directory = tmp_path_factory.mktemp("refusing")
    (directory / "refusing_retrievers.py").write_text(REFUSING_MODULE, encoding="utf-8")
    (directory / "pets.json").write_text(saved_builds.PETS_TEXT, encoding="utf-8")
    return directory


@pytest.mark.parametrize(
    ("flags", "is_embedded"),
    [
        pytest.param(("--ranking", "lexical"), False, id="lexical-embeds-nothing"),
        pytest.param(("--ranking", "dense"), True, id="dense-embeds"),
        pytest.param(("--ranking", "hybrid"), True, id="hybrid-embeds"),
        pytest.param((), True, id="default-embeds"),
    ],
)
def test_server_embeds_view_texts_unless_started_with_ranking_lexical(refusing, flags, is_embedded):
    completed = run_server(REFUSING_CLASS, "pets.json", *flags, cwd=refusing)
    assert ("building" in completed.stderr.lower(), REFUSED in completed.stderr) == (True, is_embedded), (
        completed.stderr
    )


@pytest.mark.parametrize(
    "value", [pytest.param("sparse", id="unknown-value"), pytest.param("LEXICAL", id="wrong-case")]
)
def test_server_refuses_a_ranking_outside_the_three(refusing, value):
    completed = run_server(REFUSING_CLASS, "pets.json", "--ranking", value, cwd=refusing)
    assert (completed.returncode != 0, completed.stdout) == (True, ""), completed.stderr


@pytest.fixture(scope="module")
def lexical_sources(tmp_path_factory):
    """PETS as a document and as a saved build made with the lexical ranking."""
    directory = tmp_path_factory.mktemp("lexical-sources")
    document = directory / "pets.json"
    document.write_text(saved_builds.PETS_TEXT, encoding="utf-8")
    OpenAPI30Retriever(saved_builds.PETS_TEXT, cache_directory=directory / "vectors", ranking="lexical").save(
        directory / "pets.saved"
    )
    return SimpleNamespace(document=document, saved=directory / "pets.saved")


@pytest.fixture
def default_loads(hash_embedder, monkeypatch):
    """Every load of the default embedder, kept in the list returned. A load gets the hash embedder."""
    loads = []

    def load(*arguments, **options):
        loads.append((arguments, options))
        return hash_embedder

    monkeypatch.setattr(product_retriever, "load_default_embedder", load)
    return loads


@pytest.mark.parametrize("source", [pytest.param("document", id="document"), pytest.param("saved", id="saved-build")])
def test_lexical_start_loads_no_embedding_model(lexical_sources, default_loads, source):
    retriever = start_retriever(OpenAPI30Retriever, str(getattr(lexical_sources, source)), None, ranking="lexical")
    retriever.retrieve(saved_builds.QUERY)
    assert default_loads == []
