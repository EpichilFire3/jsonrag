"""Inherited context through an `ancestor_path`: a unit with no value of its own takes the value of `key` from the nearest
enclosing object the path selects that holds `key`, a unit or not, and the inherited value names that object as its
source. An enclosing object the path does not select gives nothing, whatever it holds.

The units are the components of the SBOM mapping of linked_fixtures.py, with its links left out and one nearest rule for
`vendor` whose `ancestor_path` selects the objects marked `"kind": "scope"`. The retriever is bound to a permissive
metaschema. Each vendor is a word found nowhere else, so a unit's text shows whose vendor it carries.

    unit                                          enclosing scopes holding vendor          takes
    alpha   /groups/0/packs/0/components/0         pack 0 (NEAR), group 0 (FAR)            NEAR from pack 0
    beta    /groups/0/packs/1/components/0         pack 1 has none, group 0 (FAR)          FAR from group 0
    gamma   /groups/0/packs/2/components/0         its own vendor (OWN)                    nothing
    epsilon /groups/0/packs/3/components/0/...0    delta, a unit and a scope (UNIT)        UNIT from delta
    zeta    /groups/1/wrapper/components/0         wrapper holds LOOSE but is no scope     nothing
"""

import json

import pytest
from linked_fixtures import SBOM_MAPPING, bind

PERMISSIVE = {"$schema": "http://json-schema.org/draft-07/schema#", "type": "object"}
FAR = "farvendorqzx"
NEAR = "nearvendorjkw"
OWN = "ownvendorplm"
UNIT = "unitvendorgfd"
LOOSE = "loosevendorbtc"

ALPHA = "/groups/0/packs/0/components/0"
BETA = "/groups/0/packs/1/components/0"
GAMMA = "/groups/0/packs/2/components/0"
DELTA = "/groups/0/packs/3/components/0"
EPSILON = "/groups/0/packs/3/components/0/components/0"
ZETA = "/groups/1/wrapper/components/0"


def component(name, **keys):
    return {"bom-ref": f"pkg:{name}", "name": name, "licence": "MIT", **keys}


SCOPED = {
    "bomFormat": "CycloneDX",
    "groups": [
        {
            "kind": "scope",
            "vendor": FAR,
            "packs": [
                {"kind": "scope", "vendor": NEAR, "components": [component("alpha")]},
                {"kind": "scope", "components": [component("beta")]},
                {"kind": "scope", "vendor": NEAR, "components": [component("gamma", vendor=OWN)]},
                {
                    "kind": "scope",
                    "vendor": NEAR,
                    "components": [component("delta", kind="scope", vendor=UNIT, components=[component("epsilon")])],
                },
            ],
        },
        {"wrapper": {"vendor": LOOSE, "components": [component("zeta")]}},
    ],
}
MAPPING = {
    **SBOM_MAPPING,
    "unit_types": {"component": SBOM_MAPPING["unit_types"]["component"]},
    "links": [],
    "inherited_context": [
        {
            "unit_type": "component",
            "key": "vendor",
            "mode": "nearest",
            "ancestor_path": "$..[?@.kind == 'scope']",
        }
    ],
}


@pytest.fixture(scope="module")
def scoped():
    return bind("ScopedRetriever", PERMISSIVE, MAPPING)(json.dumps(SCOPED))


def read_inherited(retriever, pointer):
    """The (value, source pointer) of each value the unit at the pointer inherits."""
    (unit,) = [unit for unit in retriever.graph.units if unit.id.partition("#")[2] == pointer]
    return {(value.value, value.source.partition("#")[2]) for value in unit.inherited}


@pytest.mark.parametrize(
    ("pointer", "inherited"),
    [
        pytest.param(ALPHA, {(NEAR, "/groups/0/packs/0")}, id="nearest-of-two"),
        pytest.param(BETA, {(FAR, "/groups/0")}, id="nearest-lacks-the-key"),
        pytest.param(EPSILON, {(UNIT, DELTA)}, id="enclosing-unit"),
        pytest.param(ZETA, set(), id="holder-not-selected"),
    ],
)
def test_unit_takes_the_value_of_the_nearest_selected_enclosing_object(scoped, pointer, inherited):
    assert read_inherited(scoped, pointer) == inherited


def test_unit_with_its_own_value_inherits_no_enclosing_value(scoped):
    taken = {value for value, _ in read_inherited(scoped, GAMMA)}
    assert taken & {NEAR, FAR} == set()


def test_render_of_a_unit_shows_a_value_from_a_farther_enclosing_object(scoped):
    assert FAR in scoped.get(BETA).text
