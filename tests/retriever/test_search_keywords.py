"""Direct search by keyword: what matches, which unit a match belongs to, and the order and number of the hits
(core-promotion spec, requirements 9, 16, 17, 20, 21, 37, 40, 49, 51, 52, 55 and 67).

In SHOP the word "refund" is in three descriptions: with "policy" in two words, alone in two words, and alone in 31. The
three operations are in a different order in the document, by relevance and by display name.
"""

import json

import pytest

from jsonrag.openapi_retrievers import OpenAPI30Retriever, OpenAPI31Retriever
from jsonrag.search import search_value


def operation(operation_id, **keys):
    return {"operationId": operation_id, "responses": {"200": {"description": "Done"}}, **keys}


def reference(name):
    return {"$ref": f"#/components/schemas/{name}"}


ANSWERS_PERSON = {"200": {"description": "Done", "content": {"application/json": {"schema": reference("Person")}}}}
REGION = {"name": "region", "in": "query", "description": "Which warehouse", "schema": {"type": "string"}}
SHOP = {
    "openapi": "3.0.3",
    "info": {"title": "Shop", "version": "1.0.0"},
    "paths": {
        "/zoo": {"get": operation("readZoo", description="refund notes")},
        "/alpha": {"post": operation("addAlpha", description="refund policy")},
        "/barn": {"get": operation("readBarn", description=" ".join(["refund"] + ["hello"] * 30))},
        "/zoo-annex": {"get": operation("readAnnex")},
        "/suppliers": {
            "parameters": [REGION],
            "post": operation("addOne", description="Sets the priority"),
            "get": operation("readAll", responses=ANSWERS_PERSON),
        },
        "/parked": {"summary": "Closed for now"},
    },
    "components": {
        "schemas": {
            "Person": {"properties": {"customer_id": {"type": "integer"}, "address": reference("Address")}},
            "Address": {"properties": {"street": {"type": "string"}}},
            "Loose": {"properties": {"priority": {"type": "string"}}},
        }
    },
}

ZOO = "/paths/~1zoo/get"
ALPHA = "/paths/~1alpha/post"
BARN = "/paths/~1barn/get"
ADD_ONE = "/paths/~1suppliers/post"
READ_ALL = "/paths/~1suppliers/get"
LOOSE = "/components/schemas/Loose"
EVERY_REFUND = {"key": "description", "prefix": "refund"}

# Eleven operations whose paths are in the document in reverse.
SHELVES = {
    "openapi": "3.0.3",
    "info": {"title": "Shelves", "version": "1.0.0"},
    "paths": {f"/shelf{number}": {"get": operation(f"readShelf{number}")} for number in range(11, 0, -1)},
}


@pytest.fixture(scope="module")
def shop():
    return OpenAPI30Retriever(json.dumps(SHOP))


@pytest.fixture(scope="module")
def shelves():
    return OpenAPI30Retriever(json.dumps(SHELVES))


@pytest.fixture
def build_with_stray_key(change_document):
    """A retriever whose document had the key `cache`, which the metaschema disallows, in its one operation."""

    def build():
        changes = {("paths", "/pets", "get", "cache"): {"ttl": "sixty"}}
        return OpenAPI30Retriever(json.dumps(change_document("3.0", changes)))

    return build


def list_pointers(hits):
    return [hit.pointer for hit in hits]


def list_matches(hits):
    """The unit and the matched pointers of each hit."""
    return [(hit.pointer, sorted(hit.matches)) for hit in hits]


@pytest.mark.parametrize(
    ("key", "pointer"),
    [
        pytest.param("homePort", "/homePort", id="camel-case"),
        pytest.param("home_port", "/home_port", id="snake-case"),
        pytest.param("home-port", "/home-port", id="kebab-case"),
        pytest.param("/home/port", "/~1home~1port", id="path-segments"),
    ],
)
def test_keyword_matches_one_word_of_an_identifier(key, pointer):
    hits = search_value({key: 1, "other": 2}, "port")
    assert list_matches(hits) == [("", [pointer])]


@pytest.mark.parametrize(
    ("arguments", "pointers"),
    [
        pytest.param({"scope": "keys"}, [LOOSE], id="keys"),
        pytest.param({"scope": "values"}, [ADD_ONE], id="values"),
        pytest.param({"scope": "both"}, [ADD_ONE, LOOSE], id="both"),
        pytest.param({}, [ADD_ONE, LOOSE], id="default"),
    ],
)
def test_scope_decides_whether_keys_or_values_are_searched(shop, arguments, pointers):
    assert list_pointers(shop.search("priority", sort="document", **arguments)) == pointers


def test_keyword_matches_a_row_holding_any_of_its_words(shop):
    hits = shop.search("policy priority", scope="values", sort="document")
    assert list_pointers(hits) == [ALPHA, ADD_ONE]


@pytest.mark.parametrize(
    "keyword",
    [pytest.param("refund NOT policy", id="operator"), pytest.param('"refund* (policy', id="unbalanced-quote")],
)
def test_full_text_syntax_in_a_keyword_is_read_as_words(shop, keyword):
    assert list_pointers(shop.search(keyword, sort="document")) == [ZOO, ALPHA, BARN]


def test_property_name_matches_and_the_tree_reaches_it(shop):
    (hit,) = shop.search("customer", scope="keys")
    assert (hit.pointer, hit.matches, hit.value["properties"]["customer_id"]) == (
        "/components/schemas/Person",
        ("/components/schemas/Person/properties/customer_id",),
        {"type": "integer"},
    )


@pytest.mark.parametrize(
    ("keyword", "pointer", "reached_by"),
    [
        pytest.param("customer", "/components/schemas/Person", (READ_ALL,), id="directly"),
        pytest.param("street", "/components/schemas/Address", (READ_ALL,), id="through-another-schema"),
        pytest.param("priority", LOOSE, (), id="by-none"),
    ],
)
def test_hit_in_a_component_schema_names_the_operations_that_reach_it(shop, keyword, pointer, reached_by):
    hits = shop.search(keyword, scope="keys")
    assert [(hit.pointer, hit.reached_by) for hit in hits] == [(pointer, reached_by)]


def test_hit_in_an_operation_has_no_reached_by(shop):
    assert [(hit.pointer, hit.reached_by) for hit in shop.search("policy")] == [(ALPHA, None)]


def test_path_match_counts_for_the_operation_the_method_filter_names(shop):
    hits = shop.search("suppliers", filters=[{"key": "method", "equals": "GET"}])
    # The method's match is the operation's own root.
    assert list_matches(hits) == [(READ_ALL, ["/paths/~1suppliers", READ_ALL])]


def test_operations_sharing_a_path_match_keep_their_document_order(shop):
    assert list_matches(shop.search("suppliers", sort="document")) == [
        (ADD_ONE, ["/paths/~1suppliers"]),
        (READ_ALL, ["/paths/~1suppliers"]),
    ]


def test_top_level_key_match_belongs_to_the_documents_root(shop):
    assert list_matches(shop.search("paths", scope="keys")) == [("", ["/paths"])]


def test_path_without_operations_is_a_hit_itself(shop):
    assert list_matches(shop.search("parked")) == [("/paths/~1parked", ["/paths/~1parked"])]


def test_path_level_parameter_match_belongs_to_the_path_item(shop):
    assert list_matches(shop.search("warehouse")) == [
        ("/paths/~1suppliers", ["/paths/~1suppliers/parameters/0/description"])
    ]


@pytest.mark.parametrize(
    ("arguments", "pointers"),
    [
        pytest.param({}, [ALPHA, ZOO, BARN], id="default"),
        pytest.param({"sort": "relevance"}, [ALPHA, ZOO, BARN], id="relevance"),
        pytest.param({"sort": "document"}, [ZOO, ALPHA, BARN], id="document"),
        # GET /barn, GET /zoo, POST /alpha.
        pytest.param({"sort": "name"}, [BARN, ZOO, ALPHA], id="name"),
    ],
)
def test_sort_orders_the_hits(shop, arguments, pointers):
    assert list_pointers(shop.search("refund policy", **arguments)) == pointers


def test_search_without_a_keyword_is_in_document_order(shop):
    assert list_pointers(shop.search(filters=[EVERY_REFUND])) == [ZOO, ALPHA, BARN]


@pytest.mark.parametrize(
    ("arguments", "last"),
    [
        pytest.param({}, 2, id="default-10"),
        pytest.param({"limit": 1}, 11, id="1"),
        pytest.param({"limit": 11}, 1, id="as-many-as-there-are"),
        pytest.param({"limit": 12}, 1, id="more-than-there-are"),
    ],
)
def test_limit_bounds_the_hits(shelves, arguments, last):
    hits = shelves.search(filters=[{"key": "operationId"}], **arguments)
    assert list_pointers(hits) == [f"/paths/~1shelf{number}/get" for number in range(11, last - 1, -1)]


def test_limit_keeps_the_most_relevant_hit(shop):
    assert list_pointers(shop.search("refund policy", limit=1)) == [ALPHA]


@pytest.mark.parametrize(
    ("within", "pointers"),
    [
        # /zoo-annex begins with the same text and is not inside /zoo.
        pytest.param("/paths/~1zoo", [ZOO], id="path"),
        pytest.param("/paths/~1suppliers", [ADD_ONE, READ_ALL], id="path-with-two-operations"),
        pytest.param("", [ZOO, ALPHA, BARN, "/paths/~1zoo-annex/get", ADD_ONE, READ_ALL], id="whole-document"),
    ],
)
def test_within_restricts_the_matches_to_a_subtree(shop, within, pointers):
    assert list_pointers(shop.search(filters=[{"key": "operationId"}], within=within)) == pointers


def test_document_without_operations_is_searched():
    document = {
        "openapi": "3.1.0",
        "info": {"title": "Pet events", "version": "1.0.0"},
        "webhooks": {"newPet": {"post": {"responses": {"200": {"description": "Parcel received"}}}}},
    }
    hits = OpenAPI31Retriever(json.dumps(document)).search("parcel")
    assert [(hit.pointer, hit.matches, hit.reached_by) for hit in hits] == [
        ("", ("/webhooks/newPet/post/responses/200/description",), ())
    ]


def test_omitted_key_is_in_no_search_hit(build_with_stray_key):
    # The match is the operation's root, so its tree holds everything the operation has.
    (hit,) = build_with_stray_key().search(filters=[{"key": "method", "equals": "GET"}])
    assert (hit.pointer, sorted(hit.value), "cache" in hit.text) == (
        "/paths/~1pets/get",
        ["parameters", "responses"],
        False,
    )


@pytest.mark.parametrize("keyword", ["cache", "ttl", "sixty"])
def test_keyword_naming_an_omitted_key_matches_nothing(build_with_stray_key, keyword):
    assert build_with_stray_key().search(keyword) == []
