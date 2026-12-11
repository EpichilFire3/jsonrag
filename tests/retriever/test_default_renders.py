"""Every operation's default render is the one the experiments measured.

A render is inline-stub in unquoted notation, or the deepest budgeted pass under 4,000 o200k_base tokens when inline-stub
is over them. It is compared with the experiment records' own function, p3_agent.lists.render_default, on the same
document. One operation is over 4,000 tokens before any reference is expanded: the experiment sent it whole, and the
retriever sends a pruned tree.

A text of n words of "hello" is n tokens: o200k_base reads the first word as one token and each later " hello" as one.
"""

import json

import pytest
from matching_fixtures import count, expect_render, read_render

from jsonrag.openapi_retrievers import OpenAPI30Retriever, OpenAPI31Retriever, Swagger20Retriever
from p3_agent.lists import render_default


def hello(words):
    return " ".join(["hello"] * words)


def reference(name):
    return {"$ref": f"#/components/schemas/{name}"}


def content(schema):
    return {"content": {"application/json": {"schema": schema}}}


def answered(schema):
    return {"200": {"description": "Done", **content(schema)}}


def linked(**properties):
    """An object schema whose properties each reference the component named."""
    return {"type": "object", "properties": {name: reference(target) for name, target in properties.items()}}


REPORT_WORDS = hello(4500)

SHELTERS = {
    "openapi": "3.0.3",
    "info": {"title": "Shelters", "version": "1.4.0"},
    "paths": {
        # Dog twice, outside a cycle, and a reference inside an extension.
        "/adoptions": {
            "post": {
                "operationId": "adoptDog",
                "requestBody": content(reference("Dog")),
                "responses": answered(reference("Dog")),
                "x-sample": reference("Dog"),
            }
        },
        # A two-schema cycle, and a schema that references itself.
        "/owners": {"get": {"responses": answered(reference("Owner"))}},
        "/pedigrees": {
            "post": {"requestBody": content(reference("Pedigree")), "responses": answered(reference("Pedigree"))}
        },
        # Path-level parameters: one a reference, one the put declares itself. Servers are not copied.
        "/shelters/{shelterId}/dogs": {
            "servers": [{"url": "https://eu.shelters.example"}],
            "parameters": [
                {"$ref": "#/components/parameters/ShelterId"},
                {"name": "region", "in": "header", "schema": {"type": "string"}},
            ],
            "get": {
                "parameters": [{"name": "breed", "in": "query", "example": "whippet", "schema": {"type": "string"}}],
                "responses": answered({"type": "array", "items": reference("Dog")}),
            },
            "put": {
                "parameters": [{"name": "region", "in": "header", "required": True, "schema": {"type": "string"}}],
                "responses": {"204": {"description": "Replaced"}},
            },
        },
        # References that are left as written.
        "/notes": {
            "get": {"responses": answered({"oneOf": [reference("Missing"), {"$ref": "common.yaml#/Note"}]})},
        },
        # Property names that look like an extension and like a reference.
        "/labels": {"get": {"responses": answered(reference("Label"))}},
        # Over 4,000 tokens in full; the first pass cuts Record.
        "/intakes": {"post": {"requestBody": content(reference("Intake")), "responses": answered(reference("Dog"))}},
        # Pass 2 is over 4,000 tokens and pass 4 is under it again, because it marks the response's Driver $seen.
        "/transfers": {
            "post": {"requestBody": content(reference("Transfer")), "responses": answered(reference("Driver"))}
        },
        # 3,000 tokens of one schema, in full.
        "/visits": {"get": {"responses": answered(reference("Visit"))}},
        # Over 4,000 tokens before any reference is expanded.
        "/reports": {"get": {"description": REPORT_WORDS, "responses": answered(reference("Dog"))}},
    },
    "components": {
        "parameters": {
            "ShelterId": {"name": "shelterId", "in": "path", "required": True, "schema": {"type": "string"}},
        },
        "schemas": {
            "Dog": {"type": "object", "required": ["name"], "properties": {"name": {"type": "string"}}},
            "Owner": linked(kennel="Kennel"),
            "Kennel": linked(owner="Owner"),
            "Pedigree": linked(sire="Pedigree", dam="Pedigree"),
            "Label": {
                "type": "object",
                "properties": {"x-dog": reference("Dog"), "$ref": {"type": "string"}},
            },
            "Intake": linked(dog="Dog", record="Record"),
            "Record": {"type": "string", "description": hello(5000)},
            "Transfer": linked(route="Route"),
            "Route": linked(vehicle="Vehicle"),
            "Vehicle": linked(driver="Driver"),
            "Driver": linked(licence="Licence"),
            "Licence": {"type": "string", "description": hello(4500)},
            "Visit": {"type": "string", "description": hello(3000)},
        },
    },
}

OVER_THE_CAP = "/paths/~1reports/get"
WITHIN_THE_CAP = [
    pytest.param("/paths/~1adoptions/post", id="schema-twice"),
    pytest.param("/paths/~1owners/get", id="two-schema-cycle"),
    pytest.param("/paths/~1pedigrees/post", id="self-reference"),
    pytest.param("/paths/~1shelters~1{shelterId}~1dogs/get", id="inherits-path-parameters"),
    pytest.param("/paths/~1shelters~1{shelterId}~1dogs/put", id="redeclares-a-path-parameter"),
    pytest.param("/paths/~1notes/get", id="references-left-as-written"),
    pytest.param("/paths/~1labels/get", id="property-names"),
    pytest.param("/paths/~1intakes/post", id="budgeted"),
    pytest.param("/paths/~1transfers/post", id="budgeted-deepest-pass"),
    pytest.param("/paths/~1visits/get", id="3000-tokens-in-full"),
]


@pytest.fixture(scope="module")
def shelters():
    return OpenAPI30Retriever(json.dumps(SHELTERS))


@pytest.fixture(scope="module")
def original_shelters(build_original_graph):
    return build_original_graph(SHELTERS)


@pytest.mark.parametrize("pointer", WITHIN_THE_CAP)
def test_operation_render_equals_the_experiment_render(shelters, original_shelters, pointer):
    result = shelters.get(pointer)
    original = render_default(original_shelters, f"document#{pointer}")
    # The header carries the unit's id (spec Behaviour 1); the token count is that of the text written.
    assert (read_render(result.text, original.text, pointer), result.tokens, result.is_pruned) == (
        expect_render(original.text),
        count(result.text),
        False,
    )


def test_only_the_operation_over_the_cap_unexpanded_differs_from_the_experiment(shelters, original_shelters):
    result = shelters.get(OVER_THE_CAP)
    original = render_default(original_shelters, f"document#{OVER_THE_CAP}")
    assert (REPORT_WORDS in original.text, REPORT_WORDS in result.text) == (True, False)
    assert (result.is_pruned, result.tokens <= 4000) == (True, True)


SWAGGER_PETS = {
    "swagger": "2.0",
    "info": {"title": "Pets", "version": "1.0.0"},
    "paths": {
        "/pets/{petId}": {
            "parameters": [{"name": "petId", "in": "path", "required": True, "type": "string"}],
            "put": {
                "parameters": [{"name": "pet", "in": "body", "schema": {"$ref": "#/definitions/Pet"}}],
                "responses": {
                    "200": {"description": "Replaced", "schema": {"$ref": "#/definitions/Pet"}},
                    "404": {"$ref": "#/responses/NotFound"},
                },
            },
        }
    },
    "definitions": {"Pet": {"type": "object", "properties": {"parent": {"$ref": "#/definitions/Pet"}}}},
    "responses": {"NotFound": {"description": "Not found."}},
}
OPENAPI_3_1_PETS = {
    "openapi": "3.1.0",
    "info": {"title": "Pets", "version": "1.0.0"},
    "paths": {
        "/pets/{petId}": {
            "parameters": [{"name": "petId", "in": "path", "required": True, "schema": {"type": "string"}}],
            "put": {
                "requestBody": content({"$ref": "#/components/schemas/Pet", "description": "The new pet"}),
                "responses": answered(reference("Pet")),
            },
        }
    },
    "components": {"schemas": {"Pet": {"type": ["object", "null"], "properties": {"parent": reference("Pet")}}}},
}


@pytest.mark.parametrize(
    ("retriever_class", "document"),
    [
        pytest.param(Swagger20Retriever, SWAGGER_PETS, id="swagger-2.0"),
        pytest.param(OpenAPI31Retriever, OPENAPI_3_1_PETS, id="oas-3.1"),
    ],
)
def test_operation_render_equals_the_experiment_render_in_the_other_versions(
    build_original_graph, retriever_class, document
):
    result = retriever_class(json.dumps(document)).get("/paths/~1pets~1{petId}/put")
    original = render_default(build_original_graph(document), "document#/paths/~1pets~1{petId}/put")
    assert (read_render(result.text, original.text, "/paths/~1pets~1{petId}/put"), result.tokens) == (
        expect_render(original.text),
        count(result.text),
    )


GET_PETS = "/paths/~1pets/get"


@pytest.fixture
def build_render_of(change_document, build_original_graph):
    """Build the default render of an operation that is exactly the tokens given once its one reference is inlined.

    The render's header carries the unit's id (spec Behaviour 1), so the tokens around the description are those of the
    render the retriever writes at 1,000 words, checked first to be the experiment's render with the id in its header.
    """

    def build(tokens):
        def document(words):
            return change_document(
                "3.0",
                {
                    ("paths", "/pets", "get", "responses"): answered(reference("Pet")),
                    ("components", "schemas", "Pet"): {"type": "string", "description": hello(words)},
                },
            )

        original = render_default(build_original_graph(document(1000)), f"document#{GET_PETS}")
        written = OpenAPI30Retriever(json.dumps(document(1000))).get(GET_PETS)
        assert read_render(written.text, original.text, GET_PETS) == expect_render(original.text)
        around = count(written.text) - 1000
        return OpenAPI30Retriever(json.dumps(document(tokens - around))).get(GET_PETS)

    return build


def test_render_of_exactly_4000_tokens_is_not_cut(build_render_of):
    result = build_render_of(4000)
    assert (result.tokens, "$omitted" in result.text, result.is_pruned) == (4000, False, False)


def test_render_of_one_token_over_4000_falls_back_to_the_budgeted_pass(build_render_of):
    result = build_render_of(4001)
    assert ("hello" in result.text, result.closed_references, result.is_pruned) == (
        False,
        ("#/components/schemas/Pet",),
        False,
    )


def test_expansion_past_the_node_cap_is_abandoned_for_the_unexpanded_node(change_document, monkeypatch):
    # The operation is about 12 nodes as written and over 200 with Pet inlined, well under 4,000 tokens either way. An
    # expansion inlines a target once, so only a document of 2,000,000 nodes would pass the cap as it stands.
    monkeypatch.setattr("jsonrag.render.NODE_CAP", 50)
    document = change_document(
        "3.0",
        {
            ("paths", "/pets", "get"): {"responses": answered(reference("Pet"))},
            ("components", "schemas", "Pet"): {"type": "string", "enum": [f"breed-{n}" for n in range(200)]},
        },
    )
    result = OpenAPI30Retriever(json.dumps(document)).get(GET_PETS)
    assert ("breed-" in result.text, "#/components/schemas/Pet" in result.text, result.is_pruned) == (
        False,
        True,
        True,
    )
