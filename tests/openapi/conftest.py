"""Shared by the OpenAPI unit graph tests: the hand-written golden documents, the built corpus, and
the graph property checks run over both.

The five documents under golden/ are the ones .spec/p1-harness-core.md requirement 29 lists: a
Petstore-shaped 2.0 document, a Petstore-shaped 3.0 document with one operation declaring
`security: []` and one response with `schema: {}`, a 3.1 document with type arrays, a Stripe-style
cyclic subset and a document with a dangling reference. None is copied from a third party.

The built corpus is eval/corpus/data in this checkout or, from a git worktree, in the main checkout
(the parent of the git common directory); it is read, never written. A corpus is built and verified
when its VALIDATION.json exists. Without one, the corpus property module is not collected and the
run's summary says so, naming the paths looked at and the module left out, so those tests neither
pass vacuously nor fail (requirement 44; orchestrator ruling R15).

The property checks (requirement 30) use this file's own RFC 6901 resolver and leaf walk, never the
product's. A leaf is a scalar or an empty object or array of the original document (requirement 3).
A unit holds a leaf as a value keyed by its path relative to the unit root or, for a `$ref`, as a
ref edge whose path names the reference's holder or the member itself (ledger ruling R5). Inherited
values copy their source's leaves and are not counted as held. A target in another document is not
checked (ruling R17).
"""

import json
import subprocess
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

HERE = Path(__file__).parent
GOLDEN = HERE / "golden"
CHECKOUT = HERE.parent.parent
CORPUS_DATA = Path("eval") / "corpus" / "data"
CORPUS_MARKER = "VALIDATION.json"
CORPUS_MODULE = "test_openapi_corpus_properties.py"
METHODS = frozenset({"get", "put", "post", "delete", "options", "head", "patch", "trace"})
STRUCTURAL_EDGES = frozenset({"parent", "child"})


def read_golden_document(name):
    """The golden document of that file name, parsed by the standard library, fresh on every call."""
    return json.loads((GOLDEN / name).read_text(encoding="utf-8"))


# The built corpus.


def main_checkout():
    """The main checkout: the parent of the git common directory, or None when git cannot say."""
    try:
        common = subprocess.run(
            ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
            cwd=HERE,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    return Path(common).parent


def corpus_candidates():
    """Where a built corpus may be, nearest first: this checkout, then the main checkout."""
    candidates = [CHECKOUT / CORPUS_DATA]
    main = main_checkout()
    if main is not None and main / CORPUS_DATA not in candidates:
        candidates.append(main / CORPUS_DATA)
    return candidates


def find_corpus():
    """The first candidate holding a built and verified corpus, or None."""
    return next((path for path in corpus_candidates() if (path / CORPUS_MARKER).is_file()), None)


CORPUS = find_corpus()

collect_ignore = [] if CORPUS is not None else [CORPUS_MODULE]


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    if CORPUS is None:
        looked_at = ", ".join(str(path / CORPUS_MARKER) for path in corpus_candidates())
        terminalreporter.write_line(
            f"corpus not built: no {looked_at}; not collected: {HERE / CORPUS_MODULE} (the corpus property tests)"
        )


def pytest_generate_tests(metafunc):
    if "w_guru_path" in metafunc.fixturenames and CORPUS is not None:
        paths = sorted((CORPUS / "w-guru").glob("*.yaml"))
        metafunc.parametrize("w_guru_path", paths, ids=[path.name for path in paths], scope="module")


# Graph property checks.


def escape(token):
    return token.replace("~", "~0").replace("/", "~1")


def unescape(token):
    return token.replace("~1", "/").replace("~0", "~")


def pointer_of(node_id):
    """The JSON Pointer part of a unit id: everything after the first "#"."""
    return node_id.partition("#")[2]


def resolves(document, pointer):
    """Whether an RFC 6901 pointer names a node of the document."""
    if pointer and not pointer.startswith("/"):
        return False
    node = document
    for token in pointer.split("/")[1:]:
        key = unescape(token)
        if isinstance(node, dict) and key in node:
            node = node[key]
        elif isinstance(node, list) and key.isdigit() and int(key) < len(node):
            node = node[int(key)]
        else:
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


def reference_member(path):
    """The pointer of a `$ref` member relative to its unit, from an edge path naming it or its holder."""
    return (path or "").removesuffix("/$ref") + "/$ref"


def held_leaves(graph):
    held = []
    for record in graph.units:
        root = pointer_of(record.id)
        held.extend(root + path for path in value_paths(record))
        held.extend(root + reference_member(edge.path) for edge in record.edges if edge.type == "ref")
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


@pytest.fixture
def golden_document():
    """read_golden_document, for tests: a golden document by file name, fresh on every call."""
    return read_golden_document


@pytest.fixture(scope="session")
def corpus_root():
    """The built corpus directory. Only the corpus property module asks for it, and that module is
    collected only when a built corpus exists."""
    return CORPUS


@pytest.fixture
def graph_properties():
    """The requirement 30 property checks, each returning the violations it finds."""
    return SimpleNamespace(
        pointer_of=pointer_of,
        unescape=unescape,
        leaves_not_in_exactly_one_unit=leaves_not_in_exactly_one_unit,
        unresolved_pointers=unresolved_pointers,
        uncovered_operations=uncovered_operations,
        missing_edge_targets=missing_edge_targets,
        error_diagnostics=error_diagnostics,
    )
