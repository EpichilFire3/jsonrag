"""A mapping with several primary unit types: their units are ranked together, `retrieve` ranks only the types it is
given, the measured tools are find_unit and get_unit and take the type, and a type that is not primary is refused with
the primary types listed.

The metaschema and the mappings are a cookbook's, written here, so nothing in them is a fact of a real format. The
cookbook has two primary unit types, recipe and technique, and one that is not primary, cook. Each recipe has a closed
filter, cuisine, and each technique another, level. With four primary units, every one of them is in a top 10.
One more mapping has the recipe as its one primary type and a filter argument named `type`, whose values are courses.

The name of the type argument is read from the tool specs, so the tests pin no name for it: it is the one argument
get_unit takes that get_recipe, the get tool of the same cookbook with one primary type, does not.
"""

import json
import re

import pytest

from jsonrag.adapter import Adapter
from jsonrag.mapping import load_mapping
from jsonrag.retriever import Retriever

DRAFT_2020_12 = "https://json-schema.org/draft/2020-12/schema"

COOKBOOK_METASCHEMA = {
    "$schema": DRAFT_2020_12,
    "$id": "https://kitchen.example/cookbook/1",
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "recipes": {"type": "object"},
        "techniques": {"type": "object"},
        "cooks": {"type": "object"},
    },
}

BY_KEY = [{"kind": "token", "token": -1}]

ONE_TYPE_MAPPING = {
    "schema_version": "0.1.0",
    "unit_types": {
        "recipe": {"path": "$.recipes.*", "display_name": BY_KEY},
        "technique": {"path": "$.techniques.*", "display_name": BY_KEY},
        "cook": {"path": "$.cooks.*", "display_name": BY_KEY},
    },
    "primary_unit_type": "recipe",
    "views": {"short": [{"kind": "display_name"}, {"kind": "values", "path": "$.summary"}]},
    "document_card": {
        "fields": [
            {"kind": "values", "label": "Title", "path": "$.title"},
            {"kind": "count", "label": "Recipes", "unit_type": "recipe"},
        ]
    },
    "render_header": [{"kind": "display_name"}],
    "stub_line": [{"kind": "display_name"}],
    "name_map_keys": ["recipes", "techniques", "cooks"],
    "filter_keys": ["cuisine", "level"],
    "text_keys": ["summary"],
    "tools": {
        "find": "find_recipe",
        "get": "get_recipe",
        "filters": {"cuisine": {"description": "The cuisine.", "value": {"kind": "values", "path": "$.cuisine"}}},
    },
}

SEVERAL_TYPES_MAPPING = {
    **ONE_TYPE_MAPPING,
    "further_primary_unit_types": ["technique"],
    "tools": {
        "find": "find_recipe",
        "get": "get_recipe",
        "filters": {
            "cuisine": {"description": "The cuisine.", "value": {"kind": "values", "path": "$.cuisine"}},
            "level": {
                "description": "How hard the technique is.",
                "unit_type": "technique",
                "value": {"kind": "values", "path": "$.level"},
            },
        },
    },
}

# One primary type whose filter argument is named `type`: its value is a filter value of the recipes, not a unit type.
TYPE_FILTER_MAPPING = {
    **ONE_TYPE_MAPPING,
    "filter_keys": ["cuisine", "level", "type"],
    "tools": {
        "find": "find_recipe",
        "get": "get_recipe",
        "filters": {"type": {"description": "The course.", "value": {"kind": "values", "path": "$.type"}}},
    },
}

RECIPES = {
    "green-curry": {"summary": "A curry with basil and coconut.", "cuisine": "thai"},
    "risotto": {"summary": "Rice stirred slowly with stock.", "cuisine": "italian"},
}
TECHNIQUES = {
    "braising": {"summary": "Slow cooking in a little liquid.", "level": "basic"},
    "searing": {"summary": "Browning over high heat.", "level": "advanced"},
}
COOKS = {"ana": {"summary": "Writes the weeknight dishes."}}

COOKBOOK = {"title": "Weeknight cooking", "recipes": RECIPES, "techniques": TECHNIQUES, "cooks": COOKS}
NO_TECHNIQUES = {"title": "Recipes only", "recipes": RECIPES, "techniques": {}, "cooks": COOKS}
COURSED_RECIPES = {
    "green-curry": {**RECIPES["green-curry"], "type": "main"},
    "risotto": {**RECIPES["risotto"], "type": "side"},
}
COURSED_COOKBOOK = {**COOKBOOK, "recipes": COURSED_RECIPES}

RECIPE_POINTERS = {"/recipes/green-curry", "/recipes/risotto"}
TECHNIQUE_POINTERS = {"/techniques/braising", "/techniques/searing"}
UNIT_KEYS = ("green-curry", "risotto", "braising", "searing")

# The primary types an error lists, each as a whole word: "find_recipe" does not count as "recipe".
LISTS_PRIMARY_TYPES = r"(?s)(?=.*\brecipe\b)(?=.*\btechnique\b)"


def bind(directory, name, mapping):
    """A retriever class bound to the cookbook metaschema and an adapter of the mapping, written as a file first."""
    path = directory / f"{name}.mapping.json"
    path.write_text(json.dumps(mapping, indent=2), encoding="utf-8")
    attributes = {"metaschema": COOKBOOK_METASCHEMA, "adapter": Adapter(load_mapping(path))}
    return type(f"{name.title()}Retriever", (Retriever,), attributes)


def find_spec(retriever, name):
    """The measured tool spec of that name."""
    (spec,) = [spec for spec in retriever.tool_specs(schema=False).measured if spec.name == name]
    return spec


def list_arguments(spec):
    return set(spec.parameters.get("properties", {}))


def list_listed_keys(text):
    """Which of the four primary units' keys a tool's text names, in the order of UNIT_KEYS."""
    return [key for key in UNIT_KEYS if key in text]


@pytest.fixture(scope="module")
def mapping_directory(tmp_path_factory):
    return tmp_path_factory.mktemp("cookbook-mappings")


@pytest.fixture(scope="module")
def one_type(mapping_directory):
    return bind(mapping_directory, "single", ONE_TYPE_MAPPING)(json.dumps(COOKBOOK))


@pytest.fixture(scope="module")
def several_types_class(mapping_directory):
    return bind(mapping_directory, "several", SEVERAL_TYPES_MAPPING)


@pytest.fixture(scope="module")
def cookbook(several_types_class):
    return several_types_class(json.dumps(COOKBOOK))


@pytest.fixture(scope="module")
def recipes_only(several_types_class):
    return several_types_class(json.dumps(NO_TECHNIQUES))


@pytest.fixture(scope="module")
def type_argument(cookbook, one_type):
    """The argument the unit tools take the type by."""
    (argument,) = list_arguments(find_spec(cookbook, "get_unit")) - list_arguments(find_spec(one_type, "get_recipe"))
    return argument


def read_pointers(context):
    return {match.pointers[0] for match in context.results}


def test_units_of_every_primary_type_are_ranked_together(several_types_class):
    # A ranked list of at most ten, no whole document and no rest unit (spec Behaviours 2, 3 and 4).
    ranked = several_types_class(json.dumps(COOKBOOK), whole_document=False, rest_unit=False, result_cap=10)
    context = ranked.retrieve("slow cooking")
    assert read_pointers(context) == RECIPE_POINTERS | TECHNIQUE_POINTERS


@pytest.mark.parametrize(
    ("types", "expected"),
    [
        pytest.param(["technique"], TECHNIQUE_POINTERS, id="the-further-type"),
        pytest.param(["recipe"], RECIPE_POINTERS, id="the-first-type"),
        pytest.param(["recipe", "technique"], RECIPE_POINTERS | TECHNIQUE_POINTERS, id="both-types"),
        pytest.param(["technique", "technique"], TECHNIQUE_POINTERS, id="a-type-named-twice"),
    ],
)
def test_retrieve_with_types_ranks_only_those(cookbook, types, expected):
    context = cookbook.retrieve("slow cooking", types=types)
    assert read_pointers(context) == expected


@pytest.mark.parametrize(
    "asked",
    [
        pytest.param("pastry", id="unknown"),
        pytest.param("cook", id="non-primary"),
    ],
)
def test_retrieve_refuses_a_type_that_is_not_primary_listing_the_primary_types(cookbook, asked):
    with pytest.raises(ValueError, match=LISTS_PRIMARY_TYPES):
        cookbook.retrieve("slow cooking", types=[asked])


def test_primary_type_with_no_unit_in_the_document_ranks_nothing(recipes_only):
    context = recipes_only.retrieve("slow cooking", types=["technique"])
    assert list(context.results) == []


def test_one_primary_type_names_its_tools_from_the_mapping(one_type):
    names = {spec.name for spec in one_type.tool_specs(schema=False).measured}
    assert sorted(names & {"find_recipe", "get_recipe", "find_unit", "get_unit"}) == ["find_recipe", "get_recipe"]


def test_several_primary_types_name_their_tools_find_unit_and_get_unit(cookbook):
    names = {spec.name for spec in cookbook.tool_specs(schema=False).measured}
    assert sorted(names & {"find_recipe", "get_recipe", "find_unit", "get_unit"}) == ["find_unit", "get_unit"]


def test_get_unit_takes_one_argument_more_than_the_single_type_get(cookbook, one_type):
    extra = list_arguments(find_spec(cookbook, "get_unit")) - list_arguments(find_spec(one_type, "get_recipe"))
    assert len(extra) == 1


def test_find_unit_takes_the_type_argument(cookbook, type_argument):
    assert type_argument in list_arguments(find_spec(cookbook, "find_unit"))


def test_closed_filter_of_the_one_primary_type_is_a_find_argument(one_type):
    assert "cuisine" in list_arguments(find_spec(one_type, "find_recipe"))


def test_filter_argument_named_type_of_the_one_primary_type_filters_its_units(mapping_directory):
    retriever = bind(mapping_directory, "coursed", TYPE_FILTER_MAPPING)(json.dumps(COURSED_COOKBOOK))
    text, is_error = retriever.call_tool("find_recipe", {"query": "slow cooking", "type": "side"})
    assert (list_listed_keys(text), is_error) == (["risotto"], False)


def test_closed_filters_of_every_primary_type_are_find_unit_arguments(cookbook):
    assert sorted(list_arguments(find_spec(cookbook, "find_unit")) & {"cuisine", "level"}) == ["cuisine", "level"]


def test_find_unit_with_a_type_lists_only_units_of_that_type(cookbook, type_argument):
    text, is_error = cookbook.call_tool("find_unit", {"query": "slow cooking", type_argument: "technique"})
    assert (list_listed_keys(text), is_error) == (["braising", "searing"], False)


def test_find_unit_without_a_type_lists_units_of_every_primary_type(cookbook):
    text, is_error = cookbook.call_tool("find_unit", {"query": "slow cooking"})
    assert (list_listed_keys(text), is_error) == (["green-curry", "risotto", "braising", "searing"], False)


def test_find_unit_filter_of_a_further_type_keeps_only_matching_units(cookbook, type_argument):
    arguments = {"query": "slow cooking", type_argument: "technique", "level": "basic"}
    text, is_error = cookbook.call_tool("find_unit", arguments)
    assert (list_listed_keys(text), is_error) == (["braising"], False)


def test_get_unit_returns_the_unit_of_the_type_given(cookbook, type_argument):
    text, is_error = cookbook.call_tool("get_unit", {"id": "/techniques/braising", type_argument: "technique"})
    assert ("Slow cooking in a little liquid." in text, is_error) == (True, False)


@pytest.mark.parametrize(
    ("tool", "arguments", "asked"),
    [
        pytest.param("find_unit", {"query": "slow cooking"}, "pastry", id="find-unknown"),
        pytest.param("find_unit", {"query": "slow cooking"}, "cook", id="find-non-primary"),
        pytest.param("get_unit", {"id": "/techniques/braising"}, "pastry", id="get-unknown"),
    ],
)
def test_unit_tool_refuses_a_type_that_is_not_primary_listing_the_primary_types(
    cookbook, type_argument, tool, arguments, asked
):
    text, is_error = cookbook.call_tool(tool, {**arguments, type_argument: asked})
    assert (bool(re.search(LISTS_PRIMARY_TYPES, text)), is_error) == (True, True)


def test_find_unit_for_a_primary_type_with_no_unit_lists_nothing(recipes_only, type_argument):
    text, is_error = recipes_only.call_tool("find_unit", {"query": "slow cooking", type_argument: "technique"})
    assert (list_listed_keys(text), is_error) == ([], False)
