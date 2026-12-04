"""The class the MCP server is started with, by a bare name or as `module:Class` (MVP spec, Behaviour 23, Failure 48,
Addendum 1 requirement 55).

The spec fixes what a refusal names and not its wording, so a case looks for the names alone.
"""

import importlib
import re
import sys

import pytest

import jsonrag
from jsonrag import known_retrievers
from jsonrag.integrations.mcp import ClassNotResolved, resolve_class


@pytest.fixture
def write_module(tmp_path, monkeypatch):
    """Write a caller's module where Python finds it; it is dropped from sys.modules after the test."""
    monkeypatch.syspath_prepend(str(tmp_path))
    written = []

    def write(name, text):
        (tmp_path / f"{name}.py").write_text(text, encoding="utf-8")
        importlib.invalidate_caches()
        written.append(name)

    yield write
    for name in written:
        sys.modules.pop(name, None)


@pytest.mark.parametrize("name", ["OpenAPI30Retriever", "OpenAPI31Retriever", "Swagger20Retriever"])
def test_bare_name_of_an_exported_class_resolves_to_it(name):
    assert resolve_class(name) is getattr(jsonrag, name)


@pytest.mark.parametrize(
    "name", ["CycloneDX15Retriever", "KubernetesCRDV1Retriever", "Postman21Retriever", "SARIF210Retriever"]
)
def test_bare_name_of_a_bundled_class_resolves_to_it(name):
    assert resolve_class(name) is getattr(known_retrievers, name)


def test_module_and_class_name_imports_the_callers_class(write_module):
    write_module(
        "reef_atlas_retrievers",
        "from jsonrag import OpenAPI30Retriever\n\n\nclass ReefRetriever(OpenAPI30Retriever):\n    reef = 'atoll'\n",
    )
    resolved = resolve_class("reef_atlas_retrievers:ReefRetriever")
    assert (resolved.__module__, resolved.__name__, resolved.reef) == (
        "reef_atlas_retrievers",
        "ReefRetriever",
        "atoll",
    )


@pytest.mark.parametrize(
    ("name", "named"),
    [
        pytest.param("ReefRetriever", ["ReefRetriever"], id="unknown-bare-name"),
        pytest.param("openapi30retriever", ["openapi30retriever"], id="bare-name-in-another-case"),
        pytest.param("Context", ["Context"], id="exported-but-no-retriever"),
        pytest.param(
            "no_such_reef_module:ReefRetriever", ["no_such_reef_module", "ReefRetriever"], id="no-such-module"
        ),
        pytest.param(
            "jsonrag.openapi_retrievers:ReefRetriever",
            ["jsonrag.openapi_retrievers", "ReefRetriever"],
            id="module-without-the-class",
        ),
        pytest.param("json:JSONDecoder", ["json", "JSONDecoder"], id="class-that-is-no-retriever"),
        pytest.param(":OpenAPI30Retriever", ["OpenAPI30Retriever"], id="empty-module"),
        pytest.param("jsonrag.openapi_retrievers:", ["jsonrag.openapi_retrievers"], id="empty-class"),
        pytest.param(".reef_atlas:ReefRetriever", ["reef_atlas", "ReefRetriever"], id="relative-module"),
    ],
)
def test_name_that_does_not_resolve_is_refused_naming_it(name, named):
    with pytest.raises(ClassNotResolved) as refusal:
        resolve_class(name)
    message = str(refusal.value)
    assert [part for part in named if part not in message] == [], message


@pytest.mark.parametrize(
    "place",
    [
        pytest.param(r"jsonrag|OpenAPI30Retriever", id="what-the-package-exports"),
        pytest.param(r"bundled|known_retrievers|CycloneDX15Retriever", id="the-bundled-classes"),
    ],
)
def test_refusal_of_a_bare_name_says_where_it_was_looked_for(place):
    with pytest.raises(ClassNotResolved) as refusal:
        resolve_class("ReefRetriever")
    assert re.search(place, str(refusal.value), re.IGNORECASE), str(refusal.value)


@pytest.mark.parametrize(
    ("text", "error", "message"),
    [
        pytest.param("raise ValueError('no reef charts')\n", ValueError, "no reef charts", id="own-error"),
        pytest.param(
            "import no_such_reef_dependency\n", ModuleNotFoundError, "no_such_reef_dependency", id="missing-dependency"
        ),
    ],
)
def test_error_of_the_callers_module_is_not_reworded(write_module, text, error, message):
    write_module("broken_reef_retrievers", text)
    with pytest.raises(error, match=message):
        resolve_class("broken_reef_retrievers:ReefRetriever")
