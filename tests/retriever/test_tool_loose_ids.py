"""A tool given a pointer to a node that is not a unit resolves it to the unit that holds the node (spec item 10).

SBOM is a CycloneDX 1.5 document of three components, each a unit; only the third, zephyrine, has a licence. A pointer
into the third component (its version, or the licence id three levels down) is answered with the whole component: its
name, which the pointed node does not hold, is in the answer, the other components' names are not, and the answer is no
error.

The measured get tool goes by the mapping's name, so it is found in the class's own tool specs: the measured tool whose
name starts with `get_`, its one argument read from its parameters.
"""

import json

import pytest

from jsonrag.known_retrievers import CycloneDX15Retriever

SBOM = {
    "bomFormat": "CycloneDX",
    "specVersion": "1.5",
    "version": 1,
    "components": [
        {"type": "library", "bom-ref": "pkg:alpha", "name": "alphalib", "version": "1.0.0"},
        {"type": "library", "bom-ref": "pkg:beta", "name": "betalib", "version": "2.0.0"},
        {
            "type": "library",
            "bom-ref": "pkg:gamma",
            "name": "zephyrine",
            "version": "3.0.0",
            "licenses": [{"license": {"id": "MIT"}}],
        },
    ],
}


def call_measured_get(retriever, pointer):
    (spec,) = [spec for spec in retriever.tool_specs(schema=False).measured if spec.name.startswith("get_")]
    (argument,) = spec.parameters["properties"]
    return retriever.call_tool(spec.name, {argument: pointer})


def call_schema_get(retriever, pointer):
    return retriever.call_tool("get", {"pointer": pointer}, measured=False, schema=True)


@pytest.fixture(scope="module")
def sbom():
    return CycloneDX15Retriever(json.dumps(SBOM), ranking="lexical")


@pytest.mark.parametrize(
    ("call", "pointer"),
    [
        pytest.param(call_measured_get, "/components/2/version", id="measured-get-field"),
        pytest.param(call_measured_get, "/components/2/licenses/0/license/id", id="measured-get-nested-field"),
    ],
)
def test_get_tool_given_a_pointer_inside_a_component_returns_the_component(sbom, call, pointer):
    text, is_error = call(sbom, pointer)
    returned = ("zephyrine" in text, "alphalib" in text, "betalib" in text, is_error)
    assert returned == (True, False, False, False), text


def test_schema_get_tool_given_a_pointer_inside_a_component_answers_the_node_at_the_pointer(sbom):
    # The non-unit-to-holder rule covers the measured tools only: the schema get keeps reading the node it is given.
    text, is_error = call_schema_get(sbom, "/components/2/version")
    returned = ("/components/2/version" in text, "3.0.0" in text, "zephyrine" in text, "alphalib" in text, is_error)
    assert returned == (True, True, False, False, False), text
