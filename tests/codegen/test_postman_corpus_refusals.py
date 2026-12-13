"""The real Postman collections against the Postman metaschema, in the real-data tier: which are refused, what a refusal
lists, and that a refused collection builds with the fixes its refusal proposes.

The class is one codegen writes for this test: the Postman metaschema with the test project's own mapping, whose units
are the collection's top-level items and which accepts any version. The metaschema and the 20 collections are read by
absolute path (the metaschema is the file the download command leaves) and never copied into the repository. Every build passes the hash embedder and a
temporary cache, so no model loads. These tests run only with --realdata.
"""

import json

import pytest
from failing_books import ALLOWED_TYPES, list_mappings, read_applications
from proposed_fixes import list_proposed_fixes

from jsonrag.codegen import write_retrievers
from jsonrag.metaschema_files import metaschema_directory
from jsonrag.validation import DocumentRefused

pytestmark = pytest.mark.realdata

# The file `python -m jsonrag.download_metaschemas` leaves in the metaschema directory, an absolute path.
POSTMAN_METASCHEMA = metaschema_directory() / "postman-2.1.0-collection.json"
COLLECTION_SUFFIX = ".postman_collection.json"
TEAMCENTER = "Krusty84__Teamcenter_REST_API.postman_collection.json"
DECODABLE = "decodableco__decodable-apis.postman_collection.json"


@pytest.fixture
def collections_directory(corpus_root):
    """The directory of the 20 Postman collections, beside files that are not collections."""
    return corpus_root / "w-pm"


@pytest.fixture
def postman_class(project, import_file, kitchen_mapping):
    """The class codegen writes for the Postman metaschema the download command leaves; without that file the test
    skips, naming it."""
    if not POSTMAN_METASCHEMA.is_file():
        pytest.skip(
            f"no Postman metaschema at {POSTMAN_METASCHEMA}: run `python -m jsonrag.download_metaschemas` "
            "(ticket #199, Repeatability: real-data tests skip naming the missing file)"
        )
    project.write_text("postman.schema.json", POSTMAN_METASCHEMA.read_text(encoding="utf-8"))
    del kitchen_mapping["version"]
    kitchen_mapping["unit_types"]["recipe"]["path"] = "$.item.*"
    project.write("postman.mapping.json", kitchen_mapping)
    manifest = project.list_entries(
        {"class": "PostmanRetriever", "metaschema": "postman.schema.json", "mapping": "postman.mapping.json"}
    )
    return import_file(write_retrievers(manifest)).PostmanRetriever


@pytest.fixture
def build(postman_class, hash_embedder, tmp_path):
    """Build a collection with the hash embedder and a temporary cache, with whatever options a test passes."""
    cache = tmp_path / "embedding-cache"
    cache.mkdir()

    def construct(path, **options):
        return postman_class(path, embedder=hash_embedder, cache_directory=cache, **options)

    return construct


def refuse(build, path):
    """The refusal of a collection built without fixes."""
    with pytest.raises(DocumentRefused) as refusal:
        build(path)
    return refusal.value


def is_variable_type(pointer):
    """Whether a pointer addresses the key `type` of one of the collection's variables."""
    return pointer.startswith("/variable/") and pointer.rpartition("/")[2] == "type"


def list_variable_type_failures(refusal):
    """The failures of a refusal with the value `default` and a pointer at a variable's `type`.

    The same value at a formdata `type` is another place, so another failure, which this leaves out."""
    return [
        failure
        for failure in refusal.failures
        if failure.value == "default" and any(is_variable_type(pointer) for pointer in failure.pointers)
    ]


def test_two_of_the_20_collections_are_refused_and_the_other_18_build(build, collections_directory):
    collections = sorted(collections_directory.glob(f"*{COLLECTION_SUFFIX}"))
    refused = []
    for path in collections:
        try:
            build(path)
        except DocumentRefused:
            refused.append(path.name)
    assert (len(collections), sorted(refused)) == (20, sorted([TEAMCENTER, DECODABLE]))


def test_teamcenter_variable_type_failure_is_listed_once_with_the_count_27(build, collections_directory):
    failures = list_variable_type_failures(refuse(build, collections_directory / TEAMCENTER))
    assert [failure.count for failure in failures] == [27]
    # A failure of its own: no pointer of another place is grouped with the variables'.
    assert all(is_variable_type(pointer) for pointer in failures[0].pointers)


def test_teamcenter_failure_holds_at_most_20_pointers_each_at_the_value_as_written(
    build, collections_directory, json_pointers
):
    path = collections_directory / TEAMCENTER
    (failure,) = list_variable_type_failures(refuse(build, path))
    document = json.loads(path.read_text(encoding="utf-8"))
    written = [json_pointers.resolve(document, pointer) for pointer in failure.pointers]
    assert 1 <= len(failure.pointers) <= 20
    assert written == ["default"] * len(failure.pointers)


def test_teamcenter_failure_names_the_four_allowed_values(build, collections_directory):
    (failure,) = list_variable_type_failures(refuse(build, collections_directory / TEAMCENTER))
    assert sorted(failure.allowed) == sorted(ALLOWED_TYPES)


def test_teamcenter_failure_proposes_omitting_the_optional_key_type(build, collections_directory):
    (failure,) = list_variable_type_failures(refuse(build, collections_directory / TEAMCENTER))
    assert failure.fix.description == "omit the optional key `type`"


def test_teamcenter_refusal_converts_to_json_with_the_failure(build, collections_directory):
    refusal = refuse(build, collections_directory / TEAMCENTER)
    records = [mapping for mapping in list_mappings(json.loads(refusal.to_json())) if "count" in mapping]
    assert (27, "default") in [(record["count"], record.get("value")) for record in records]


@pytest.mark.parametrize("name", [pytest.param(TEAMCENTER, id="teamcenter"), pytest.param(DECODABLE, id="decodable")])
def test_refused_collection_builds_with_its_fixes_each_application_a_diagnostic(build, collections_directory, name):
    path = collections_directory / name
    refusal = refuse(build, path)
    retriever = build(path, fixes=list_proposed_fixes(refusal))
    # Values may be objects or lists, so the pairs are compared as lists, not sets.
    listed = [(pointer, failure.value) for failure in refusal.failures for pointer in failure.pointers]
    applications = read_applications(retriever)
    assert listed
    assert [pair for pair in listed if pair not in applications] == []


@pytest.mark.parametrize("name", [pytest.param(TEAMCENTER, id="teamcenter"), pytest.param(DECODABLE, id="decodable")])
def test_refused_collection_is_refused_again_without_its_fixes(build, collections_directory, name):
    path = collections_directory / name
    build(path, fixes=list_proposed_fixes(refuse(build, path)))
    with pytest.raises(DocumentRefused):
        build(path)
