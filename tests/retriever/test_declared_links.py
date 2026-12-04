"""Links a mapping declares that are not `$ref`, as edges of the unit graph that search filters by in both directions,
with `links_to` and `linked_from`. A value that names no single unit is a diagnostic and no edge.

SBOM (linked_fixtures) names the linking unit by a value and the targets by an id property. LINT_REPORT names targets
by a list position, a name-map key, and an id property behind a fixed prefix; its later results hold values that name
no unit, or two. SARIF_LOG has two runs whose results name a rule by its position in their own run's rules, which only
a link's scope_depth tells apart.
"""

import json

import pytest
from linked_fixtures import CURL, GIT, NGINX, OPENSSL, ZLIB, bind, build_sbom, list_hits

from jsonrag.search_arguments import SearchRefused

LINT_METASCHEMA = {"$schema": "https://json-schema.org/draft/2020-12/schema", "type": "object"}

LINT_REPORT = {
    "rules": [
        {"id": "R1", "title": "No eval"},
        {"id": "R2", "title": "No raw queries"},
        {"id": "R3", "title": "First twin"},
        {"id": "R3", "title": "Second twin"},
    ],
    "checks": {"lint": {"tool": "eslint"}, "types": {"tool": "tsc"}},
    "results": [
        {"message": "found by position", "ruleIndex": 1},
        {"message": "found by key", "check": "lint"},
        {"message": "found by id", "ruleRef": "rule:R1"},
        {"message": "written without the prefix", "ruleRef": "R2"},
        {"message": "an id no rule has", "ruleRef": "rule:R9"},
        {"message": "an id two rules share", "ruleRef": "rule:R3"},
        {"message": "a position past the list", "ruleIndex": 7},
        {"message": "a key no check has", "check": "style"},
    ],
}

LINT_MAPPING = {
    "schema_version": "0.1.0",
    "unit_types": {
        "rule": {"path": "$.rules[*]", "display_name": [{"kind": "values", "path": "$.id"}]},
        "check": {"path": "$.checks.*", "display_name": [{"kind": "token", "token": -1}]},
        "result": {"path": "$.results[*]", "display_name": [{"kind": "values", "path": "$.message"}]},
    },
    "primary_unit_type": "result",
    "views": {"terse": [{"kind": "display_name"}]},
    "links": [
        {
            "path": "$.results[*]",
            "target": {"values": "$.ruleIndex", "unit_type": "rule", "by": {"kind": "position"}},
        },
        {
            "path": "$.results[*]",
            "target": {"values": "$.check", "unit_type": "check", "by": {"kind": "key"}},
        },
        {
            "path": "$.results[*]",
            "target": {
                "values": "$.ruleRef",
                "unit_type": "rule",
                "by": {"kind": "id", "path": "$.id"},
                "prefix": "rule:",
            },
        },
    ],
    "document_card": {"fields": [{"kind": "count", "label": "Results", "unit_type": "result"}]},
    "render_header": [{"kind": "display_name"}],
    "stub_line": [{"kind": "display_name"}],
    "name_map_keys": ["checks"],
    "filter_keys": [],
    "text_keys": ["message", "title"],
    "tools": {"find": "find_results", "get": "get_result", "filters": {}},
}

SARIF_LOG = {
    "runs": [
        {
            "rules": [{"id": "A0"}, {"id": "A1"}],
            "results": [{"message": "first run result", "ruleIndex": 1}],
        },
        {
            "rules": [{"id": "B0"}, {"id": "B1"}],
            "results": [{"message": "second run result", "ruleIndex": 0}],
        },
    ]
}

SARIF_RESULTS = [
    pytest.param("/runs/0/results/0", ["/runs/0/rules/1"], id="first-run"),
    pytest.param("/runs/1/results/0", ["/runs/1/rules/0"], id="second-run"),
]


def make_sarif_mapping(scope_depth=None):
    """Results naming a rule by its position; scope_depth None leaves the field out, which is the default 0."""
    target = {"values": "$.ruleIndex", "unit_type": "rule", "by": {"kind": "position"}}
    if scope_depth is not None:
        target["scope_depth"] = scope_depth
    return {
        "schema_version": "0.1.0",
        "unit_types": {
            "rule": {"path": "$.runs[*].rules[*]", "display_name": [{"kind": "values", "path": "$.id"}]},
            "result": {"path": "$.runs[*].results[*]", "display_name": [{"kind": "values", "path": "$.message"}]},
        },
        "primary_unit_type": "result",
        "views": {"terse": [{"kind": "display_name"}]},
        "links": [{"path": "$.runs[*].results[*]", "target": target}],
        "document_card": {"fields": [{"kind": "count", "label": "Results", "unit_type": "result"}]},
        "render_header": [{"kind": "display_name"}],
        "stub_line": [{"kind": "display_name"}],
        "name_map_keys": [],
        "filter_keys": [],
        "text_keys": ["message"],
        "tools": {"find": "find_results", "get": "get_result", "filters": {}},
    }


UNRESOLVED_RESULTS = [
    pytest.param("/results/3", id="value-without-the-prefix"),
    pytest.param("/results/4", id="id-no-unit-has"),
    pytest.param("/results/5", id="two-units-share-the-id"),
    pytest.param("/results/6", id="position-past-the-list"),
    pytest.param("/results/7", id="key-no-unit-has"),
]


@pytest.fixture(scope="module")
def sbom():
    return build_sbom()


@pytest.fixture(scope="module")
def lint_report():
    return bind("LintRetriever", LINT_METASCHEMA, LINT_MAPPING)(json.dumps(LINT_REPORT))


@pytest.fixture(scope="module")
def scoped_sarif():
    return bind("ScopedSarifRetriever", LINT_METASCHEMA, make_sarif_mapping(2))(json.dumps(SARIF_LOG))


@pytest.fixture(scope="module")
def unscoped_sarif():
    return bind("SarifRetriever", LINT_METASCHEMA, make_sarif_mapping())(json.dumps(SARIF_LOG))


def list_diagnosed_results(retriever):
    """The /runs/<n>/results/<m> each diagnostic's pointer is at or under."""
    return {"/".join(entry.pointer.split("/")[:5]) for entry in retriever.diagnostics}


def list_diagnosed_holders(retriever):
    """The /results/<n> each diagnostic's pointer is at or under."""
    return {"/".join(entry.pointer.split("/")[:3]) for entry in retriever.diagnostics}


def test_links_to_returns_exactly_the_units_that_link_to_the_component(sbom):
    assert list_hits(sbom.search(links_to=OPENSSL)) == sorted([CURL, NGINX, GIT])


def test_linked_from_returns_the_units_the_component_links_to(sbom):
    assert list_hits(sbom.search(linked_from=CURL)) == sorted([OPENSSL, ZLIB])


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        pytest.param({"links_to": OPENSSL, "filters": [{"key": "licence", "equals": "MIT"}]}, [CURL, GIT], id="filter"),
        pytest.param({"links_to": OPENSSL, "jsonpath": "$.components[?@.size > 20]"}, [NGINX, GIT], id="jsonpath"),
        pytest.param({"linked_from": GIT, "keyword": "curl"}, [CURL], id="keyword"),
    ],
)
def test_links_combine_with_the_other_arguments(sbom, arguments, expected):
    assert list_hits(sbom.search(**arguments)) == sorted(expected)


def test_search_arguments_take_links_to(sbom):
    assert list_hits(sbom.search_arguments({"links_to": OPENSSL})) == sorted([CURL, NGINX, GIT])


@pytest.mark.parametrize(
    ("retriever_name", "source", "targets"),
    [
        pytest.param("lint_report", "/results/0", ["/rules/1"], id="list-position"),
        pytest.param("lint_report", "/results/1", ["/checks/lint"], id="name-map-key"),
        pytest.param("lint_report", "/results/2", ["/rules/0"], id="id-property-after-the-prefix"),
        pytest.param("sbom", GIT, [OPENSSL, CURL], id="linking-unit-named-by-a-value"),
    ],
)
def test_link_names_its_target_by_the_declared_form(request, retriever_name, source, targets):
    retriever = request.getfixturevalue(retriever_name)
    assert list_hits(retriever.search(linked_from=source)) == sorted(targets)


@pytest.mark.parametrize(
    ("holder", "is_diagnosed"),
    [
        pytest.param("/results/0", False, id="position-that-names-a-unit"),
        pytest.param("/results/1", False, id="key-that-names-a-unit"),
        pytest.param("/results/2", False, id="id-that-names-a-unit"),
        pytest.param("/results/3", True, id="value-without-the-prefix"),
        pytest.param("/results/4", True, id="id-no-unit-has"),
        pytest.param("/results/5", True, id="two-units-share-the-id"),
        pytest.param("/results/6", True, id="position-past-the-list"),
        pytest.param("/results/7", True, id="key-no-unit-has"),
    ],
)
def test_link_value_is_diagnosed_only_when_it_names_no_single_unit(lint_report, holder, is_diagnosed):
    # A diagnostic's pointer may be the holder's or the value's, so only its holder is compared.
    assert (holder in list_diagnosed_holders(lint_report)) is is_diagnosed


@pytest.mark.parametrize("holder", UNRESOLVED_RESULTS)
def test_link_value_naming_no_single_unit_has_no_edge(lint_report, holder):
    assert lint_report.search(linked_from=holder) == []


@pytest.mark.parametrize(("holder", "targets"), SARIF_RESULTS)
def test_scope_depth_looks_for_the_position_in_the_holders_own_run(scoped_sarif, holder, targets):
    # UnitName.scope_depth: the unit is looked for only under the first 2 tokens of the holder's pointer (/runs/<n>).
    assert (list_hits(scoped_sarif.search(linked_from=holder)), holder in list_diagnosed_results(scoped_sarif)) == (
        targets,
        False,
    )


@pytest.mark.parametrize("holder", ["/runs/0/results/0", "/runs/1/results/0"], ids=["first-run", "second-run"])
def test_default_scope_depth_makes_a_position_in_two_runs_ambiguous(unscoped_sarif, holder):
    # Default 0 is the whole document: the position names a rule in each run, two units, so a diagnostic and no edge.
    assert (unscoped_sarif.search(linked_from=holder), holder in list_diagnosed_results(unscoped_sarif)) == ([], True)


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        pytest.param({"links_to": f"{OPENSSL}/name"}, [CURL, NGINX, GIT], id="links-to-a-value-of-the-unit"),
        pytest.param({"links_to": f"{ZLIB}/size"}, [CURL], id="links-to-a-value-of-the-inner-unit"),
        pytest.param({"linked_from": f"{CURL}/licence"}, [OPENSSL, ZLIB], id="linked-from-a-value-of-the-unit"),
    ],
)
def test_pointer_inside_a_unit_stands_for_that_unit(sbom, arguments, expected):
    assert list_hits(sbom.search(**arguments)) == sorted(expected)


@pytest.mark.parametrize("argument", ["links_to", "linked_from"])
def test_link_pointer_naming_no_node_raises_the_error_of_get(sbom, argument):
    # The refusal holds the message get gives for the same pointer, so get is called for it.
    pointer = "/components/9"
    with pytest.raises(ValueError, match=r"\S") as from_get:
        sbom.get(pointer)
    with pytest.raises(SearchRefused) as from_search:
        sbom.search(**{argument: pointer})
    assert str(from_get.value) in str(from_search.value)
