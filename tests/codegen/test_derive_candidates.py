"""The derive command prints the candidates for a primary unit type, and what it prints does not change the mapping file
(generalization spec, Addendum 2, Behaviour 55; ticket criterion 7).

A list opens with a line that names its samples, and each candidate is a line: its name, its score, its share of the best
score, its number of units, and `picked` or `not picked`. The report is the one of test_derive_unit_types.py: findings fill
its first sample and checks its second, so the rule picks the findings over both and then the checks over the second alone.

In the nest, two outermost units each hold one unit of the next type, and so on through eleven types; the twelfth has four
units, two in each of the eleventh, which hold all the text. An outer type holds all of the bytes of an inner one and a few
more, so the scores fall from the outermost to the innermost, all within 90% of the best, and the rule picks the innermost,
the most numerous one, which has the twelfth best score.
"""

import hashlib
import itertools
import re
from typing import NamedTuple

import pytest
from derive_cases import (
    CATALOG,
    DRAFT_2020_12,
    LONG_CATALOG,
    OUTPUT,
    STRING,
    Case,
    derive_case,
    run_derive,
    words,
    write_case,
)
from test_derive_unit_types import REPORT

from jsonrag.derive import write_mapping

CANDIDATE = re.compile(
    r"\s+(?P<name>\S+)\s+score (?P<score>\d\.\d+)\s+share of the best (?P<share>\d+\.\d+)%"
    r"\s+units (?P<units>\d+)\s+(?P<picked>picked|not picked)\s*"
)

NEST = ("alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel", "india", "juliet", "kilo", "lima")


def hold(name):
    return {"type": "object", "properties": {f"{name}s": {"type": "array", "items": {"$ref": f"#/$defs/{name}"}}}}


def nest(number):
    """One alpha that holds one bravo, and so on down to a kilo that holds two limas of 200 words each."""
    node = {"limas": [{"text": words(f"left{number}x", 200)}, {"text": words(f"right{number}x", 200)}]}
    for name in reversed(NEST[1:-1]):
        node = {f"{name}s": [node]}
    return node


NESTED = Case(
    {
        "nest.schema.json": {
            "$schema": DRAFT_2020_12,
            **hold("alpha"),
            "$defs": {
                **{outer: hold(inner) for outer, inner in itertools.pairwise(NEST)},
                "lima": {"type": "object", "properties": {"text": STRING}},
            },
        }
    },
    "nest.schema.json",
    {"nest.json": {"alphas": [nest(1), nest(2)]}},
)


# A candidate that holds almost nothing: the two notes are list members, so `note` is a candidate that occurs twice in the
# sample, and each holds one short word. The rest of the bytes and all of the prose are in a root string and one object,
# each once, which are no candidate. So the best score is far under 10% and the rule picks nothing.
SMALL_CANDIDATE = Case(
    {
        "ledger.schema.json": {
            "$schema": DRAFT_2020_12,
            "type": "object",
            "properties": {
                "title": STRING,
                "body": {"type": "object", "properties": {"text": STRING}},
                "notes": {"type": "array", "items": {"type": "object", "properties": {"tag": STRING}}},
            },
        }
    },
    "ledger.schema.json",
    {
        "ledger.json": {
            "title": words("title", 100),
            "body": {"text": words("body", 100)},
            "notes": [{"tag": "a"}, {"tag": "b"}],
        }
    },
)


class Listed(NamedTuple):
    """One printed list: the line that opens it and its candidates."""

    opening: str
    candidates: list

    def read_picks(self):
        return {each["name"]: (int(each["units"]), each["picked"]) for each in self.candidates}


def read_lists(output):
    """The lists of candidates in what the command printed, in order."""
    lists = []
    for line in output.splitlines():
        match = CANDIDATE.fullmatch(line)
        if match:
            lists[-1].candidates.append(match)
        elif "candidates" in line:
            lists.append(Listed(line, []))
    return lists


def print_lists(project, case, *options):
    """What the command prints for the case."""
    metaschema, samples = write_case(project, case)
    completed = run_derive(metaschema, project.root / OUTPUT, *samples, *options)
    assert completed.returncode == 0, completed.stderr
    return read_lists(completed.stdout)


@pytest.fixture
def nested_list(project, capsys, no_hosted_endpoint):
    """The one list printed for the nest."""
    derive_case(project, NESTED)
    (listed,) = read_lists(capsys.readouterr().out)
    return listed


def test_each_repetition_is_listed_in_order_with_its_units_and_picks(project):
    assert [listed.read_picks() for listed in print_lists(project, REPORT)] == [
        {"finding": (5, "picked"), "check": (3, "not picked")},
        {"check": (3, "picked")},
    ]


def test_each_list_opens_with_the_samples_it_is_over(project, capsys, no_hosted_endpoint):
    derive_case(project, REPORT)
    openings = [listed.opening for listed in read_lists(capsys.readouterr().out)]
    assert [("findings.json" in opening, "checks.json" in opening) for opening in openings] == [
        (True, True),
        (False, True),
    ]


def test_named_primary_types_give_one_list_over_all_samples(project):
    lists = print_lists(project, REPORT, "--primary-type", "check")
    read = [("findings.json" in each.opening, "checks.json" in each.opening, each.read_picks()) for each in lists]
    assert read == [(True, True, {"finding": (5, "not picked"), "check": (3, "picked")})]


def test_list_holds_the_ten_best_candidates_best_first_and_the_picked_one_besides(nested_list):
    # The eleventh best, kilo, is neither.
    assert [each["name"] for each in nested_list.candidates] == [*NEST[:10], "lima"]


def test_share_is_the_score_over_the_best_score(nested_list):
    scores = [float(each["score"]) for each in nested_list.candidates]
    shares = [float(each["share"]) for each in nested_list.candidates]
    assert shares[0] == 100.0
    # A score is printed to four decimals and a share to one.
    assert shares == pytest.approx([100 * score / scores[0] for score in scores], abs=0.1)


def test_command_that_stops_for_a_best_score_under_10_percent_prints_the_candidates(project, no_hosted_endpoint):
    # Requirements 55 and 3: the rule ends when the best score is under 10%, and the command prints the candidates. The
    # one candidate here, the note, has 2 units and holds under 10% of the bytes and none of the prose, so it is not picked.
    metaschema, samples = write_case(project, SMALL_CANDIDATE)
    completed = run_derive(metaschema, project.root / OUTPUT, *samples)
    printed = completed.stdout + completed.stderr
    candidates = [match for line in printed.splitlines() if (match := CANDIDATE.fullmatch(line))]
    assert completed.returncode != 0, printed
    assert {each["picked"] for each in candidates} == {"not picked"}, printed
    assert "2" in {each["units"] for each in candidates}, printed


@pytest.mark.parametrize(
    ("case", "sha256"),
    [
        pytest.param(CATALOG, "b33f348cc5cd4873b7d133834f5b2660a243afc447205510bf3d29a9c450b4c3", id="catalog"),
        pytest.param(
            LONG_CATALOG, "649bda8cc8c7cb76ed7743142567322e9743d9e71522270f3b25a19a00f2f040", id="long-catalog"
        ),
    ],
)
def test_mapping_file_is_the_one_the_command_wrote_before_it_printed(project, no_hosted_endpoint, case, sha256):
    # Each sha256 is of the file the command wrote for these samples at the commit before this addendum's work.
    metaschema, samples = write_case(project, case)
    output = write_mapping(str(metaschema), samples, project.root / OUTPUT)
    assert hashlib.sha256(output.read_bytes()).hexdigest() == sha256
