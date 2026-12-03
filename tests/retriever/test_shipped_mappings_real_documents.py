"""The four shipped mappings build real documents of their formats and answer retrieve, search, get and aggregate
(generalization spec, Behaviour 11, requirement 14, Verification; ticket #139 criteria 1 and 6), in the real-data tier.

The documents: the 20 Postman collections (two refused as written, built with the fixes their refusal proposes), two
SBOMs, two SARIF logs, and the three Kubernetes files as one set of 10 CRDs and 10,227 field units (Verification). The
Postman and SARIF classes are bound to the caller's metaschema files, which the package does not bundle (criterion 6);
the test also checks that no bundled file is either of them. Expected counts are read from the raw files with code that
imports nothing of the product, or are the spec's own figures. Every build passes the hash embedder and a temporary
cache, so no model loads. These tests run only with --realdata.
"""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from computed_answer_gold import find_leaf_unit_field
from shipped_fixtures import (
    COLLECTION_SUFFIX,
    POSTMAN_COLLECTIONS,
    POSTMAN_METASCHEMA,
    REFUSED_COLLECTIONS,
    SARIF_LOGS,
    SARIF_METASCHEMA,
    SBOMS,
    bind_caller_classes,
    count_request_items,
    first_request_position,
    is_definition,
    read_json,
    read_stream,
    read_definitions,
    workload_paths,
)

from jsonrag import codegen
from jsonrag.known_retrievers import CycloneDX15Retriever, KubernetesCRDV1Retriever
from jsonrag.validation import DocumentRefused

pytestmark = pytest.mark.realdata

BUNDLED_METASCHEMAS = Path(codegen.__file__).parent / "metaschemas"


@pytest.fixture(scope="module")
def main_checkout(corpus_root):
    return corpus_root.parents[2]


@pytest.fixture(scope="module")
def caller_classes(main_checkout, tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        classes = bind_caller_classes(main_checkout, tmp_path_factory.mktemp("caller-project"), patch)
        yield classes
        classes.forget()


@pytest.fixture(scope="module")
def build(tmp_path_factory, make_hash_embedder):
    """Build a document or a set with the hash embedder and a temporary cache, with whatever options a test passes."""
    cache = tmp_path_factory.mktemp("shipped-embedding-cache")

    def construct(retriever_class, document, **options):
        return retriever_class(document, embedder=make_hash_embedder(), cache_directory=cache, **options)

    return construct


def list_collections(main_checkout):
    return sorted((main_checkout / POSTMAN_COLLECTIONS).glob(f"*{COLLECTION_SUFFIX}"))


def list_proposed_fixes(refusal):
    return [failure.fix for failure in refusal.failures if failure.fix is not None]


def test_shipped_postman_mapping_builds_18_collections_and_refuses_the_two_named(build, caller_classes, main_checkout):
    collections = list_collections(main_checkout)
    refused = []
    for path in collections:
        try:
            build(caller_classes.postman, path)
        except DocumentRefused:
            refused.append(path.name)
    assert (len(collections), sorted(refused)) == (20, sorted(REFUSED_COLLECTIONS))


@pytest.mark.parametrize("name", [pytest.param(name, id=name.split("__")[0]) for name in REFUSED_COLLECTIONS])
def test_refused_collection_builds_with_shipped_mapping_once_its_fixes_are_approved(
    build, caller_classes, main_checkout, name
):
    path = main_checkout / POSTMAN_COLLECTIONS / name
    with pytest.raises(DocumentRefused) as refusal:
        build(caller_classes.postman, path)
    retriever = build(caller_classes.postman, path, fixes=list_proposed_fixes(refusal.value))
    # The units under the top-level items are the request items, folders walked (requirement 55: a folder holding
    # primary units counts in each of them).
    assert retriever.aggregate(jsonpath="$.item[*]").units == count_request_items(read_json(path)["item"])


@pytest.mark.parametrize("position", [pytest.param(0, id="keycloak"), pytest.param(1, id="juice-shop")])
def test_bundled_cyclonedx_class_builds_a_real_sbom_with_one_unit_per_component(build, main_checkout, position):
    path = main_checkout / SBOMS[position]
    retriever = build(CycloneDX15Retriever, path)
    assert retriever.aggregate(jsonpath="$.components[*]").units == len(read_json(path)["components"])


@pytest.mark.parametrize("position", [pytest.param(0, id="tslint"), pytest.param(1, id="cwe")])
def test_caller_sarif_class_builds_a_real_log_with_one_unit_per_result(build, caller_classes, main_checkout, position):
    path = main_checkout / SARIF_LOGS[position]
    retriever = build(caller_classes.sarif, path)
    results = sum(len(run.get("results") or []) for run in read_json(path)["runs"])
    assert retriever.aggregate(jsonpath="$.runs[*].results[*]").units == results


@pytest.fixture(scope="module")
def crd_set(build, main_checkout):
    """The three Kubernetes files as one set, built by the bundled class."""
    return build(KubernetesCRDV1Retriever, workload_paths(main_checkout))


def test_crd_set_of_the_three_files_holds_ten_crds(crd_set):
    assert len(crd_set.find_pointers("$.spec.names.kind")) == 10


def test_crd_set_of_the_three_files_holds_10227_field_units(crd_set):
    # Verification: "build as one set that holds their 10 CRDs and 10,227 field units"; with no selection aggregate
    # counts every unit of the primary types, and the field is the CRD mapping's only one.
    assert crd_set.aggregate().units == 10_227


def test_crd_set_lists_every_other_document_of_the_three_files_as_skipped(crd_set, main_checkout):
    # Requirement 14: "it holds every CRD of the file and lists every other document as skipped". Ruling: an empty
    # document of a stream is no document, so it is not counted.
    others = [
        document
        for path in workload_paths(main_checkout)
        for document in read_stream(path)
        if document is not None and not is_definition(document)
    ]
    assert len(crd_set.skipped) == len(others)


def first_with_results(main_checkout):
    """The first of the two SARIF logs whose first run has a result, with that log."""
    for relative in SARIF_LOGS:
        path = main_checkout / relative
        log = read_json(path)
        if log["runs"][0].get("results"):
            return path, log
    pytest.fail("neither SARIF log has a result in its first run")


@pytest.fixture(scope="module")
def representatives(build, caller_classes, main_checkout, crd_set):
    """One built retriever per format, with a place the test searches, the hits expected there, the aggregation it asks
    and the count expected, read from the raw files or the spec."""
    collection = next(path for path in list_collections(main_checkout) if path.name not in REFUSED_COLLECTIONS)
    sbom = main_checkout / SBOMS[0]
    sarif_path, sarif_log = first_with_results(main_checkout)
    items = read_json(collection)["item"]
    request_position = first_request_position(items)
    if request_position is None:
        pytest.fail(f"{collection.name} holds no request item")
    # A folder holding request items counts in each of them (requirement 55), so the search is at a request item, which
    # is a hit itself; the aggregation counts the request items under the top-level items, folders walked.
    request_path = "".join(f".item[{position}]" for position in request_position)
    request_pointer = "".join(f"/item/{position}" for position in request_position)
    crd_path, crd_pointer = find_leaf_unit_field(read_definitions(main_checkout))
    return {
        "postman": SimpleNamespace(
            retriever=build(caller_classes.postman, collection),
            jsonpath=f"${request_path}",
            hits=[request_pointer],
            aggregate={"jsonpath": "$.item[*]"},
            units=count_request_items(items),
        ),
        "cyclonedx": SimpleNamespace(
            retriever=build(CycloneDX15Retriever, sbom),
            jsonpath="$.components[0]",
            hits=["/components/0"],
            aggregate={"jsonpath": "$.components[*]"},
            units=len(read_json(sbom)["components"]),
        ),
        "sarif": SimpleNamespace(
            retriever=build(caller_classes.sarif, sarif_path),
            jsonpath="$.runs[0].results[0]",
            hits=["/runs/0/results/0"],
            aggregate={"jsonpath": "$.runs[*].results[*]"},
            units=sum(len(run.get("results") or []) for run in sarif_log["runs"]),
        ),
        # A field unit that holds no other field unit is a hit itself (requirement 55); its place is unique in the set.
        "crd": SimpleNamespace(
            retriever=crd_set,
            jsonpath=crd_path,
            hits=[crd_pointer],
            aggregate={},
            units=10_227,
        ),
    }


FORMATS = ["postman", "cyclonedx", "sarif", "crd"]


@pytest.mark.parametrize("name", FORMATS)
def test_real_document_ranks_the_top_10_primary_units_in_retrieve(representatives, name):
    retriever = representatives[name].retriever
    context = retriever.retrieve("which fields are required")
    assert len(context.results) == min(10, retriever.aggregate().units)


@pytest.mark.parametrize("name", FORMATS)
def test_real_document_get_returns_the_unit_retrieve_ranked_first(representatives, name):
    retriever = representatives[name].retriever
    first = retriever.retrieve("which fields are required").results[0].pointers[0]
    assert retriever.get(first).pointer == first


@pytest.mark.parametrize("name", FORMATS)
def test_real_document_search_by_place_finds_the_unit_there(representatives, name):
    representative = representatives[name]
    hits = representative.retriever.search(jsonpath=representative.jsonpath)
    # A set's hit is `<document>#<pointer>`; the pointer inside the document is compared.
    assert sorted(hit.pointer.rpartition("#")[2] for hit in hits) == representative.hits


@pytest.mark.parametrize("name", FORMATS)
def test_real_document_aggregate_counts_the_units_of_a_place(representatives, name):
    representative = representatives[name]
    assert representative.retriever.aggregate(**representative.aggregate).units == representative.units


@pytest.mark.parametrize(
    "relative", [pytest.param(POSTMAN_METASCHEMA, id="postman-2.1"), pytest.param(SARIF_METASCHEMA, id="sarif-2.1.0")]
)
def test_metaschema_whose_licence_forbids_redistribution_is_not_bundled(main_checkout, relative):
    caller_file = main_checkout / relative
    content = caller_file.read_bytes()
    identifier = {json.loads(content).get(key) for key in ("$id", "id")} - {None}
    bundled = [path for path in BUNDLED_METASCHEMAS.rglob("*") if path.is_file()]
    same_bytes = [path.name for path in bundled if path.read_bytes() == content]
    same_identifier = [
        path.name
        for path in bundled
        if path.suffix == ".json" and {json.loads(path.read_bytes()).get(key) for key in ("$id", "id")} & identifier
    ]
    assert (same_bytes, same_identifier) == ([], [])
