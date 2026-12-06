"""The out-of-the-box result of the two unseen formats, GeoJSON and Azure ARM templates (unseen_formats.derive_and_build
and run_setup).

The derive command writes one mapping from a format's metaschema and documents, and a retriever is built on each document
with that mapping as written; a derive or build that fails is the result, with its message, and no hand-edited mapping is
substituted (AC1, AC2, AC3; Behaviour 13, Failure 37). The build makes no paid call and no network request (AC11,
Addendum 1 Behaviour 1).

The metaschema and documents are tiny fixtures written under the test's temporary directory; each source names its file
by an absolute `target`, and `work` is only where the mapping `<format>.mapping.json` is written. A GeoJSON fixture holds
three documents of different sizes and an Azure ARM fixture ten, as the setup does; their shape is the passing fixture the
bundle names (an array "features" of objects with "id" and "name"), so the formats differ only in their label. A
document's outcome is named by its file name (ledger Ruling R7). A build failure (stage "build") is not reachable from a
fixture and has no test here.
"""

import json
import re

import pytest
import tiktoken

from jsonrag_eval.unseen_formats import UnseenSource, derive_and_build, run_setup

COMMIT = "fedcba9876543210fedcba9876543210fedcba98"
METASCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {"features": {"type": "array", "items": {"$ref": "#/$defs/feature"}}},
    "$defs": {
        "feature": {
            "type": "object",
            "properties": {"id": {"type": "string"}, "name": {"type": "string"}},
        }
    },
}
# Features per document: the first document holds the unit type twice, the rest differ in size.
SIZES = (2, 1, 3, 4, 5, 6, 7, 8, 9, 10)
EXCEPTION_PREFIX = re.compile(r"[A-Za-z_]\w*: ")


@pytest.fixture
def guarded(monkeypatch, refuse_connections):
    """Every IPv4 and IPv6 connection refused for the test; returns the refused addresses. The o200k_base encoding is
    loaded first, so a tokenizer file read from tiktoken's cache is not taken for a request the code made."""
    tiktoken.get_encoding("o200k_base")
    return refuse_connections(monkeypatch)


def features(prefix, count):
    return {"features": [{"id": f"{prefix}-{i}", "name": f"Feature {prefix} {i}"} for i in range(count)]}


def sized_documents(fmt, count):
    """`count` documents of the passing shape, by file name, each a different size."""
    return {
        f"{fmt}-{number:02d}.json": json.dumps(features(f"{fmt}{number}", size))
        for number, size in enumerate(SIZES[:count], start=1)
    }


def pinned(fmt, role, path):
    return UnseenSource(
        format=fmt,
        role=role,
        target=str(path),
        raw_url=f"https://raw.githubusercontent.com/example/{fmt}-samples/{COMMIT}/{path.name}",
        repo=f"example/{fmt}-samples",
        commit=COMMIT,
        path=path.name,
        licence="MIT",
        licence_source=f"https://github.com/example/{fmt}-samples/blob/{COMMIT}/LICENSE",
        holder="Example Contributors",
        sha256="0" * 64,
        bytes=path.stat().st_size,
    )


def write_format(root, fmt, documents):
    """The fixture metaschema and the documents ({file name: text}) of one format, written under root/fmt; returns their
    sources, the metaschema first and the documents in the order given."""
    folder = root / fmt
    folder.mkdir(parents=True)
    metaschema = folder / "metaschema.json"
    metaschema.write_text(json.dumps(METASCHEMA), encoding="utf-8")
    sources = [pinned(fmt, "metaschema", metaschema)]
    for name, text in documents.items():
        path = folder / name
        path.write_text(text, encoding="utf-8")
        sources.append(pinned(fmt, "document", path))
    return sources


@pytest.fixture
def work(tmp_path):
    path = tmp_path / "work"
    path.mkdir()
    return path


def strings_in(node):
    """Every string in a parsed JSON value, keys and values alike."""
    if isinstance(node, str):
        return {node}
    if isinstance(node, dict):
        return set(node).union(*(strings_in(value) for value in node.values()))
    if isinstance(node, list):
        return set().union(*(strings_in(item) for item in node))
    return set()


@pytest.mark.parametrize(
    ("fmt", "count"),
    [
        pytest.param("geojson", 3, id="geojson-three-documents"),
        pytest.param("azure-arm", 10, id="azure-arm-ten-templates"),
    ],
)
def test_derive_writes_a_mapping_and_a_retriever_builds_on_every_document(tmp_path, work, guarded, fmt, count):
    documents = sized_documents(fmt, count)
    sources = write_format(tmp_path / "sources", fmt, documents)
    mapping = work / f"{fmt}.mapping.json"
    assert not mapping.exists()

    result = derive_and_build(fmt, sources, work)

    assert (result.format, result.is_success, result.stage, result.message) == (fmt, True, None, None)
    assert [(outcome.document, outcome.built) for outcome in result.documents] == [(name, True) for name in documents]
    assert mapping.is_file()


@pytest.mark.parametrize("fmt", ["geojson", "azure-arm"])
def test_a_document_that_is_not_json_fails_the_derive_with_its_message(tmp_path, work, guarded, fmt):
    documents = {**sized_documents(fmt, 1), "broken.json": "not json"}
    sources = write_format(tmp_path / "sources", fmt, documents)

    result = derive_and_build(fmt, sources, work)

    assert (result.format, result.is_success, result.stage, result.documents) == (fmt, False, "derive", ())
    assert EXCEPTION_PREFIX.match(result.message)
    assert ("cannot be parsed" in result.message, "broken.json" in result.message) == (True, True)
    assert not (work / f"{fmt}.mapping.json").exists()


def test_a_format_whose_samples_hold_no_unit_type_twice_fails_the_derive(tmp_path, work, guarded):
    sources = write_format(tmp_path / "sources", "geojson", {"single.json": json.dumps(features("single", 1))})

    result = derive_and_build("geojson", sources, work)

    assert (result.is_success, result.stage, result.documents) == (False, "derive", ())
    assert EXCEPTION_PREFIX.match(result.message)
    assert "no candidate unit type" in result.message
    assert not (work / "geojson.mapping.json").exists()


def test_only_the_named_formats_sources_are_derived_and_built(tmp_path, work, guarded):
    geojson = sized_documents("geojson", 3)
    sources = [
        *write_format(tmp_path / "sources", "geojson", geojson),
        *write_format(tmp_path / "sources", "azure-arm", {"broken.json": "not json"}),
    ]

    result = derive_and_build("geojson", sources, work)

    assert (result.format, result.is_success) == ("geojson", True)
    assert [outcome.document for outcome in result.documents] == list(geojson)


def test_setup_records_each_formats_result_with_the_failure_message(tmp_path, guarded):
    sources = [
        *write_format(tmp_path / "sources", "geojson", sized_documents("geojson", 3)),
        *write_format(tmp_path / "sources", "azure-arm", {"broken.json": "not json"}),
    ]
    output = tmp_path / "out_of_the_box.json"
    assert not output.exists()

    results = run_setup(output, sources)

    by_format = {result.format: result for result in results}
    assert {fmt: (result.is_success, result.stage) for fmt, result in by_format.items()} == {
        "geojson": (True, None),
        "azure-arm": (False, "derive"),
    }
    failure = by_format["azure-arm"].message
    assert "cannot be parsed" in failure
    written = strings_in(json.loads(output.read_text(encoding="utf-8")))
    assert {"geojson", "azure-arm", failure} <= written


def test_derive_and_build_on_fixtures_reaches_no_network(tmp_path, work, guarded):
    sources = write_format(tmp_path / "sources", "geojson", sized_documents("geojson", 3))

    result = derive_and_build("geojson", sources, work)

    assert (result.is_success, guarded) == (True, [])
