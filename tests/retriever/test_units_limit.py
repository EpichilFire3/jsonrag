"""The units limit of a build, `max_units`, which each document is held to, and the total byte limit of a YAML stream,
four times the limit of one document.

The documents of the units limit are SBOMs under the metaschema and mapping of linked_fixtures with no dependency entries,
so a document has as many units as it has components. A stream's documents are small OpenAPI ones, padded with spaces, which
are allowed after a JSON value, so the size is all that differs.
"""

import json
import re

import pytest
from document_set_fixtures import describe, enter_specs, write_bytes, write_document
from linked_fixtures import SBOM_MAPPING, SBOM_METASCHEMA, bind

from jsonrag.loader import CapError
from jsonrag.openapi_retrievers import OpenAPI30Retriever

SbomRetriever = bind("SbomRetriever", SBOM_METASCHEMA, SBOM_MAPPING)


@pytest.fixture
def specs(tmp_path, monkeypatch):
    enter_specs(tmp_path, monkeypatch)


def make_sbom(units):
    return {"components": [{"name": f"c{number}"} for number in range(units)]}


def list_missing(message, *parts):
    """The parts a refusal's message leaves out."""
    return [part for part in parts if part not in message]


@pytest.mark.parametrize("units", [pytest.param(1, id="lowest-limit"), pytest.param(3, id="another-limit")])
def test_document_of_exactly_max_units_builds(units):
    retriever = SbomRetriever(json.dumps(make_sbom(units)), max_units=units)
    assert retriever.aggregate().units == units


def test_document_over_max_units_is_refused_naming_the_argument():
    with pytest.raises(CapError, match="max_units") as refusal:
        SbomRetriever(json.dumps(make_sbom(4)), max_units=3)
    assert (refusal.value.cap, refusal.value.limit) == ("units", 3)


def test_document_over_13524_units_is_refused_by_default_naming_the_argument():
    with pytest.raises(CapError, match="max_units") as refusal:
        SbomRetriever(json.dumps(make_sbom(13_525)))
    assert (refusal.value.cap, refusal.value.limit) == ("units", 13_524)


def test_document_of_52601_units_is_refused_by_default_naming_its_count_the_cap_lexical_and_max_units():
    # The refusal states the count, the cap, that every primary unit is embedded unless the ranking is lexical, and how
    # to raise the cap. A number is matched whole, with or without thousands separators.
    with pytest.raises(CapError) as refusal:
        SbomRetriever(json.dumps(make_sbom(52_601)))
    message = str(refusal.value)
    numbers = re.findall(r"\d+", message.replace(",", "").replace("_", ""))
    assert list_missing(message, "lexical", "max_units") + list_missing(numbers, "52601", "13524") == []


def test_lexical_build_over_13524_units_is_refused_by_default():
    with pytest.raises(CapError, match="max_units") as refusal:
        SbomRetriever(json.dumps(make_sbom(13_525)), ranking="lexical")
    assert (refusal.value.cap, refusal.value.limit) == ("units", 13_524)


def test_document_over_13524_units_builds_with_a_max_units_that_holds_it():
    retriever = SbomRetriever(json.dumps(make_sbom(13_525)), max_units=13_525, ranking="lexical")
    assert retriever.aggregate().units == 13_525


def test_max_units_applies_to_each_document_of_a_set(specs):
    # Five units in all, and no document over three.
    documents = [write_document("apps.json", make_sbom(3)), write_document("libs.json", make_sbom(2))]
    assert SbomRetriever(documents, max_units=3).aggregate().units == 5


def test_document_of_a_set_over_max_units_is_named(specs):
    documents = [write_document("apps.json", make_sbom(3)), write_document("libs.json", make_sbom(4))]
    with pytest.raises(CapError) as refusal:
        SbomRetriever(documents, max_units=3)
    assert list_missing(str(refusal.value), "libs.json", "max_units") == []


@pytest.mark.parametrize("limit", [pytest.param(0, id="zero"), pytest.param(-1, id="negative")])
def test_max_units_below_1_is_refused_naming_the_argument(limit):
    with pytest.raises(ValueError, match="max_units"):
        SbomRetriever(json.dumps(make_sbom(1)), max_units=limit)


def write_five(total):
    """A stream of five OpenAPI documents, each at most 501 bytes, that is `total` bytes long (2,370 at least)."""
    documents = [
        json.dumps(describe(name, f"/{name}", "adoption desk")).encode().ljust(470)
        for name in ("pets", "dogs", "cats", "birds", "fish")
    ]
    return write_bytes("five.yaml", b"\n---\n".join(documents).ljust(total))


def test_stream_of_exactly_four_times_the_byte_limit_builds(specs):
    stream = write_five(2400)
    hits = OpenAPI30Retriever(stream, max_bytes=600).search("desk")
    assert (stream.stat().st_size, len(hits)) == (2400, 5)


def test_stream_one_byte_over_four_times_the_byte_limit_is_refused_naming_it_and_the_limit(specs):
    stream = write_five(2401)
    with pytest.raises(CapError) as refusal:
        OpenAPI30Retriever(stream, max_bytes=600)
    message = str(refusal.value).replace(",", "").replace("_", "")
    assert (stream.stat().st_size, list_missing(message, "five.yaml", "2400")) == (2401, [])


def test_stream_over_its_limit_is_refused_before_a_document_is_parsed(specs):
    # The first document is no YAML, so a reader that parses it raises the parse error, which is no CapError.
    documents = [b"paths: {/pets: [", *[b"{}".ljust(500)] * 5]
    stream = write_bytes("broken.yaml", b"\n---\n".join(documents))
    with pytest.raises(CapError) as refusal:
        OpenAPI30Retriever(stream, max_bytes=600)
    assert "2400" in str(refusal.value).replace(",", "").replace("_", "")
