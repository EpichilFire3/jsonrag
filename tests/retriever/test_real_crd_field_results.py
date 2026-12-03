"""A field of the real Prometheus CRD as `retrieve` ranks it (generalization spec, Behaviour 22): `spec.replicas` shows its
path, type and description and not the rest of the CRD, and `get` on its pointer gives its subtree under the render cap.
And the field units of the 10 CRDs of the Argo CD, cert-manager and Prometheus files, each CRD built alone: 10,227 in all,
and every field of ApplicationSet, which has no description anywhere.

The CRDs are read from the crd-units experiment's workload in the main checkout, so the module runs in the real-data tier
only (--realdata); a missing file fails the test that reads it. The main checkout is the one tests/conftest.py already
finds: the `corpus_directory` ini value it sets is eval/corpus/data under it, so no second lookup runs here. The expected description and type are read from the CRD
as written. The embedder is a fake at the Embedder boundary: a view text that holds the start of spec.replicas's own
description gets the query's vector and every other text another, so the dense ranking puts that field in the top 10
without the real model (ledger ruling). The counts use the hash embedder.

A field unit is counted through the measured get tool: each field of Behaviour 22 (a schema reached from the component
schema's root, the root left out, through properties, items and additionalProperties) is asked for by its pointer, and
the tool answers a unit and refuses any other id (ledger ruling).
"""

import hashlib
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import yaml

from jsonrag import mapping as mapping_contracts
from jsonrag.adapter import Adapter
from jsonrag.mapping import load_mapping
from jsonrag.protocols import Embedder
from jsonrag.retriever import Retriever

pytestmark = pytest.mark.realdata

MAPPINGS = Path(mapping_contracts.__file__).parent / "mappings"

CRD_METASCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "https://example.invalid/custom-resource-definition/1",
    "type": "object",
}

REPLICAS = "/spec/versions/0/schema/openAPIV3Schema/properties/spec/properties/replicas"
WORKLOAD_DOCUMENTS = Path(".epf3") / "experiment" / "crd-units" / "workload" / "documents"


@pytest.fixture(scope="module")
def workload_documents(pytestconfig):
    """The crd-units workload's documents under the main checkout. The `corpus_directory` ini value of
    tests/conftest.py is eval/corpus/data under that checkout, empty when git could not say where it is; a test that
    reads the workload fails without it, saying where it looked."""
    corpus = pytestconfig.getini("corpus_directory")
    if not corpus:
        pytest.fail("git could not say where the main checkout is; the crd-units workload is read from it")
    documents = Path(corpus).parents[2] / WORKLOAD_DOCUMENTS
    if not documents.is_dir():
        pytest.fail(f"no crd-units workload at {documents}; these tests read it and fail without it")
    return documents


def open_fragment(description):
    """The first 40 characters of a description's first line: plain words a render keeps as written."""
    return description.splitlines()[0][:40]


class NeedleEmbedder(Embedder):
    """A query and every document text that holds the needle share one vector; any other document text has another."""

    def __init__(self, needle):
        self._needle = needle

    @property
    def model(self):
        return "test/needle-embedder"

    @property
    def revision(self):
        return hashlib.sha1(self._needle.encode()).hexdigest()

    @property
    def input_limit(self):
        return 8192

    def count_tokens(self, texts, mode):
        return [len(text.split()) + 2 for text in texts]

    def embed(self, texts, mode):
        rows = np.zeros((len(texts), 2), dtype=np.float32)
        for row, text in zip(rows, texts, strict=True):
            row[0 if mode == "query" or self._needle in text else 1] = 1.0
        return rows


@pytest.fixture(scope="module")
def prometheus(tmp_path_factory, workload_documents):
    """The Prometheus CRD built alone, the field results of one ranked list by unit pointer, and the descriptions read
    from the CRD as written."""
    path = workload_documents / "prometheuses_crd.yaml"
    if not path.is_file():
        pytest.fail(f"no Prometheus CRD at {path}; these tests read it and fail without it")
    written = yaml.safe_load(path.read_text(encoding="utf-8"))
    spec = written["spec"]["versions"][0]["schema"]["openAPIV3Schema"]["properties"]["spec"]
    replicas = spec["properties"]["replicas"]
    mapping = load_mapping(MAPPINGS / "kubernetes_crd_v1.json")
    retriever_class = type(
        "PrometheusDefinitionRetriever", (Retriever,), {"metaschema": CRD_METASCHEMA, "adapter": Adapter(mapping)}
    )
    needle = open_fragment(replicas["description"])
    retriever = retriever_class(
        path,
        embedder=NeedleEmbedder(needle),
        cache_directory=tmp_path_factory.mktemp("crd-embedding-cache"),
        ranking="dense",
    )
    context = retriever.retrieve("spec.replicas", types=[mapping.field_unit_type])
    return SimpleNamespace(
        retriever=retriever,
        fields={match.pointers[0]: match for match in context.results},
        replicas_type=replicas["type"],
        replicas_description=needle,
        neighbours=(open_fragment(spec["properties"]["shards"]["description"]), open_fragment(spec["description"])),
    )


def test_real_field_result_is_named_by_its_path(prometheus):
    assert prometheus.fields[REPLICAS].display_name.endswith("spec.replicas")


def test_real_field_result_shows_its_type_and_description(prometheus):
    text = prometheus.fields[REPLICAS].text
    assert (prometheus.replicas_type in text, prometheus.replicas_description in text) == (True, True)


def test_real_field_result_leaves_out_its_neighbours(prometheus):
    text = prometheus.fields[REPLICAS].text
    assert [neighbour for neighbour in prometheus.neighbours if neighbour in text] == []


def test_real_get_on_a_field_pointer_gives_its_whole_subtree(prometheus):
    result = prometheus.retriever.get(REPLICAS)
    assert (prometheus.replicas_description in result.text, result.is_pruned) == (True, False)


WORKLOAD_FILES = ("argocd_install.yaml", "certmanager_install.yaml", "prometheuses_crd.yaml")
APPLICATION_SET = "applicationsets.argoproj.io"


def read_definitions(documents):
    """The CustomResourceDefinition documents of the three files, in file order; a stream's other kinds are left out."""
    definitions = []
    for name in WORKLOAD_FILES:
        path = documents / name
        if not path.is_file():
            pytest.fail(f"no workload file at {path}; the field-unit count reads it and fails without it")
        stream = yaml.safe_load_all(path.read_text(encoding="utf-8"))
        definitions += [
            item for item in stream if isinstance(item, dict) and item.get("kind") == "CustomResourceDefinition"
        ]
    return definitions


def list_fields(schema, pointer, escape):
    """The pointer of every field below the schema at the pointer, in document order: each schema reached through
    properties, items and additionalProperties, the schema itself left out (Behaviour 22). `escape` is the RFC 6901
    token oracle of the json_pointers fixture."""
    properties = schema.get("properties")
    children = [(f"{pointer}/properties/{escape(key)}", child) for key, child in (properties or {}).items()]
    children += [
        (f"{pointer}/{keyword}", schema[keyword]) for keyword in ("items", "additionalProperties") if keyword in schema
    ]
    fields = []
    for child_pointer, child in children:
        if isinstance(child, dict):
            fields += [child_pointer, *list_fields(child, child_pointer, escape)]
    return fields


def list_definition_fields(definition, escape):
    """The fields of every version's schema of a CRD."""
    fields = []
    for position, version in enumerate(definition["spec"]["versions"]):
        root = f"/spec/versions/{position}/schema/openAPIV3Schema"
        fields += list_fields(version["schema"]["openAPIV3Schema"], root, escape)
    return fields


def read_get_call(retriever, mapping):
    """The measured get tool's name and the arguments beside the id that ask it for a field unit: with one primary type
    the mapping's get tool, with several `get_unit` and its type argument (Behaviour 9)."""
    if len(mapping.primary_unit_types) == 1:
        return mapping.tools.get, {}
    (spec,) = [spec for spec in retriever.tool_specs(schema=False).measured if spec.name == "get_unit"]
    (argument,) = set(spec.parameters.get("properties", {})) - {"id"}
    return "get_unit", {argument: mapping.field_unit_type}


@pytest.fixture(scope="module")
def definition_fields(tmp_path_factory, make_hash_embedder, workload_documents, json_pointers):
    """Each CRD of the three files built alone, by its name: its fields, and those of them the measured get answers as
    field units."""
    mapping = load_mapping(MAPPINGS / "kubernetes_crd_v1.json")
    attributes = {"metaschema": CRD_METASCHEMA, "adapter": Adapter(mapping)}
    retriever_class = type("DefinitionRetriever", (Retriever,), attributes)
    directory = tmp_path_factory.mktemp("crd-documents")
    found = {}
    for definition in read_definitions(workload_documents):
        name = definition["metadata"]["name"]
        path = directory / f"{name}.yaml"
        path.write_text(yaml.safe_dump(definition, sort_keys=False, allow_unicode=True), encoding="utf-8")
        retriever = retriever_class(
            path, embedder=make_hash_embedder(), cache_directory=tmp_path_factory.mktemp("crd-embedding-cache")
        )
        tool, type_arguments = read_get_call(retriever, mapping)
        fields = list_definition_fields(definition, json_pointers.escape)
        units = [field for field in fields if not retriever.call_tool(tool, {"id": field, **type_arguments}).is_error]
        found[name] = SimpleNamespace(fields=fields, units=units)
    return found


def test_field_units_of_the_ten_real_crds_number_10227(definition_fields):
    total = sum(len(definition.units) for definition in definition_fields.values())
    assert (len(definition_fields), total) == (10, 10_227)


def test_every_field_of_the_real_application_set_is_a_unit(definition_fields):
    application_set = definition_fields[APPLICATION_SET]
    units = set(application_set.units)
    missing = [field for field in application_set.fields if field not in units]
    assert (len(application_set.fields) > 0, missing) == (True, [])
