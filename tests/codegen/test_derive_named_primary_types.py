"""The derive command's option that names the primary unit types: the named candidates replace the rule's picks, and an
unknown, ambiguous or repeated name stops the command with the candidates listed.

The small cases are those of test_derive_unit_types.py, whose picks without the option that file states: the noted book's
rule picks `note`, the report's `finding` and then `check`. The OpenAPI spec is written here: three operations of a few
words beside six component schemas of long descriptions, so the schemas hold nearly all of its bytes and prose. Two lists of
the cabinet have members of one name, `entries`, at two places, and no definition of their own.
"""

import json
import re

import pytest
from derive_cases import DRAFT_2020_12, OUTPUT, STRING, Case, bind_derived, run_derive, words, write_case
from test_derive_unit_types import NOTED_BOOK, REPORT

from jsonrag.codegen import write_retrievers
from jsonrag.derive import write_mapping
from jsonrag.derive_units import DeriveError
from jsonrag.mapping import load_mapping

OAS_3_0 = "https://spec.openapis.org/oas/3.0/schema/2024-10-18"

SPEC = {
    "openapi": "3.0.3",
    "info": {"title": "Shop", "version": "1.0.0"},
    "paths": {
        "/orders": {
            "get": {"operationId": "listOrders", "responses": {"200": {"description": "ok"}}},
            "post": {"operationId": "addOrder", "responses": {"200": {"description": "ok"}}},
        },
        "/carts": {"get": {"operationId": "listCarts", "responses": {"200": {"description": "ok"}}}},
    },
    "components": {
        "schemas": {
            name: {"type": "object", "description": words(name.lower(), 60)}
            for name in ("Order", "Cart", "Customer", "Address", "Payment", "Refund")
        }
    },
}
OPERATIONS = {"/paths/~1orders/get", "/paths/~1orders/post", "/paths/~1carts/get"}

SHELF_ENTRY = {"type": "object", "properties": {"label": STRING, "text": STRING}}
DRAWER_ENTRY = {"type": "object", "properties": {"code": STRING, "note": STRING}}
DRAWER = {"type": "object", "properties": {"entries": {"type": "array", "items": DRAWER_ENTRY}}}
CABINET = Case(
    {
        "cabinet.schema.json": {
            "$schema": DRAFT_2020_12,
            "type": "object",
            "properties": {
                "shelf": {"type": "object", "properties": {"entries": {"type": "array", "items": SHELF_ENTRY}}},
                "room": {"type": "object", "properties": {"drawer": DRAWER}},
            },
        }
    },
    "cabinet.schema.json",
    {
        "cabinet.json": {
            "shelf": {
                "entries": [{"label": "S1", "text": words("one", 30)}, {"label": "S2", "text": words("two", 30)}]
            },
            "room": {
                "drawer": {
                    "entries": [{"code": "D1", "note": words("six", 30)}, {"code": "D2", "note": words("ten", 30)}]
                }
            },
        }
    },
)


def derive_named(project, case, *named):
    metaschema, samples = write_case(project, case)
    return write_mapping(str(metaschema), samples, project.root / OUTPUT, primary_types=named)


def refuse_named(project, case, *named):
    """What the derive command says when it stops for these names, after checking that it wrote nothing."""
    metaschema, samples = write_case(project, case)
    before = project.read_files()
    with pytest.raises(DeriveError) as refusal:
        write_mapping(str(metaschema), samples, project.root / OUTPUT, primary_types=named)
    assert project.read_files() == before
    return str(refusal.value)


@pytest.mark.parametrize(
    ("case", "named"),
    [
        pytest.param(NOTED_BOOK, ("chapter",), id="a-type-the-rule-does-not-pick"),
        pytest.param(REPORT, ("check",), id="one-of-the-two-the-rule-picks"),
        pytest.param(REPORT, ("check", "finding"), id="two-in-the-order-given"),
        pytest.param(REPORT, ("finding", "check"), id="two-in-the-other-order"),
    ],
)
def test_named_candidates_are_the_primary_types_in_the_order_given(project, no_hosted_endpoint, case, named):
    assert load_mapping(derive_named(project, case, *named)).primary_unit_types == named


def test_type_that_encloses_named_units_is_a_non_primary_unit_type(project, no_hosted_endpoint):
    mapping = load_mapping(derive_named(project, NOTED_BOOK, "note"))
    assert (mapping.primary_unit_types, "chapter" in mapping.unit_types) == (("note",), True)


def test_rule_does_not_pick_the_operation_of_the_spec(project, no_hosted_endpoint):
    # What the next test's option is for.
    sample = project.write("shop.json", SPEC)
    mapping = load_mapping(write_mapping(OAS_3_0, [sample], project.root / OUTPUT))
    assert "operation" not in mapping.primary_unit_types


def test_mapping_of_the_named_operation_builds_a_retriever_over_the_spec(project, import_file):
    sample = project.write("shop.json", SPEC)
    output = project.root / OUTPUT
    completed = run_derive(OAS_3_0, output, sample, "--primary-type", "operation")
    assert completed.returncode == 0, completed.stderr
    assert load_mapping(output).primary_unit_types == ("operation",)
    manifest = project.list_entries({"metaschema": OAS_3_0, "mapping": output.name})
    retriever = import_file(write_retrievers(manifest)).KitchenRetriever(
        json.dumps(SPEC), whole_document=False, rest_unit=False, result_cap=10
    )
    assert {result.pointers[0] for result in retriever.retrieve("orders").results} == OPERATIONS


def test_option_given_twice_names_two_primary_types(project):
    metaschema, samples = write_case(project, REPORT)
    output = project.root / OUTPUT
    completed = run_derive(metaschema, output, *samples, "--primary-type", "check", "--primary-type", "finding")
    assert completed.returncode == 0, completed.stderr
    assert load_mapping(output).primary_unit_types == ("check", "finding")


def test_name_of_no_candidate_stops_the_command_listing_the_candidates(project, no_hosted_endpoint):
    message = refuse_named(project, NOTED_BOOK, "paragraph")
    assert [name for name in ("paragraph", "chapter", "note") if not re.search(rf"\b{name}\b", message)] == []


def test_candidate_named_twice_stops_the_command_naming_it(project, no_hosted_endpoint):
    # A repeated name stops the command with the candidates listed, as an unknown one does. The noted book's candidates
    # are `chapter` and `note`; `chapter` is the one named twice.
    message = refuse_named(project, NOTED_BOOK, "chapter", "chapter")
    assert [name for name in ("chapter", "note") if not re.search(rf"\b{name}\b", message)] == []


def list_paths(message):
    """The JSONPaths a message lists, punctuation after one left off."""
    return [path.rstrip(".,;:)") for path in re.findall(r"\$[^\s,;]+", message)]


def test_name_two_candidates_have_stops_the_command_listing_the_path_of_each(project, no_hosted_endpoint):
    paths = list_paths(refuse_named(project, CABINET, "entries"))
    assert {place for place in ("shelf", "drawer") for path in paths if place in path} == {"shelf", "drawer"}


def test_path_the_refusal_lists_is_accepted_in_place_of_the_name(project, import_file, no_hosted_endpoint):
    (path,) = {path for path in list_paths(refuse_named(project, CABINET, "entries")) if "drawer" in path}
    output = derive_named(project, CABINET, path)
    retriever = bind_derived(project, import_file, CABINET, output)(
        json.dumps(CABINET.samples["cabinet.json"]), whole_document=False, rest_unit=False, result_cap=10
    )
    ranked = {result.pointers[0] for result in retriever.retrieve("what is in the drawer").results}
    assert ranked == {"/room/drawer/entries/0", "/room/drawer/entries/1"}


def test_command_stopped_by_a_name_exits_with_an_error_writing_nothing(project):
    metaschema, samples = write_case(project, NOTED_BOOK)
    before = project.read_files()
    completed = run_derive(metaschema, project.root / OUTPUT, *samples, "--primary-type", "paragraph")
    missing = [name for name in ("paragraph", "chapter", "note") if not re.search(rf"\b{name}\b", completed.stderr)]
    assert (completed.returncode != 0, missing, project.read_files()) == (True, [], before), completed.stderr
