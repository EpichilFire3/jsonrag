"""Declared links and aggregation over a set of two SBOM documents (generalization spec, Behaviour 23, 24, 26 and 27,
Failure 38 and 41 on a set).

Both documents use the SBOM metaschema and mapping of linked_fixtures and are given as files, so each is named by its
path as the caller gave it (`specs/apps.json`, `specs/libs.json`) and every id of the set is `<document>#<pointer>`.

    specs/apps.json                                   specs/libs.json
    /components/0  openssl Apache-2.0  size 40         /components/0  openssl Apache-2.0  size 35
    /components/1  curl    MIT         (no size)       /components/1  zlib    Zlib        size 5
    /components/2  nginx   BSD-2-Clause size 25        /components/2  git     MIT         size 30

    apps: curl depends on openssl; nginx on openssl and pkg:zlib, which only libs holds.
    libs: git depends on openssl and zlib.

Both documents hold a component `pkg:openssl`. Behaviour 23 looks a value up in the link's own document, so each
document's dependents link to their own openssl only, and nginx's `pkg:zlib` names no unit of its document.
"""

import re

import pytest
from document_set_fixtures import enter_specs, write_document
from linked_fixtures import SBOM_MAPPING, SBOM_METASCHEMA, bind, list_hits

APPS = "specs/apps.json"
LIBS = "specs/libs.json"

APPS_OPENSSL = f"{APPS}#/components/0"
APPS_CURL = f"{APPS}#/components/1"
APPS_NGINX = f"{APPS}#/components/2"
LIBS_OPENSSL = f"{LIBS}#/components/0"
LIBS_ZLIB = f"{LIBS}#/components/1"
LIBS_GIT = f"{LIBS}#/components/2"

APPS_DOCUMENT = {
    "bomFormat": "CycloneDX",
    "components": [
        {"bom-ref": "pkg:openssl", "name": "openssl", "licence": "Apache-2.0", "size": 40},
        {"bom-ref": "pkg:curl", "name": "curl", "licence": "MIT"},
        {"bom-ref": "pkg:nginx", "name": "nginx", "licence": "BSD-2-Clause", "size": 25},
    ],
    "dependencies": [
        {"ref": "pkg:curl", "dependsOn": ["pkg:openssl"]},
        {"ref": "pkg:nginx", "dependsOn": ["pkg:openssl", "pkg:zlib"]},
    ],
}

LIBS_DOCUMENT = {
    "bomFormat": "CycloneDX",
    "components": [
        {"bom-ref": "pkg:openssl", "name": "openssl", "licence": "Apache-2.0", "size": 35},
        {"bom-ref": "pkg:zlib", "name": "zlib", "licence": "Zlib", "size": 5},
        {"bom-ref": "pkg:git", "name": "git", "licence": "MIT", "size": 30},
    ],
    "dependencies": [{"ref": "pkg:git", "dependsOn": ["pkg:openssl", "pkg:zlib"]}],
}


@pytest.fixture
def sbom_set(tmp_path, monkeypatch):
    """A retriever of the two documents, built from a list of their files."""
    enter_specs(tmp_path, monkeypatch)
    documents = [write_document("apps.json", APPS_DOCUMENT), write_document("libs.json", LIBS_DOCUMENT)]
    return bind("SbomSetRetriever", SBOM_METASCHEMA, SBOM_MAPPING)(documents)


def locate_link_diagnostics(retriever):
    """The (document, /dependencies/<n>) each diagnostic under a dependency entry is at or under.

    A set's diagnostic names its document either in its pointer, as `<document>#<pointer>`, or beside it, as a
    coercion diagnostic's `document` does: both are read."""
    located = set()
    for entry in retriever.diagnostics:
        document, _, inner = entry.pointer.rpartition("#")
        if not document:
            document = getattr(entry, "document", None)
        if inner.startswith("/dependencies/"):
            located.add((document, "/".join(inner.split("/")[:3])))
    return located


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        pytest.param({"links_to": APPS_OPENSSL}, [APPS_CURL, APPS_NGINX], id="links-to-the-first-documents-openssl"),
        pytest.param({"links_to": LIBS_OPENSSL}, [LIBS_GIT], id="links-to-the-second-documents-openssl"),
        pytest.param({"linked_from": LIBS_GIT}, [LIBS_OPENSSL, LIBS_ZLIB], id="linked-from-a-unit"),
    ],
)
def test_links_of_a_set_take_and_name_units_as_document_and_pointer(sbom_set, arguments, expected):
    # Behaviour 24 on a set; Behaviour 23 "The value is looked up in the link's own document": one openssl each.
    assert list_hits(sbom_set.search(**arguments)) == sorted(expected)


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        pytest.param({"linked_from": APPS_NGINX}, [APPS_OPENSSL], id="linked-from-the-holder-of-the-value"),
        pytest.param({"links_to": LIBS_ZLIB}, [LIBS_GIT], id="links-to-the-unit-the-value-would-name"),
    ],
)
def test_value_naming_a_unit_only_the_other_document_holds_is_no_edge(sbom_set, arguments, expected):
    # nginx's pkg:zlib is looked up in apps.json, which has no zlib: no edge to the zlib of libs.json.
    assert list_hits(sbom_set.search(**arguments)) == sorted(expected)


def test_value_naming_a_unit_only_the_other_document_holds_is_a_diagnostic_of_its_document(sbom_set):
    # Failure 38: a value that names no unit is a diagnostic with its pointer; apps' /dependencies/1 holds pkg:zlib.
    assert locate_link_diagnostics(sbom_set) == {(APPS, "/dependencies/1")}


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        pytest.param({"links_to": f"{APPS_OPENSSL}/name"}, [APPS_CURL, APPS_NGINX], id="links-to-a-value-of-the-unit"),
        pytest.param(
            {"linked_from": f"{LIBS_GIT}/licence"}, [LIBS_OPENSSL, LIBS_ZLIB], id="linked-from-a-value-of-the-unit"
        ),
    ],
)
def test_pointer_inside_a_unit_of_a_set_stands_for_that_unit(sbom_set, arguments, expected):
    assert list_hits(sbom_set.search(**arguments)) == sorted(expected)


@pytest.mark.parametrize(
    ("argument", "pointer"),
    [
        pytest.param("links_to", "/components/0", id="links-to-a-plain-pointer"),
        pytest.param("linked_from", "#/components/2", id="linked-from-a-bare-fragment"),
    ],
)
def test_link_pointer_with_no_document_name_states_the_form(sbom_set, argument, pointer):
    # Failure 41: "a pointer with no document name raises an error that states the form `<document>#<pointer>`".
    with pytest.raises(ValueError, match=re.escape("<document>#<pointer>")):
        sbom_set.search(**{argument: pointer})


@pytest.mark.parametrize("argument", ["links_to", "linked_from"])
def test_link_pointer_of_a_document_the_set_does_not_hold_names_the_closest(sbom_set, argument):
    # Failure 41: "A name the set does not hold raises an error with the five closest names"; the set holds two.
    with pytest.raises(ValueError) as refusal:
        sbom_set.search(**{argument: "specs/app.json#/components/0"})
    assert APPS in str(refusal.value)


@pytest.mark.parametrize("argument", ["links_to", "linked_from"])
def test_link_pointer_naming_no_node_of_a_held_document_raises_the_error_of_get(sbom_set, argument):
    # Failure 41: one that names no node raises the error `get` raises, so get on the set is the oracle.
    pointer = f"{APPS}#/components/9"
    with pytest.raises(ValueError, match=r"\S") as from_get:
        sbom_set.get(pointer)
    with pytest.raises(ValueError) as from_search:
        sbom_set.search(**{argument: pointer})
    assert str(from_get.value) in str(from_search.value)


def test_aggregate_of_a_set_counts_the_units_of_every_document(sbom_set):
    # Three components in each document; the dependency entries are not of the primary type. curl has no size.
    # Sizes 40 + 25 + 35 + 5 + 30 = 135 over 5 values.
    aggregation = sbom_set.aggregate(value="size")
    statistics = aggregation.statistics
    assert (aggregation.units, statistics.values, statistics.not_numbers, statistics.sum, statistics.mean) == (
        6,
        5,
        0,
        135,
        pytest.approx(27.0),
    )


def test_aggregate_of_a_set_gives_percentile_pointers_as_document_and_pointer(sbom_set):
    # Sorted sizes: 5 (libs zlib), 25 (apps nginx), 30 (libs git), 35 (libs openssl), 40 (apps openssl).
    # Nearest rank over five: 0 the minimum, 50 rank ceil(2.5) = 3, 100 the maximum.
    statistics = sbom_set.aggregate(value="size", percentiles=[0, 50, 100]).statistics
    found = sorted((entry.percentile, entry.value, entry.pointer) for entry in statistics.percentiles)
    assert found == [
        (0, 5, f"{LIBS_ZLIB}/size"),
        (50, 30, f"{LIBS_GIT}/size"),
        (100, 40, f"{APPS_OPENSSL}/size"),
    ]


def test_aggregate_of_a_set_merges_groups_across_documents(sbom_set):
    # Apache-2.0: both openssls (40 + 35); MIT: apps curl (no size) and libs git (30).
    aggregation = sbom_set.aggregate(value="size", group="licence")
    groups = {group.key: (group.units, group.statistics.sum) for group in aggregation.groups}
    assert (groups, aggregation.group_count) == (
        {"Apache-2.0": (2, 75), "MIT": (2, 30), "BSD-2-Clause": (1, 25), "Zlib": (1, 5)},
        4,
    )


def test_aggregate_of_a_set_covers_the_units_a_link_search_selects(sbom_set):
    aggregation = sbom_set.aggregate(links_to=APPS_OPENSSL, group="name")
    assert (aggregation.units, sorted(group.key for group in aggregation.groups)) == (2, ["curl", "nginx"])
