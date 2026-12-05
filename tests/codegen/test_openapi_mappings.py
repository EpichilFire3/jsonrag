"""What the three hand-written OpenAPI mappings declare.

A mapping's JSONPaths are run on one small document per version and compared by what they select, because one path has
several spellings. The documents hold no reference, so the document as written is its own reference-transparent view.
Building the views' texts and the card from a document is not tested here.
"""

from types import SimpleNamespace

import jsonpath_rfc9535
import pytest

from jsonrag import openapi_retrievers
from jsonrag.adapter import Adapter, dump_adapter
from jsonrag.mapping import load_mapping

INFO = {"title": "Pet Store", "version": "1.2.0"}
LIST_PETS = {
    "operationId": "listPets",
    "tags": ["pets"],
    "summary": "List pets",
    "description": "Returns every pet.",
    "parameters": [{"name": "limit", "in": "query"}],
    "responses": {"200": {"description": "Pets"}},
}
TENANT = {"name": "tenant", "in": "header"}
API_KEY = {"type": "apiKey", "name": "X-Key", "in": "header"}
PET = {"type": "object", "properties": {"id": {"type": "string"}}}
BODY_PARAMETER = {"name": "pet", "in": "body", "schema": {"type": "object"}}
REQUEST_BODY = {"content": {"application/json": {"schema": {"type": "object"}}}}
DRY_RUN = {"name": "dryRun", "in": "query"}

SWAGGER_2_0 = SimpleNamespace(
    file="swagger_2_0.json",
    retriever="Swagger20Retriever",
    version_path="$.swagger",
    servers=["api.example.com", "/v1"],
    methods=["delete", "get", "head", "options", "patch", "post", "put"],
    create_pet={"operationId": "createPet", "parameters": [DRY_RUN, BODY_PARAMETER]},
    # A Swagger 2.0 body parameter is not a requestBody, so the full view, which drops only requestBody, keeps it.
    full_view_omits=[],
    security_schemes={"key": API_KEY},
    schemas={"Pet": PET},
    document={
        "swagger": "2.0",
        "info": INFO,
        "host": "api.example.com",
        "basePath": "/v1",
        "paths": {"/pets": {"parameters": [TENANT], "get": LIST_PETS}},
        "securityDefinitions": {"key": API_KEY},
        "definitions": {"Pet": PET},
    },
)


def describe_openapi_3(file, retriever, version):
    """The same facts for an OpenAPI 3 version, whose documents have one layout."""
    return SimpleNamespace(
        file=file,
        retriever=retriever,
        version_path="$.openapi",
        servers=["https://api.example.com/v1"],
        methods=["delete", "get", "head", "options", "patch", "post", "put", "trace"],
        create_pet={"operationId": "createPet", "parameters": [DRY_RUN], "requestBody": REQUEST_BODY},
        full_view_omits=[REQUEST_BODY],
        security_schemes={"key": API_KEY},
        schemas={"Pet": PET},
        document={
            "openapi": version,
            "info": INFO,
            "servers": [{"url": "https://api.example.com/v1"}],
            "paths": {"/pets": {"parameters": [TENANT], "get": LIST_PETS}},
            "components": {"securitySchemes": {"key": API_KEY}, "schemas": {"Pet": PET}},
        },
    )


@pytest.fixture(
    params=[
        pytest.param(SWAGGER_2_0, id="swagger-2.0"),
        pytest.param(describe_openapi_3("openapi_3_0.json", "OpenAPI30Retriever", "3.0.3"), id="oas-3.0"),
        pytest.param(describe_openapi_3("openapi_3_1.json", "OpenAPI31Retriever", "3.1.0"), id="oas-3.1"),
    ]
)
def openapi(request):
    """One OpenAPI version: its mapping file, its generated class and a small document."""
    return request.param


@pytest.fixture
def mapping(openapi, package_directory):
    """The hand-written mapping of the version, validated against the mapping's schema."""
    return load_mapping(package_directory / "mappings" / openapi.file)


def select_values(parts, unit, document):
    """Every value the JSONPath parts select for a unit."""
    roots = {"unit": unit, "document": document}
    return [
        value
        for part in parts
        if part.kind == "values"
        for value in jsonpath_rfc9535.findall(part.path, roots[part.root])
    ]


def read_part(part, mapping, tokens, unit):
    """The texts of a part for an operation whose JSON Pointer has these tokens."""
    if part.kind == "display_name":
        names = mapping.unit_types["operation"].display_name
        return [text for name in names for text in read_part(name, mapping, tokens, unit)]
    if part.kind == "token":
        token = tokens[part.token]
        return [part.prefix + (token.upper() if part.is_upper else token)]
    return [part.prefix + value for value in jsonpath_rfc9535.findall(part.path, unit)]


def count_kind(parts, kind):
    return [part.kind for part in parts].count(kind)


def test_operation_is_the_primary_unit_type(mapping):
    assert mapping.primary_unit_type == "operation"


def test_operation_units_are_the_methods_of_a_path_item(openapi, mapping):
    item = {method: {"operationId": method} for method in openapi.methods}
    document = {**openapi.document, "paths": {"/pets": {"parameters": [TENANT], "x-owner": {"team": "pets"}, **item}}}
    units = jsonpath_rfc9535.findall(mapping.unit_types["operation"].path, document)
    assert sorted(units, key=str) == sorted(item.values(), key=str)


def test_terse_view_is_the_display_name_and_summary(openapi, mapping):
    view = mapping.views["terse"]
    selected = select_values(view, LIST_PETS, openapi.document)
    assert (count_kind(view, "display_name"), selected) == (1, ["List pets"])


def test_descriptive_view_adds_document_title_description_and_parameter_names(openapi, mapping):
    view = mapping.views["descriptive"]
    selected = select_values(view, LIST_PETS, openapi.document)
    assert (count_kind(view, "display_name"), sorted(selected)) == (
        1,
        ["List pets", "Pet Store", "Returns every pet.", "limit"],
    )


def test_full_view_is_the_unit_as_json_without_its_request_body(openapi, mapping):
    view = mapping.views["full"]
    json_part = view[-1]
    omitted = [value for path in json_part.omit for value in jsonpath_rfc9535.findall(path, openapi.create_pet)]
    assert ([part.kind for part in view], omitted) == (["display_name", "json"], openapi.full_view_omits)


def test_full_view_leaves_examples_out(mapping):
    (json_part,) = [part for part in mapping.views["full"] if part.kind == "json"]
    assert {"example", "examples"} <= set(json_part.omit_keys)


def test_inherited_context_is_the_path_level_parameters_alone(openapi, mapping):
    (context,) = mapping.inherited_context
    ancestors = jsonpath_rfc9535.findall(mapping.unit_types[context.ancestor].path, openapi.document)
    assert (context.unit_type, context.key, ancestors) == (
        "operation",
        "parameters",
        [openapi.document["paths"]["/pets"]],
    )


def test_document_card_has_the_title_version_and_servers(openapi, mapping):
    fields = mapping.document_card.fields
    path_lists = [[field.path] for field in fields if field.kind == "values"]
    path_lists += [field.paths for field in fields if field.kind == "concatenated"]
    selected = [
        [value for path in paths for value in jsonpath_rfc9535.findall(path, openapi.document)] for paths in path_lists
    ]
    expected = [["Pet Store"], ["1.2.0"], openapi.servers]
    assert [values for values in expected if values not in selected] == []


def test_document_card_has_the_auth_schemes(openapi, mapping):
    (field,) = [field for field in mapping.document_card.fields if field.kind == "entries"]
    # The path may select the name map or each of its entries.
    assert jsonpath_rfc9535.findall(field.path, openapi.document) in ([openapi.security_schemes], [API_KEY])


def test_document_card_counts_the_operations(mapping):
    assert [field.unit_type for field in mapping.document_card.fields if field.kind == "count"] == ["operation"]


def test_document_card_tallies_the_operations_of_each_tag(mapping):
    tallies = [field for field in mapping.document_card.fields if field.kind == "tally"]
    assert [(field.unit_type, jsonpath_rfc9535.findall(field.path, LIST_PETS)) for field in tallies] == [
        ("operation", ["pets"])
    ]


def test_render_header_is_the_upper_case_method_then_the_path(mapping):
    tokens = ["paths", "/pets", "get"]
    texts = [text for part in mapping.render_header for text in read_part(part, mapping, tokens, LIST_PETS)]
    # A space may be a part's prefix or what joins the parts.
    assert " ".join(" ".join(texts).split()) == "GET /pets"


def test_mapping_states_where_a_document_declares_its_version(openapi, mapping):
    assert mapping.version.path == openapi.version_path


@pytest.mark.parametrize(
    ("file", "declared", "is_accepted"),
    [
        pytest.param("swagger_2_0.json", "2.0", True, id="swagger-2.0-takes-2.0"),
        pytest.param("swagger_2_0.json", "1.2", False, id="swagger-2.0-refuses-1.2"),
        pytest.param("swagger_2_0.json", "3.0.3", False, id="swagger-2.0-refuses-3.0.3"),
        pytest.param("openapi_3_0.json", "3.0.0", True, id="oas-3.0-takes-3.0.0"),
        pytest.param("openapi_3_0.json", "3.0.4", True, id="oas-3.0-takes-3.0.4"),
        pytest.param("openapi_3_0.json", "3.1.0", False, id="oas-3.0-refuses-3.1.0"),
        pytest.param("openapi_3_0.json", "2.0", False, id="oas-3.0-refuses-2.0"),
        pytest.param("openapi_3_1.json", "3.1.0", True, id="oas-3.1-takes-3.1.0"),
        pytest.param("openapi_3_1.json", "3.1.2", True, id="oas-3.1-takes-3.1.2"),
        pytest.param("openapi_3_1.json", "3.0.4", False, id="oas-3.1-refuses-3.0.4"),
        pytest.param("openapi_3_1.json", "3.2.0", False, id="oas-3.1-refuses-3.2.0"),
        pytest.param("openapi_3_1.json", "3.10.0", False, id="oas-3.1-refuses-3.10.0"),
        pytest.param("openapi_3_1.json", "3-1-0", False, id="oas-3.1-refuses-other-separators"),
    ],
)
def test_mapping_accepts_only_the_versions_of_its_metaschema(package_directory, file, declared, is_accepted):
    adapter = Adapter(load_mapping(package_directory / "mappings" / file))
    assert adapter.accepts_version(declared) is is_accepted


def test_mapping_states_where_component_schemas_live(openapi, mapping):
    selected = [
        value for path in mapping.component_schemas.paths for value in jsonpath_rfc9535.findall(path, openapi.document)
    ]
    # A path may select the name map or each of its schemas.
    assert selected in ([openapi.schemas], [PET])


def test_properties_is_a_name_map_key(mapping):
    assert "properties" in mapping.name_map_keys


def test_measured_tools_are_find_operations_and_get_operation(mapping):
    assert (mapping.tools.find, mapping.tools.get) == ("find_operations", "get_operation")


def test_measured_tools_filter_by_http_method_and_tag(mapping):
    tokens = ["paths", "/pets", "get"]
    compared = [
        text.lower()
        for argument in mapping.tools.filters.values()
        for text in read_part(argument.value, mapping, tokens, LIST_PETS)
    ]
    assert sorted(compared) == ["get", "pets"]


def test_openapi_adapter_dumps_as_its_mapping_file_with_no_override(openapi, mapping):
    dump = dump_adapter(getattr(openapi_retrievers, openapi.retriever).adapter)
    assert (dump.mapping, dump.overrides) == (mapping, ())
