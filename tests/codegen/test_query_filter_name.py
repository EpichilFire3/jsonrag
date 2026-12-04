"""No measured tool has a filter named `query`, which is the find tool's own argument: a mapping that declares one is refused
when it is loaded, and the derive command never writes one (generalization spec, Addendum 2, Failure 70; ticket criterion
12).

A closed key called `query` gives an argument with its type's name in front, as two places that share a key do. How the two
are joined the spec does not say, so the argument is read for its start and its end.
"""

import copy
import json

import pytest
from derive_cases import AUTUMN, CATALOG_METASCHEMA, PART_RECORD, SPRING, Case, derive_case
from pydantic import ValidationError

from jsonrag.mapping import load_mapping

QUERIED_PART = {
    **PART_RECORD,
    "properties": {**PART_RECORD["properties"], "query": {"enum": ["open", "answered"]}},
}


def ask(document):
    """The document with a query in each part, which differs between parts."""
    asked = copy.deepcopy(document)
    for index, each in enumerate(asked["parts"]):
        each["query"] = ("open", "answered", "open")[index]
    return asked


QUERIED_CATALOG = Case(
    {"catalog.schema.json": {**CATALOG_METASCHEMA, "$defs": {"partRecord": QUERIED_PART}}},
    "catalog.schema.json",
    {"spring.json": ask(SPRING), "autumn.json": ask(AUTUMN)},
)


def test_mapping_with_a_filter_named_query_is_refused_naming_it(project, kitchen_mapping, read_refusal_messages):
    filters = kitchen_mapping["tools"]["filters"]
    filters["query"] = filters.pop("cuisine")
    path = project.write("queried.mapping.json", kitchen_mapping)
    with pytest.raises(ValidationError) as refusal:
        load_mapping(path)
    # The messages leave out the echoed input, which holds the name whatever the error is.
    assert "query" in read_refusal_messages(refusal)


def test_derived_filter_of_a_closed_key_called_query_has_its_types_name_in_front(project, no_hosted_endpoint):
    written = json.loads(derive_case(project, QUERIED_CATALOG).read_text(encoding="utf-8"))
    names = [name for name, argument in written["tools"]["filters"].items() if "query" in json.dumps(argument["value"])]
    assert [(name.startswith("part_record"), name.endswith("query")) for name in names] == [(True, True)]
