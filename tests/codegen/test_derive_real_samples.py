"""The derive command on real samples of the seven formats in the table below, in the real-data tier: it finds each
format's primary unit types, and the class built from its mapping retrieves, searches and gets units.

The metaschemas and samples are read by path from the main checkout (the parent of eval/corpus/data's grandparent) and
never copied into the repository; a test whose file is absent skips, naming it. The two SBOMs are the files
`uv run eval/corpus/fetch_unseen.py crd_cyclonedx_sources.lock.json` fills, and the Postman and SARIF metaschemas the
files `python -m jsonrag.download_metaschemas` leaves; no lock fills the other probe files. Codegen's project lives under the test's temporary directory, as in
test_postman_corpus_refusals.py. OpenAPI 3.0 is the bundled metaschema, named by its $id; CycloneDX is the bundled copy
of its metaschema, cdx_bundled.json. Two of the 20 Postman collections are refused as written and are no sample. Each
expected name follows the naming rule test_derive_unit_types.py checks on small inputs: the name of the units'
definition in snake case, as SARIF's reporting_descriptor, or the key that holds them where their forms share no
definition, as GitHub Actions' jobs. Every build passes the hash embedder and a temporary cache, so no model loads.
FHIR is held out and never read. These tests run only with --realdata.
"""

from pathlib import Path

import pytest
from missing_file_skip import skip_unless_present

from jsonrag.codegen import write_retrievers
from jsonrag.derive import derive_mapping, write_mapping
from jsonrag.mapping import load_mapping
from jsonrag.metaschema_files import metaschema_directory
from jsonrag.validation import DocumentRefused

pytestmark = pytest.mark.realdata

# Probe files that no fetch lock fills (the CycloneDX bundled metaschema, the AsyncAPI, GitHub Actions and dbt
# metaschemas and samples, the SARIF logs): a test that needs one skips, naming it, when it is absent.
PROBE = Path("eval/corpus/data/downloads/probe")
META = PROBE / "meta"
# Files the download command leaves, absolute paths that stay as they are when joined to the main checkout. The
# shipped classes read the same SARIF file, so SARIF is not tested on one metaschema and shipped with another.
SARIF_METASCHEMA = metaschema_directory() / "sarif-schema-2.1.0.json"
POSTMAN_METASCHEMA = metaschema_directory() / "postman-2.1.0-collection.json"
DOCS = PROBE / "docs"
# Filled by `uv run eval/corpus/fetch_unseen.py crd_cyclonedx_sources.lock.json`.
SBOMS = Path("eval/corpus/data/downloads/cyclonedx")
REST = Path("eval/corpus/data/w-rest")
POSTMAN = Path("eval/corpus/data/w-pm")
OAS_3_0 = "https://spec.openapis.org/oas/3.0/schema/2024-10-18"
REFUSED_COLLECTIONS = {
    "Krusty84__Teamcenter_REST_API.postman_collection.json",
    "decodableco__decodable-apis.postman_collection.json",
}

FORMATS = [
    pytest.param(POSTMAN_METASCHEMA, POSTMAN, {"item"}, id="postman"),
    pytest.param(
        META / "cdx_bundled.json",
        (SBOMS / "cdx_keycloak.json", SBOMS / "cdx_juice.json"),
        {"component"},
        id="cyclonedx",
    ),
    pytest.param(
        SARIF_METASCHEMA,
        (DOCS / "sarif_tslint.json", DOCS / "sarif_cwe.json"),
        {"result", "reporting_descriptor"},
        id="sarif",
    ),
    pytest.param(OAS_3_0, (REST / "tmdb_oas.json", REST / "spotify_oas.json"), {"operation"}, id="openapi-3.0"),
    pytest.param(META / "asyncapi26.json", (DOCS / "slack_asyncapi.yaml",), {"message"}, id="asyncapi-2.6"),
    pytest.param(
        META / "ghworkflow.json", (DOCS / "ghw_pytorch.yml", DOCS / "ghw_cpython.yml"), {"jobs"}, id="github-actions"
    ),
    # dbt's node list splits by resource_type; the sample's nodes are tests, models and seeds only.
    pytest.param(META / "dbt.json", (DOCS / "dbt_manifest.json",), {"model", "seed", "test"}, id="dbt"),
]


@pytest.fixture
def main_checkout(corpus_root):
    return corpus_root.parents[2]


def name_metaschema(main_checkout, metaschema):
    """What the derive command is given: a bundled $id as it is, a local file by its absolute path."""
    if isinstance(metaschema, str):
        return metaschema
    skip_unless_present(main_checkout / metaschema)
    return str(main_checkout / metaschema)


def list_samples(main_checkout, samples):
    """The sample paths: the files given, or every Postman collection that is not refused as written."""
    if isinstance(samples, tuple):
        for sample in samples:
            skip_unless_present(main_checkout / sample)
        return [main_checkout / sample for sample in samples]
    return sorted(
        path
        for path in (main_checkout / samples).glob("*.postman_collection.json")
        if path.name not in REFUSED_COLLECTIONS
    )


@pytest.fixture
def bind_real(project, import_file, main_checkout):
    """Derive the format's mapping into the project, name it in a manifest unedited, and return the class codegen
    writes, the sample paths and the mapping."""

    def bind(metaschema, samples):
        paths = list_samples(main_checkout, samples)
        output = write_mapping(name_metaschema(main_checkout, metaschema), paths, project.root / "derived.mapping.json")
        entry = metaschema
        if not isinstance(metaschema, str):
            entry = project.write_text(metaschema.name, (main_checkout / metaschema).read_text(encoding="utf-8")).name
        manifest = project.list_entries({"class": "RealRetriever", "metaschema": entry, "mapping": output.name})
        return import_file(write_retrievers(manifest)).RealRetriever, paths, load_mapping(output)

    return bind


@pytest.fixture
def build(hash_embedder, tmp_path):
    """Build a sample with the hash embedder and a temporary cache, with whatever options a test passes."""
    cache = tmp_path / "embedding-cache"
    cache.mkdir()

    def construct(retriever_class, path, **options):
        return retriever_class(path, embedder=hash_embedder, cache_directory=cache, **options)

    return construct


# A Context that ranks the primary units and stops at 10. The defaults fill the list budget, rank the rest-of-document
# unit too and give a small document whole. Ten large units pass the default list budget, so the test asks for more.
RANKED_LIST = {"result_cap": 10, "whole_document": False, "rest_unit": False}
ROOM_FOR_TEN = 200_000


def list_unit_pointers(retriever, mapping):
    """The pointers every primary unit type's path selects in the built document."""
    return {
        pointer
        for unit_type in mapping.primary_unit_types
        for pointer in retriever.find_pointers(mapping.unit_types[unit_type].path)
    }


@pytest.mark.parametrize(("metaschema", "samples", "primary"), FORMATS)
def test_real_samples_give_the_primary_unit_types_of_the_table(
    main_checkout, no_hosted_endpoint, metaschema, samples, primary
):
    # derive_mapping gives the mapping and the candidates of each repetition of the rule; the mapping is read here.
    mapping, _ = derive_mapping(name_metaschema(main_checkout, metaschema), list_samples(main_checkout, samples))
    assert set(mapping.primary_unit_types) == primary


@pytest.mark.parametrize(("metaschema", "samples", "primary"), FORMATS)
def test_codegen_builds_every_real_sample_with_the_derived_mapping(bind_real, build, metaschema, samples, primary):
    retriever_class, paths, _ = bind_real(metaschema, samples)
    refused = []
    for path in paths:
        try:
            build(retriever_class, path)
        except DocumentRefused:
            refused.append(path.name)
    assert refused == []


@pytest.mark.parametrize(("metaschema", "samples", "primary"), FORMATS)
def test_retrieve_ranks_primary_units_of_a_real_sample(bind_real, build, metaschema, samples, primary):
    retriever_class, paths, mapping = bind_real(metaschema, samples)
    retriever = build(retriever_class, paths[0], **RANKED_LIST)
    units = list_unit_pointers(retriever, mapping)
    ranked = {result.pointers[0] for result in retriever.retrieve("how do I list them", ROOM_FOR_TEN).results}
    # The top 10 primary units, or every one when there are fewer.
    assert (ranked <= units, len(ranked)) == (True, min(10, len(units)))


@pytest.mark.parametrize(("metaschema", "samples", "primary"), FORMATS)
def test_get_returns_a_unit_of_a_real_sample(bind_real, build, metaschema, samples, primary):
    retriever_class, paths, mapping = bind_real(metaschema, samples)
    retriever = build(retriever_class, paths[0])
    first = min(list_unit_pointers(retriever, mapping))
    assert retriever.get(first).pointer == first


@pytest.mark.parametrize(("metaschema", "samples", "primary"), FORMATS)
def test_search_by_unit_path_finds_units_of_a_real_sample(bind_real, build, metaschema, samples, primary):
    retriever_class, paths, mapping = bind_real(metaschema, samples)
    retriever = build(retriever_class, paths[0])
    units = list_unit_pointers(retriever, mapping)
    hits = retriever.search(jsonpath=mapping.unit_types[mapping.primary_unit_type].path)
    found = {hit.pointer for hit in hits}
    assert (found <= units, len(found) > 0) == (True, True)
