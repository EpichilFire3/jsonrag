"""Shared by the OpenAPI unit graph tests: the hand-written golden documents, loading a document the
way it enters the adapter, the OpenAPI documents of the built corpus, and the graph property checks
run over the golden documents and the corpus.

The five documents under golden/ are the ones .spec/p1-harness-core.md requirement 29 lists: a
Petstore-shaped 2.0 document, a Petstore-shaped 3.0 document with one operation declaring
`security: []` and one response with `schema: {}`, a 3.1 document with type arrays, a Stripe-style
cyclic subset and a document with a dangling reference. None is copied from a third party.

A document enters the adapter through the loader, named by its path relative to a root directory;
that relative path is its uri and the document part of every unit id.

The built corpus is the directory the repo-wide conftest finds (the `corpus_directory` ini value),
and it is built and verified when its VALIDATION.json exists. The corpus property module is
collected only then; otherwise the run's summary names the missing file and the module left out, so
its tests neither pass vacuously nor fail (requirement 44). A test that takes `corpus_document` runs
once per OpenAPI document of the built corpus (requirement 30: the whole built corpus), as
(workload, path relative to the workload directory).

The property checks (requirement 30) use this file's own RFC 6901 resolver and leaf walk, never the
product's. A leaf is a scalar or an empty object or array of the original document (requirement 3).
A unit holds a leaf as a value keyed by its path relative to the unit root or, for a string `$ref`,
as a ref edge whose path is the `$ref` member's, relative to the unit root. Inherited values copy
their source's leaves and are not counted as held. "Every edge target exists" checks structural
targets against the graph's unit ids and reference targets in the same document against that
document; a target in another document is not checked.
"""

import copy
import json
from collections import Counter
from functools import cache
from pathlib import Path
from types import SimpleNamespace

import pytest
import tiktoken

from jsonrag.loader import load
from jsonrag.openapi import OpenApiAdapter

GOLDEN = Path(__file__).parent / "golden"
METHODS = frozenset({"get", "put", "post", "delete", "options", "head", "patch", "trace"})
STRUCTURAL_EDGES = frozenset({"parent", "child"})

CORPUS_MARKER = "VALIDATION.json"
CORPUS_MODULE = Path(__file__).parent / "test_openapi_corpus_properties.py"
W_REST_DOCUMENTS = ("spotify_oas.json", "tmdb_oas.json")
W_BIG_DOCUMENTS = ("stripe_spec3.json", "github_api.github.com.json", "kubernetes_swagger.json")


def read_golden_document(name):
    """The golden document of that file name, parsed by the standard library, fresh on every call."""
    return json.loads((GOLDEN / name).read_text(encoding="utf-8"))


def build_loaded(root, document, adapter=None):
    """root/document loaded and built: the parsed document, the loader's Source and the unit graph."""
    source = load(root, document)
    graph = (adapter or OpenApiAdapter()).build(source.document, source.uri, source.sha256)
    return SimpleNamespace(document=source.document, source=source, graph=graph)


def corpus_marker(config):
    """The VALIDATION.json a built corpus holds, in the directory the repo-wide conftest found; None
    when it found none."""
    directory = config.getini("corpus_directory")
    return Path(directory) / CORPUS_MARKER if directory else None


def built_corpus(config):
    """The built and verified corpus directory, or None."""
    marker = corpus_marker(config)
    return marker.parent if marker is not None and marker.is_file() else None


def list_openapi_documents(corpus):
    """Every OpenAPI document of the built corpus, as (workload, path relative to the workload
    directory): W-GURU's YAML files, the two W-REST and three W-BIG documents, and every W-SOC service
    file."""
    return [
        *(("w-guru", path.name) for path in sorted((corpus / "w-guru").glob("*.yaml"))),
        *(("w-rest", name) for name in W_REST_DOCUMENTS),
        *(("w-big", name) for name in W_BIG_DOCUMENTS),
        *(
            ("w-soc", path.relative_to(corpus / "w-soc").as_posix())
            for path in sorted((corpus / "w-soc").glob("*/*/*/openapi.json"))
        ),
    ]


def pytest_ignore_collect(collection_path, config):
    if collection_path.name == CORPUS_MODULE.name and built_corpus(config) is None:
        return True
    return None


def pytest_generate_tests(metafunc):
    corpus = built_corpus(metafunc.config) if "corpus_document" in metafunc.fixturenames else None
    if corpus is not None:
        documents = list_openapi_documents(corpus)
        metafunc.parametrize(
            "corpus_document",
            documents,
            ids=[f"{workload}/{document}" for workload, document in documents],
            scope="module",
        )


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    if built_corpus(config) is None:
        terminalreporter.write_line(
            f"corpus not built: no {corpus_marker(config) or 'corpus directory'}; "
            f"not collected: {CORPUS_MODULE} (the OpenAPI corpus property tests)"
        )


def escape(token):
    return token.replace("~", "~0").replace("/", "~1")


def unescape(token):
    return token.replace("~1", "/").replace("~0", "~")


def pointer_of(node_id):
    """The JSON Pointer part of a unit id: everything after the first "#"."""
    return node_id.partition("#")[2]


def node_at(document, pointer):
    """The node an RFC 6901 pointer names. Raises LookupError when it is not a pointer or names none."""
    if pointer and not pointer.startswith("/"):
        raise LookupError(pointer)
    node = document
    for token in pointer.split("/")[1:]:
        key = unescape(token)
        if isinstance(node, dict) and key in node:
            node = node[key]
        elif isinstance(node, list) and key.isdigit() and int(key) < len(node):
            node = node[int(key)]
        else:
            raise LookupError(pointer)
    return node


def resolves(document, pointer):
    try:
        node_at(document, pointer)
    except LookupError:
        return False
    return True


def document_leaves(node, pointer=""):
    """The pointer of every leaf under node: every scalar, empty object and empty array."""
    if isinstance(node, dict) and node:
        for key, value in node.items():
            yield from document_leaves(value, pointer + "/" + escape(str(key)))
    elif isinstance(node, list) and node:
        for index, value in enumerate(node):
            yield from document_leaves(value, pointer + "/" + str(index))
    else:
        yield pointer


def value_paths(record):
    return [*record.filterable, *record.text, *record.other]


def held_leaves(graph):
    held = []
    for record in graph.units:
        root = pointer_of(record.id)
        held.extend(root + path for path in value_paths(record))
        held.extend(root + (edge.path or "") for edge in record.edges if edge.type == "ref")
    return held


def leaves_not_in_exactly_one_unit(document, graph):
    leaves = Counter(document_leaves(document))
    held = Counter(held_leaves(graph))
    return {
        "in no unit": sorted((leaves - held).elements()),
        "held twice or not a leaf": sorted((held - leaves).elements()),
    }


def unresolved_pointers(document, graph):
    pointers = []
    for record in graph.units:
        root = pointer_of(record.id)
        pointers.append(root)
        pointers.extend(root + path for path in value_paths(record))
        pointers.extend(pointer_of(value.source) + value.path for value in record.inherited)
        pointers.extend(root + (edge.path or "") for edge in record.edges if edge.type == "ref")
    return [pointer for pointer in pointers if not resolves(document, pointer)]


def uncovered_operations(document, graph):
    operations = {pointer_of(record.id) for record in graph.units if record.type == "operation"}
    declared = [
        "/paths/" + escape(path) + "/" + method
        for path, item in document.get("paths", {}).items()
        if isinstance(item, dict) and not path.startswith("x-")
        for method in item
        if method in METHODS
    ]
    return [pointer for pointer in declared if pointer not in operations]


def missing_edge_targets(document, graph):
    unit_ids = {record.id for record in graph.units}
    edges = [edge for record in graph.units for edge in record.edges if edge.target is not None]
    structural = [edge.target for edge in edges if edge.type in STRUCTURAL_EDGES and edge.target not in unit_ids]
    local = [
        edge.target
        for edge in edges
        if edge.type == "ref"
        and edge.target.partition("#")[0] == graph.document
        and not resolves(document, pointer_of(edge.target))
    ]
    return structural + local


def error_diagnostics(graph):
    return [(diagnostic.code, diagnostic.pointer) for diagnostic in graph.diagnostics if diagnostic.severity == "error"]


# A unit's size: the o200k_base count (tiktoken's encode_ordinary) of its own content as minified
# JSON, keys in document order, where its own content is its subtree with each child unit's key and
# value removed from the mapping holding it; a mapping the cut empties stays {} (requirement 5).


@cache
def o200k_base():
    return tiktoken.get_encoding("o200k_base")


def minified_token_count(node):
    return len(o200k_base().encode_ordinary(json.dumps(node, separators=(",", ":"), ensure_ascii=False)))


def own_content(document, pointer, child_pointers):
    """The subtree at pointer with each child unit (named by its document pointer) cut out."""
    own = copy.deepcopy(node_at(document, pointer))
    for child in child_pointers:
        *holders, last = [unescape(token) for token in child[len(pointer) :].split("/")[1:]]
        holder = own
        for token in holders:
            holder = holder[int(token)] if isinstance(holder, list) else holder[token]
        del holder[last]
    return own


@pytest.fixture
def golden_document():
    """read_golden_document, for tests: a golden document by file name, fresh on every call."""
    return read_golden_document


@pytest.fixture(scope="session")
def corpus_documents(corpus_root):
    """Every OpenAPI document of the built corpus, as (workload, path relative to the workload
    directory), the list `corpus_document` runs over."""
    return list_openapi_documents(corpus_root)


@pytest.fixture(name="build_loaded", scope="session")
def build_loaded_fixture():
    """build_loaded, for tests: load root/document and build its unit graph."""
    return build_loaded


@pytest.fixture(scope="session")
def graph_properties():
    """The requirement 30 property checks, each returning the violations it finds, with the pointer
    helpers they share."""
    return SimpleNamespace(
        methods=METHODS,
        pointer_of=pointer_of,
        node_at=node_at,
        own_content=own_content,
        minified_token_count=minified_token_count,
        leaves_not_in_exactly_one_unit=leaves_not_in_exactly_one_unit,
        unresolved_pointers=unresolved_pointers,
        uncovered_operations=uncovered_operations,
        missing_edge_targets=missing_edge_targets,
        error_diagnostics=error_diagnostics,
    )
