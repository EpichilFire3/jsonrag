"""What the units-cap refusal says, and which builds the cap holds: the refusal of a document over the cap states the
document's unit count, the cap, that every primary unit is embedded unless the ranking is `lexical`, and how to raise
the cap with `max_units`. The default cap stays 13,524, a lexical build is held to it too, and a caller builds a larger
document by passing `max_units`.

The documents are SBOMs under the metaschema and mapping of linked_fixtures with no dependency entries, so a document has
as many units as it has components (as in test_units_limit.py). A count is read from the message with or without
thousands separators.
"""

import json
import re

import pytest
from linked_fixtures import SBOM_MAPPING, SBOM_METASCHEMA, bind

from jsonrag.loader import CapError

SbomRetriever = bind("SbomRetriever", SBOM_METASCHEMA, SBOM_MAPPING)


def make_sbom(units):
    return {"components": [{"name": f"c{number}"} for number in range(units)]}


def list_missing(message, numbers, words):
    """The numbers and words a refusal's message leaves out. Numbers are matched whole, separators taken out."""
    found = re.findall(r"\d+", message.replace(",", "").replace("_", ""))
    return [number for number in numbers if number not in found] + [word for word in words if word not in message]


def test_document_of_52601_units_is_refused_by_default_naming_its_count_the_cap_lexical_and_max_units():
    with pytest.raises(CapError) as refusal:
        SbomRetriever(json.dumps(make_sbom(52_601)))
    assert list_missing(str(refusal.value), ["52601", "13524"], ["lexical", "max_units"]) == []


def test_refusal_under_a_given_max_units_names_the_count_the_cap_lexical_and_max_units():
    with pytest.raises(CapError) as refusal:
        SbomRetriever(json.dumps(make_sbom(4)), max_units=3)
    assert list_missing(str(refusal.value), ["4", "3"], ["lexical", "max_units"]) == []


def test_lexical_build_over_the_default_cap_is_refused():
    with pytest.raises(CapError, match="max_units") as refusal:
        SbomRetriever(json.dumps(make_sbom(13_525)), ranking="lexical")
    assert (refusal.value.cap, refusal.value.limit) == ("units", 13_524)


def test_document_over_the_default_cap_builds_with_a_max_units_that_holds_it():
    retriever = SbomRetriever(json.dumps(make_sbom(13_525)), max_units=13_525, ranking="lexical")
    assert retriever.aggregate().units == 13_525
