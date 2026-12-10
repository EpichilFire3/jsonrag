"""A document whose default renders hold a number is saved, and the loaded retriever answers every public call as the built
one does. What a render shows of a number is whatever the built retriever shows; the loaded one
is held to that and to no spelling of the author's.

Each document is JSON text with one number, written as given, at every `maximum` in it. The OpenAPI document has it in a
query parameter's schema, shown by the render of listing the pets, and in a component's schema, shown by the render of
adding a pet, whose response refers to it. The CRD has it in one described field, shown by that field's result.

The numbers are one per way of writing one: an integer, a decimal, a decimal with a trailing zero whose value is whole and
one whose value is not, an exponent, and 2**53 + 1, the first integer a float cannot hold.
"""

import json
import re
from types import SimpleNamespace

import pytest
from saved_build_fixtures import ADD_PET, LIST_PETS, PET, answer_with
from test_saved_build_answers import RANKED_BUILD, RANKED_LOAD, build_and_load, describe_crd

from jsonrag.known_retrievers import KubernetesCRDV1Retriever
from jsonrag.openapi_retrievers import OpenAPI30Retriever

NUMBERS = [
    pytest.param("5", id="integer"),
    pytest.param("2.5", id="decimal"),
    pytest.param("5.0", id="whole-decimal-with-a-trailing-zero"),
    pytest.param("1.50", id="decimal-with-a-trailing-zero"),
    pytest.param("1e3", id="exponent"),
    pytest.param("9007199254740993", id="integer-beyond-2-to-the-53"),
]

SLOT = "the number goes here"
WEIGHT = {"type": "number", "maximum": SLOT}
SCALES = {
    "openapi": "3.0.3",
    "info": {"title": "Scales", "version": "1.0.0"},
    "paths": {
        "/pets": {
            "get": {
                "summary": "List the pets up to a weight",
                "operationId": "listPets",
                "parameters": [{"name": "weight", "in": "query", "schema": WEIGHT}],
                "responses": {"200": {"description": "Done"}},
            },
            "post": {"summary": "Add a pet", "operationId": "addPet", "responses": answer_with("Pet")},
        }
    },
    "components": {"schemas": {"Pet": {"type": "object", "properties": {"weight": WEIGHT}}}},
}

GADGET = describe_crd("Gadget", "size")
GADGET["spec"]["versions"][0]["schema"]["openAPIV3Schema"]["properties"]["spec"]["properties"]["size"]["maximum"] = SLOT
GADGET_SPEC = "/spec/versions/0/schema/openAPIV3Schema/properties/spec"
GADGET_SIZE = f"{GADGET_SPEC}/properties/size"
GADGET_QUERY = "the size of a gadget"

FROM_ONE = {"filters": [{"key": "maximum", "range": {"min": 1}}]}
MEDIAN = {"value": "maximum", "percentiles": [50]}


def list_calls(query, unit, node):
    """The public calls, each on arguments that reach a number of the document where the call takes any."""
    return [
        ("retrieve", {"query": query}),
        ("get", {"pointer": unit}),
        ("get", {"pointer": node}),
        ("expand", {"pointer": unit}),
        ("search", {"keyword": "maximum", "scope": "keys"}),
        ("search", FROM_ONE),
        ("search_arguments", {"arguments": FROM_ONE}),
        ("aggregate", MEDIAN),
        ("aggregate_arguments", {"arguments": MEDIAN}),
        ("find_pointers", {"jsonpath": "$..maximum"}),
        ("search_options", {}),
        ("list_values", {"key": "maximum"}),
        ("tool_specs", {}),
        ("call_tool", {"name": "search", "arguments": FROM_ONE}),
        ("call_tool", {"name": "aggregate", "arguments": MEDIAN}),
        ("call_tool", {"name": "get", "arguments": {"pointer": unit}, "schema": True}),
        ("call_tool", {"name": "expand", "arguments": {"pointer": unit}, "schema": True}),
        ("call_tool", {"name": "list_values", "arguments": {"key": "maximum"}}),
    ]


OPENAPI_CALLS = [
    *list_calls("add a pet", LIST_PETS, PET),
    ("get", {"pointer": ADD_PET}),
    ("call_tool", {"name": "find_operations", "arguments": {"query": "add a pet"}}),
    ("call_tool", {"name": "get_operation", "arguments": {"id": ADD_PET}}),
    ("call_tool", {"name": "search_text", "arguments": {"query": "weight"}}),
    ("call_tool", {"name": "expand_ref", "arguments": {"pointer": PET}}),
]
CRD_CALLS = list_calls(GADGET_QUERY, GADGET_SIZE, GADGET_SPEC)


def write_text(document, number):
    """The document as JSON text with the number, as written, in each slot."""
    return json.dumps(document).replace(json.dumps(SLOT), number)


def collect_answers(retriever, calls):
    return {f"{call} {json.dumps(arguments)}": getattr(retriever, call)(**arguments) for call, arguments in calls}


def list_errors(answers):
    return [call for call, answer in answers.items() if getattr(answer, "is_error", False)]


def read_maxima(text):
    """What a render shows after each `maximum`."""
    return re.findall(r"\bmaximum\W+([\w.+-]+)", text)


@pytest.fixture(scope="module", params=NUMBERS)
def scales(request, tmp_path_factory):
    """The OpenAPI document with one number: the number, the built retriever and the loaded one."""
    text = write_text(SCALES, request.param)
    pair = build_and_load(OpenAPI30Retriever, tmp_path_factory.mktemp("scales"), text)
    return SimpleNamespace(number=request.param, built=pair.built, loaded=pair.loaded)


@pytest.fixture(scope="module", params=NUMBERS)
def gadget(request, tmp_path_factory):
    """The same for the CRD."""
    text = write_text(GADGET, request.param)
    # A ranked list, so retrieve holds the field's result (spec Behaviour 3 puts the whole document first).
    directory = tmp_path_factory.mktemp("gadget")
    pair = build_and_load(KubernetesCRDV1Retriever, directory, text, RANKED_BUILD, RANKED_LOAD)
    return SimpleNamespace(number=request.param, built=pair.built, loaded=pair.loaded)


def test_loaded_openapi_retriever_with_a_number_answers_as_the_built_one(scales):
    answers = collect_answers(scales.loaded, OPENAPI_CALLS)
    assert answers == collect_answers(scales.built, OPENAPI_CALLS)
    assert list_errors(answers) == []


def test_loaded_render_shows_a_parameters_number_as_the_built_one_does(scales):
    built = read_maxima(scales.built.get(LIST_PETS).text)
    assert built != []
    assert read_maxima(scales.loaded.get(LIST_PETS).text) == built


def test_loaded_render_shows_a_components_number_as_the_built_one_does(scales):
    built = read_maxima(scales.built.get(ADD_PET).text)
    assert built != []
    assert read_maxima(scales.loaded.get(ADD_PET).text) == built


def test_loaded_crd_retriever_with_a_number_answers_as_the_built_one(gadget):
    answers = collect_answers(gadget.loaded, CRD_CALLS)
    assert answers == collect_answers(gadget.built, CRD_CALLS)
    assert list_errors(answers) == []


def test_loaded_field_result_shows_the_fields_number_as_the_built_one_does(gadget):
    built = {result.pointers[0]: result.text for result in gadget.built.retrieve(GADGET_QUERY).results}
    loaded = {result.pointers[0]: result.text for result in gadget.loaded.retrieve(GADGET_QUERY).results}
    assert read_maxima(built[GADGET_SIZE]) != []
    assert read_maxima(loaded[GADGET_SIZE]) == read_maxima(built[GADGET_SIZE])


def test_document_with_a_number_given_as_bytes_is_saved_and_loaded(tmp_path):
    pair = build_and_load(OpenAPI30Retriever, tmp_path, write_text(SCALES, "1.50").encode())
    built = read_maxima(pair.built.get(LIST_PETS).text)
    assert built != []
    assert read_maxima(pair.loaded.get(LIST_PETS).text) == built
