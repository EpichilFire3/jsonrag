"""Links that select their holders by a `match` or `search` filter share one walk of the document and hold what a walk of
their own holds, in its order; a link of any other form keeps its own walk. An inherited-context rule with an
`ancestor_path` takes the value of the nearest enclosing object the path selects, a unit or not; one that also names an
`ancestor`, or sits in merge mode, is refused naming the rule.

The Bundles are those of fhir_bundles.py. The shipped FHIR mapping holds the links and the rule; nothing else in these
tests reads its metaschema.
"""

import json

import pytest
from fhir_bundles import CLINIC, PATIENT_URL
from pydantic import ValidationError

import jsonrag.link_walk
import jsonrag.unit_graph
from jsonrag.conformance import check_adapter
from jsonrag.known_retrievers import FHIRR4Retriever
from jsonrag.link_walk import find_holders
from jsonrag.mapping import JSONPATH, InheritedContext

DOCUMENT = {
    "a": {"reference": "Patient/p1", "b": [{"reference": "Patient/p2"}, {"reference": "Encounter/e1"}]},
    "c": [{"reference": "Practitioner/p1"}, {"reference": 7}, {"id": "Patient/p3"}, {"reference": "xPatient/p1"}],
    "reference": "Patient/p0",
}
ONE_WALK = [
    "$..[?match(@.reference, 'Patient/.*')]",
    "$..[?match(@.reference, 'Pat?ient/.*')]",
    "$..[?search(@.reference, 'Patient')]",
    "$..[?match(@.reference, 'Patient/p1')]",
    "$..[?match(@.nothing, 'Patient/.*')]",
]
OWN_WALK = [
    "$..[?match(@.reference, 'Patient/.*') || match(@.reference, 'Encounter/.*')]",
    "$..[?match(@.reference, '(Patient|Practitioner)/.*')]",
    "$..[?@.reference == 'Patient/p1']",
    "$..[?match($.reference, 'Patient/.*')]",
    "$.c[*]",
]


def list_locations(nodes):
    return [(node.location, id(node.value)) for node in nodes]


@pytest.mark.parametrize("paths", [ONE_WALK, OWN_WALK], ids=["shared", "own"])
def test_holders_are_what_a_walk_of_each_path_selects_in_its_order(paths):
    held = find_holders(paths, DOCUMENT)
    assert [list_locations(nodes) for nodes in held] == [
        list_locations(JSONPATH.finditer(path, DOCUMENT)) for path in paths
    ]


def test_links_that_can_share_a_walk_walk_the_document_once(monkeypatch):
    walked = []
    finditer = JSONPATH.finditer
    monkeypatch.setattr(
        jsonrag.link_walk.JSONPATH, "finditer", lambda path, data: walked.append(path) or finditer(path, data)
    )
    find_holders([*ONE_WALK, OWN_WALK[0]], DOCUMENT)
    assert walked == ["$..[*]", OWN_WALK[0]]


def test_graph_of_one_walk_equals_the_graph_of_a_walk_per_link(monkeypatch):
    shared = FHIRR4Retriever(json.dumps(CLINIC)).graph
    monkeypatch.setattr(
        jsonrag.unit_graph,
        "find_holders",
        lambda paths, document: [list(JSONPATH.finditer(path, document)) for path in paths],
    )
    assert shared.diagnostics != ()
    assert FHIRR4Retriever(json.dumps(CLINIC)).graph == shared


class _Replay:
    """An adapter that gives the graph the shipped FHIR mapping built, with the digest it is asked for."""

    def __init__(self, graph):
        self.graph = graph

    def build(self, document, uri, sha256):
        return self.graph.model_copy(update={"sha256": sha256})

    def detect(self, document):
        return ""


def test_inherited_values_from_objects_outside_every_unit_conform_and_name_those_objects():
    graph = FHIRR4Retriever(json.dumps(CLINIC)).graph
    values = [value for unit in graph.units for value in unit.inherited]
    assert {value.source.partition("#")[2] for value in values} == {f"/entry/{index}" for index in range(7)}
    assert PATIENT_URL in {value.value for value in values}
    assert check_adapter(_Replay(graph), CLINIC, graph.document) is None


@pytest.mark.parametrize(
    "rule",
    [
        pytest.param({"ancestor": "bundle_entry", "mode": "nearest"}, id="with-an-ancestor"),
        pytest.param({"mode": "merge"}, id="in-merge-mode"),
    ],
)
def test_ancestor_path_with_an_ancestor_or_in_merge_mode_is_refused_naming_the_rule(rule):
    with pytest.raises(ValidationError, match="the rule for patient fullUrl"):
        InheritedContext(unit_type="patient", key="fullUrl", ancestor_path="$.entry[*]", **rule)
