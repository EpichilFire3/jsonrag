"""The rest-of-document unit (spec Behaviour 4): everything outside every primary unit, such as a CRD's `spec.names`, is
one unit, rendered as a pruned tree and ranked with the primary units. It is on by default; off, no such unit is built.

The CRD's primary units are its schema fields (tests/retriever/test_shipped_crd_mapping.py), so its plural name lies
outside every one of them. The plural, "gizmoplurals", is written nowhere else in the document (the metadata name is
not the plural), so a result holding it is the rest unit. The CRD is small, so it is built with the whole document off
(spec Behaviour 3) to give ranked results; under the shipped "until_full" cap every unit fits.
"""

import json

from jsonrag.known_retrievers import KubernetesCRDV1Retriever

PLURAL = "gizmoplurals"
# 34 categories: a list the rest unit's pruned tree writes with its length (spec Behaviour 5).
CATEGORIES = [f"group{number:02d}" for number in range(34)]
GIZMO_SCHEMA = {
    "type": "object",
    "properties": {
        "spec": {
            "type": "object",
            "properties": {"size": {"type": "integer", "description": "The size of the gizmo."}},
        }
    },
}
GIZMO_CRD = {
    "apiVersion": "apiextensions.k8s.io/v1",
    "kind": "CustomResourceDefinition",
    "metadata": {"name": "gizmo-definition.example.com"},
    "spec": {
        "group": "example.com",
        "names": {
            "kind": "Gizmo",
            "listKind": "GizmoList",
            "plural": PLURAL,
            "singular": "gizmo",
            "categories": CATEGORIES,
        },
        "scope": "Namespaced",
        "versions": [{"name": "v1", "served": True, "storage": True, "schema": {"openAPIV3Schema": GIZMO_SCHEMA}}],
    },
}
PLURAL_QUESTION = "What is the plural name of the gizmo resource"


def test_rest_of_document_unit_ranks_holding_the_plural_name():
    retriever = KubernetesCRDV1Retriever(json.dumps(GIZMO_CRD), whole_document=False)
    results = retriever.retrieve(PLURAL_QUESTION).results
    assert [(result.is_stub, "plural" in result.text) for result in results if PLURAL in result.text] == [(False, True)]


def test_rest_unit_off_builds_no_unit_holding_the_plural_name():
    retriever = KubernetesCRDV1Retriever(json.dumps(GIZMO_CRD), whole_document=False, rest_unit=False)
    results = retriever.retrieve(PLURAL_QUESTION).results
    # Arrangement: the Context holds ranked field units, so an absent rest unit is not an empty Context.
    assert "The size of the gizmo." in "\n".join(result.text for result in results)
    assert [result.pointers for result in results if PLURAL in result.text] == []
