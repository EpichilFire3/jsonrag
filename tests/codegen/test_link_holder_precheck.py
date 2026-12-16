"""The pre-check of the shared link walk is sound: a link whose path is `$..[?match(@.k, 'R')]` or `search` holds exactly
the nodes a walk of its own path selects, in that walk's order, whatever its regex starts with and however its key is
written. A regex whose first literal is followed by a quantifier, or that starts with a class, a dot or a group, has no
longer literal start than the characters before them; a key holding the empty string is a key that is there.

Each case is given beside two links that share the walk, so the shared walk is what answers it. The expected holders are
the library's own walk of each path, as the ticket states the check.
"""

import pytest

from jsonrag.link_walk import find_holders
from jsonrag.mapping import JSONPATH

DOCUMENT = {
    "a": {"reference": "Patient/p1"},
    "b": [
        {"reference": "Patient/p2"},
        {"reference": None},
        {"reference": ""},
        {"reference": ["Patient/p3"]},
        {"reference": "Pätient/p4"},
    ],
    "c": {"inner": {"reference": "patient/p5"}},
}
SHARED = ["$..[?match(@.reference, 'Patient/.*')]", "$..[?search(@.reference, 'tient')]"]


def list_locations(nodes):
    return [(node.location, id(node.value)) for node in nodes]


@pytest.mark.parametrize(
    "path",
    [
        pytest.param("$..[?match(@.reference, 'Px*atient/.*')]", id="star-after-first-literal"),
        pytest.param("$..[?match(@.reference, 'Px{0,1}atient/.*')]", id="brace-quantifier-after-first-literal"),
        pytest.param("$..[?match(@.reference, '[P]atient/.*')]", id="class-at-start"),
        pytest.param("$..[?match(@.reference, '.atient/.*')]", id="dot-at-start"),
        pytest.param("$..[?match(@.reference, '(Pa)tient/.*')]", id="group-at-start"),
        pytest.param("$..[?match(@.reference, 'Pätient/.*')]", id="non-ascii-prefix"),
        pytest.param("$..[?match(@.reference, '.*')]", id="empty-string-value"),
        pytest.param("$..[?match(@['reference'], 'Patient/.*')]", id="bracket-key"),
        pytest.param("$..[?match(@.inner.reference, 'patient/.*')]", id="nested-key-path"),
        pytest.param("$..[?search(@.reference, 'p[45]')]", id="search-with-a-class"),
    ],
)
def test_holders_match_a_walk_of_each_path_whatever_the_regex_or_key_form(path):
    paths = [path, *SHARED]
    expected = [list_locations(JSONPATH.finditer(each, DOCUMENT)) for each in paths]
    assert expected[0] != []
    assert [list_locations(nodes) for nodes in find_holders(paths, DOCUMENT)] == expected


def test_no_paths_hold_nothing():
    assert find_holders([], DOCUMENT) == []


def test_same_path_given_twice_holds_its_nodes_in_both_places():
    expected = list_locations(JSONPATH.finditer(SHARED[0], DOCUMENT))
    assert expected != []
    held = find_holders([SHARED[0], SHARED[1], SHARED[0]], DOCUMENT)
    assert [list_locations(held[0]), list_locations(held[2])] == [expected, expected]


@pytest.mark.parametrize(
    "document",
    [pytest.param({}, id="empty-object"), pytest.param("Patient/p1", id="string")],
)
def test_document_with_no_descendants_holds_nothing(document):
    assert find_holders(SHARED, document) == [[], []]
