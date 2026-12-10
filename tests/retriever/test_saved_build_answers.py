"""A retriever loaded from a saved build answers every public call as the one that was saved, and loading builds
nothing.

The saved retriever is the oracle of the loaded one, so each case compares the two answers, and names a text the answer
must hold, taken from the document, so two empty answers do not pass. The cases are one per public call, and
a second of a call only where its arguments read another saved structure.

The sets are of the bundled CRD class (an install stream with a document of another kind, which is skipped, and a file)
and of the bundled CycloneDX class (two SBOMs, whose dependencies are links). Their files are deleted before the load. A
set of cookbooks has two primary unit types.

What load reads rather than derives is seen by changing one part, its hash brought up to date: a load that derived the
structure from another part would not show the change.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from document_set_fixtures import write_document, write_stream
from matching_fixtures import RecordingEmbedder, count
from saved_build_fixtures import (
    ADD_PET,
    LIST_OWNERS,
    LIST_PETS,
    PET,
    PETS_TEXT,
    QUERY,
    NamedEmbedder,
    read_parts,
    rewrite,
)
from test_depth_refusals import describe, link
from test_several_primary_types import COOKBOOK, NO_TECHNIQUES, SEVERAL_TYPES_MAPPING, bind

from jsonrag.known_retrievers import CycloneDX15Retriever, KubernetesCRDV1Retriever
from jsonrag.openapi_retrievers import OpenAPI30Retriever

GADGETS = "specs/gadgets.json"
GADGET_ROOT = f"{GADGETS}#/spec/versions/0/schema/openAPIV3Schema"
GADGET_SIZE = f"{GADGET_ROOT}/properties/spec/properties/size"
CONFIG_MAP = {"apiVersion": "v1", "kind": "ConfigMap", "metadata": {"name": "settings"}, "data": {"mode": "fast"}}

APPS = "specs/apps.json"
LIBS = "specs/libs.json"
APPS_OPENSSL = f"{APPS}#/components/0"
APPS_CURL = f"{APPS}#/components/1"
LIBS_OPENSSL = f"{LIBS}#/components/0"
LIBS_GIT = f"{LIBS}#/components/1"

LOAD_IN_A_NEW_PROCESS = """
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from saved_build_fixtures import QUERY, NamedEmbedder
from jsonrag.openapi_retrievers import OpenAPI30Retriever
retriever = OpenAPI30Retriever.load(sys.argv[2], embedder=NamedEmbedder(), cache_directory=Path(sys.argv[3]))
print(json.dumps(retriever.retrieve(QUERY).text))
"""


def describe_crd(kind, field):
    """A CustomResourceDefinition of one version whose spec has one integer field."""
    plural = f"{kind.lower()}s"
    size = {"type": "integer", "description": f"The {field} of the {kind.lower()}."}
    schema = {"type": "object", "properties": {"spec": {"type": "object", "properties": {field: size}}}}
    return {
        "apiVersion": "apiextensions.k8s.io/v1",
        "kind": "CustomResourceDefinition",
        "metadata": {"name": f"{plural}.example.com"},
        "spec": {
            "group": "example.com",
            "names": {"kind": kind, "listKind": f"{kind}List", "plural": plural, "singular": kind.lower()},
            "scope": "Namespaced",
            "versions": [{"name": "v1", "served": True, "storage": True, "schema": {"openAPIV3Schema": schema}}],
        },
    }


def describe_sbom(dependent):
    """An SBOM of openssl and one component that depends on it."""
    components = [
        {"type": "library", "bom-ref": "pkg:openssl", "name": "openssl", "version": "3.0.1"},
        {"type": "application", "bom-ref": f"pkg:{dependent}", "name": dependent, "version": "2.1.0"},
    ]
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "components": components,
        "dependencies": [{"ref": f"pkg:{dependent}", "dependsOn": ["pkg:openssl"]}],
    }


RANKED_BUILD = {"whole_document": False, "rest_unit": False, "result_cap": 10}
# Load takes no rest_unit: the rest-of-document unit is in the saved build or it is not.
RANKED_LOAD = {"whole_document": False, "result_cap": 10}


def build_and_load(retriever_class, directory, document, build_settings=None, load_settings=None):
    """The retriever built from the document, the one loaded from its saved build, and the file."""
    path = directory / "saved"
    built = retriever_class(document, **(build_settings or {}))
    built.save(path)
    shutil.rmtree(directory / "specs", ignore_errors=True)
    return SimpleNamespace(built=built, loaded=retriever_class.load(path, **(load_settings or {})), path=path)


def build_set_and_load(retriever_class, directory, write, build_settings=None, load_settings=None):
    """The same for a set whose files `write` writes under specs/ and lists; they are gone when the file is loaded."""
    (directory / "specs").mkdir()
    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(directory)
        return build_and_load(retriever_class, directory, write(), build_settings, load_settings)


@pytest.fixture(scope="module")
def pets(tmp_path_factory):
    return build_and_load(OpenAPI30Retriever, tmp_path_factory.mktemp("pets"), PETS_TEXT)


@pytest.fixture(scope="module")
def crds(tmp_path_factory):
    def write():
        return [
            write_stream("install.yaml", CONFIG_MAP, describe_crd("Widget", "replicas")),
            write_document("gadgets.json", describe_crd("Gadget", "size")),
        ]

    # A ranked list, so retrieve names the gadget's unit (spec Behaviour 3 puts the whole document first).
    return build_set_and_load(
        KubernetesCRDV1Retriever, tmp_path_factory.mktemp("crds"), write, RANKED_BUILD, RANKED_LOAD
    )


@pytest.fixture(scope="module")
def sboms(tmp_path_factory):
    def write():
        return [write_document("apps.json", describe_sbom("curl")), write_document("libs.json", describe_sbom("git"))]

    return build_set_and_load(CycloneDX15Retriever, tmp_path_factory.mktemp("sboms"), write)


@pytest.fixture(scope="module")
def cookbooks(tmp_path_factory):
    directory = tmp_path_factory.mktemp("cookbooks")

    def write():
        return [write_document("weeknight.json", COOKBOOK), write_document("recipes.json", NO_TECHNIQUES)]

    return build_set_and_load(bind(directory, "several", SEVERAL_TYPES_MAPPING), directory, write)


def ask_both(pair, call, arguments):
    """The answer of the loaded retriever and that of the built one."""
    return getattr(pair.loaded, call)(**arguments), getattr(pair.built, call)(**arguments)


@pytest.mark.parametrize(
    ("call", "arguments", "named"),
    [
        pytest.param("retrieve", {"query": QUERY}, "/owners", id="retrieve"),
        pytest.param("retrieve", {"query": QUERY, "budget": 400}, "/owners", id="retrieve-under-a-budget"),
        pytest.param("get", {"pointer": LIST_PETS}, "List every pet", id="get-a-unit"),
        pytest.param("get", {"pointer": PET}, "email", id="get-a-node-rendered-when-asked"),
        pytest.param("expand", {"pointer": PET, "depth": 1}, "owner", id="expand"),
        pytest.param("search", {"keyword": "owner"}, LIST_OWNERS, id="search"),
        pytest.param("search_arguments", {"arguments": {"keyword": "kennel"}}, LIST_PETS, id="search_arguments"),
        pytest.param("aggregate", {"group": "x-team"}, "kennel", id="aggregate"),
        pytest.param("aggregate_arguments", {"arguments": {"group": "x-team"}}, "desk", id="aggregate_arguments"),
        pytest.param("find_pointers", {"jsonpath": "$..operationId"}, f"{ADD_PET}/operationId", id="find_pointers"),
        pytest.param("search_options", {}, "x-team", id="search_options"),
        pytest.param("list_values", {"key": "x-team"}, "kennel", id="list_values"),
        pytest.param("tool_specs", {}, "find_operations", id="tool_specs"),
        pytest.param(
            "call_tool", {"name": "find_operations", "arguments": {"query": QUERY}}, "/owners", id="measured-tool"
        ),
        pytest.param("call_tool", {"name": "search", "arguments": {"keyword": "owner"}}, LIST_OWNERS, id="schema-tool"),
        pytest.param(
            "call_tool",
            {"name": "get", "arguments": {"pointer": "/paths/~1cats"}},
            "is_error=True",
            id="tool-call-refused",
        ),
    ],
)
def test_loaded_openapi_retriever_answers_as_the_built_one(pets, call, arguments, named):
    loaded, built = ask_both(pets, call, arguments)
    assert loaded == built
    assert named in repr(loaded)


def test_loaded_retriever_has_the_saved_unit_graph(pets):
    assert pets.loaded.graph == pets.built.graph


def test_loaded_retriever_has_the_saved_card(pets):
    assert (pets.loaded.card, "Adoption Desk" in pets.loaded.card) == (pets.built.card, True)


def test_loaded_retriever_has_the_saved_coercions(pets, list_coercions):
    assert list_coercions(pets.loaded) == [
        (f"{LIST_PETS}/cache", {"ttl": 60}, "omitted"),
        (f"{LIST_PETS}/parameters/0/required", "false", False),
    ]


def test_loaded_retriever_has_every_saved_diagnostic_in_order(pets):
    assert list(pets.loaded.diagnostics) == list(pets.built.diagnostics)


def test_loaded_retriever_of_a_document_given_alone_has_skipped_nothing(pets):
    assert pets.loaded.skipped == ()


@pytest.mark.parametrize(
    ("call", "arguments", "named"),
    [
        pytest.param("retrieve", {"query": "the size of a gadget"}, GADGET_ROOT, id="retrieve"),
        pytest.param("get", {"pointer": GADGET_SIZE}, "The size of the gadget.", id="get"),
        pytest.param("expand", {"pointer": GADGET_ROOT}, "The size of the gadget.", id="expand"),
        pytest.param("search", {"keyword": "gadget"}, GADGET_ROOT, id="search"),
        pytest.param("aggregate", {"group": "type"}, "integer", id="aggregate"),
        pytest.param("find_pointers", {"jsonpath": "$.spec.names.kind"}, f"{GADGETS}#/spec/names/kind", id="pointers"),
        pytest.param("search_options", {}, "plural", id="search_options"),
        pytest.param("list_values", {"key": "plural"}, "widgets", id="list_values"),
        pytest.param("tool_specs", {}, "search_options", id="tool_specs"),
        pytest.param(
            "call_tool",
            {"name": "get", "arguments": {"pointer": GADGET_SIZE}, "schema": True},
            "The size of the gadget.",
            id="tool",
        ),
    ],
)
def test_loaded_set_of_crds_answers_as_the_built_one(crds, call, arguments, named):
    loaded, built = ask_both(crds, call, arguments)
    assert loaded == built
    assert named in repr(loaded)


def test_loaded_set_lists_the_saved_skipped_documents(crds):
    assert (crds.loaded.skipped, [entry.found for entry in crds.loaded.skipped]) == (crds.built.skipped, ["ConfigMap"])


def test_loaded_set_has_the_saved_card(crds):
    assert (crds.loaded.card, crds.loaded.card.strip() != "") == (crds.built.card, True)


def test_loaded_set_has_every_saved_diagnostic_in_order(crds):
    assert list(crds.loaded.diagnostics) == list(crds.built.diagnostics)


@pytest.mark.parametrize(
    ("arguments", "linked"),
    [
        pytest.param({"links_to": APPS_OPENSSL}, [APPS_CURL], id="links-to-the-first-documents-openssl"),
        pytest.param({"links_to": LIBS_OPENSSL}, [LIBS_GIT], id="links-to-the-second-documents-openssl"),
        pytest.param({"linked_from": LIBS_GIT}, [LIBS_OPENSSL], id="linked-from-a-unit-of-the-second"),
    ],
)
def test_loaded_set_of_sboms_follows_the_saved_links(sboms, arguments, linked):
    loaded, built = ask_both(sboms, "search", arguments)
    assert loaded == built
    assert [hit.pointer for hit in loaded] == linked


@pytest.mark.parametrize(
    ("types", "pointers"),
    [
        pytest.param(
            ["technique"],
            {"specs/weeknight.json#/techniques/braising", "specs/weeknight.json#/techniques/searing"},
            id="the-further-type",
        ),
        pytest.param(
            ["recipe"],
            {
                "specs/weeknight.json#/recipes/green-curry",
                "specs/weeknight.json#/recipes/risotto",
                "specs/recipes.json#/recipes/green-curry",
                "specs/recipes.json#/recipes/risotto",
            },
            id="the-first-type",
        ),
    ],
)
def test_loaded_set_of_two_primary_types_ranks_the_type_asked_for(cookbooks, types, pointers):
    loaded, built = ask_both(cookbooks, "retrieve", {"query": "slow cooking", "types": types})
    assert loaded == built
    assert {result.pointers[0] for result in loaded.results} == pointers


def test_loaded_retriever_of_a_document_with_no_unit_counts_none(tmp_path):
    text = json.dumps({"openapi": "3.0.3", "info": {"title": "Empty", "version": "1.0.0"}, "paths": {}})
    assert build_and_load(OpenAPI30Retriever, tmp_path, text).loaded.aggregate().units == 0


def test_file_saved_by_a_loaded_retriever_has_the_parts_it_was_loaded_from(pets, tmp_path):
    pets.loaded.save(tmp_path / "again")
    assert read_parts(tmp_path / "again") == read_parts(pets.path)


def test_loaded_retriever_answers_for_a_render_nested_about_200_containers_deep(tmp_path):
    # Each of the 100 schemas is a property of the one before, two containers a schema once the references are inlined.
    schemas = {f"Link{number}": {"type": "object", "properties": {"next": link(number + 1)}} for number in range(99)}
    schemas["Link99"] = {"type": "string", "description": "The last link"}
    pair = build_and_load(OpenAPI30Retriever, tmp_path, json.dumps(describe("3.0.3", schemas, answer=link(0))))
    answers = [ask_both(pair, call, {"pointer": "/paths/~1chains/get"}) for call in ("get", "expand")]
    assert [loaded for loaded, _ in answers] == [built for _, built in answers]
    assert ["The last link" in loaded.text for loaded, _ in answers] == [True, True]


@pytest.fixture(scope="module")
def saved_pets(tmp_path_factory):
    """PETS built with the named embedder and saved, and the arguments that built it."""
    directory = tmp_path_factory.mktemp("saved-pets")
    arguments = {"embedder": NamedEmbedder(), "cache_directory": directory / "cache"}
    built = OpenAPI30Retriever(PETS_TEXT, **arguments)
    built.save(directory / "saved")
    return SimpleNamespace(built=built, path=directory / "saved", arguments=arguments)


@pytest.fixture(scope="module")
def saved_ranked_pets(tmp_path_factory):
    """PETS built with the named embedder and the ranked-list settings, and saved."""
    directory = tmp_path_factory.mktemp("saved-ranked-pets")
    arguments = {"embedder": NamedEmbedder(), "cache_directory": directory / "cache"}
    built = OpenAPI30Retriever(PETS_TEXT, **arguments, **RANKED_BUILD)
    built.save(directory / "saved")
    return SimpleNamespace(built=built, path=directory / "saved")


@pytest.fixture
def recorded(saved_ranked_pets, tmp_path):
    """A retriever loaded with a recording embedder and an empty cache, and that embedder."""
    embedder = RecordingEmbedder(NamedEmbedder())
    # A ranked list, so retrieve embeds its query (spec Behaviour 3 puts the whole document first).
    loaded = OpenAPI30Retriever.load(
        saved_ranked_pets.path, embedder=embedder, cache_directory=tmp_path / "empty", **RANKED_LOAD
    )
    return SimpleNamespace(loaded=loaded, embedder=embedder)


def test_load_embeds_no_text(recorded):
    assert recorded.embedder.calls == []


def test_query_of_a_loaded_retriever_is_all_the_callers_embedder_is_given(recorded):
    recorded.loaded.retrieve(QUERY)
    assert (recorded.embedder.list_texts("query"), recorded.embedder.list_texts("document")) == ([QUERY], [])


@pytest.mark.parametrize(
    ("part", "old", "new", "call", "arguments", "read"),
    [
        pytest.param(
            "documents/0/renders.json",
            b"List every pet",
            b"Lost every pet",
            "get",
            {"pointer": LIST_PETS},
            "Lost every pet",
            id="default-renders",
        ),
        pytest.param(
            "documents/0/leaves.sqlite",
            b"kennel",
            b"kernel",
            "list_values",
            {"key": "x-team"},
            "kernel",
            id="leaf-table",
        ),
        # The class refuses a document of version 9.0.3, so a load that validated it would raise.
        pytest.param(
            "documents/0/document.json", b"3.0.3", b"9.0.3", "get", {"pointer": "/openapi"}, "9.0.3", id="document"
        ),
        # `pxst` is no method, so a load that derived the units would find two.
        pytest.param(
            "documents/0/document.json", b'"post"', b'"pxst"', "aggregate", {}, "units=3", id="units-of-the-document"
        ),
    ],
)
def test_load_reads_the_part_rather_than_deriving_it(saved_pets, tmp_path, part, old, new, call, arguments, read):
    content = read_parts(saved_pets.path)[part]
    assert old in content
    changed = rewrite(saved_pets.path, tmp_path / "changed", {part: content.replace(old, new)}, rehash=True)
    loaded = OpenAPI30Retriever.load(changed, **saved_pets.arguments)
    assert read in repr(getattr(loaded, call)(**arguments))


def test_load_reads_the_card_rather_than_writing_it(saved_pets, tmp_path):
    changed = rewrite(saved_pets.path, tmp_path / "changed", {"card.txt": b"A card of another hand"}, rehash=True)
    assert OpenAPI30Retriever.load(changed, **saved_pets.arguments).card == "A card of another hand"


def test_load_takes_the_path_as_text(saved_pets):
    assert OpenAPI30Retriever.load(str(saved_pets.path), **saved_pets.arguments).card == saved_pets.built.card


@pytest.mark.parametrize(
    "options",
    [
        pytest.param({"budget": 400}, id="budget"),
        pytest.param({"ranking": "dense"}, id="dense-ranking"),
        pytest.param({"ranking": "hybrid"}, id="hybrid-ranking"),
    ],
)
def test_load_takes_the_option_as_the_constructor_does(saved_pets, options):
    loaded = OpenAPI30Retriever.load(saved_pets.path, **saved_pets.arguments, **options)
    built = OpenAPI30Retriever(PETS_TEXT, **saved_pets.arguments, **options)
    assert loaded.retrieve(QUERY) == built.retrieve(QUERY)


def test_budget_given_to_load_caps_the_context(saved_pets):
    # The render of listOwners alone is over 500 tokens, so the default list is over 400.
    loaded = OpenAPI30Retriever.load(saved_pets.path, **saved_pets.arguments, budget=400)
    assert (loaded.retrieve(QUERY).tokens <= 400, saved_pets.built.retrieve(QUERY).tokens > 400) == (True, True)


def test_load_refuses_a_budget_below_the_card_naming_its_tokens(saved_pets):
    with pytest.raises(ValueError, match=rf"\b{count(saved_pets.built.card)}\b"):
        OpenAPI30Retriever.load(saved_pets.path, **saved_pets.arguments, budget=1)


def test_new_process_gets_the_same_context_from_the_file(saved_pets, tmp_path):
    # The new process is given the saved file and an empty cache directory, not the document.
    arguments = [str(Path(__file__).parent), str(saved_pets.path), str(tmp_path)]
    completed = subprocess.run(
        [sys.executable, "-c", LOAD_IN_A_NEW_PROCESS, *arguments], capture_output=True, text=True, check=False
    )
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout) == saved_pets.built.retrieve(QUERY).text
