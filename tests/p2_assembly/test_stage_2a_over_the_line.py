"""What stage 2a measures and reports of a render over the line (.spec/p2-assembly-card.md, Addendum 9 Behaviour 79,
84a and Failure 85; ticket #82 criteria 1 and 3).

A render whose o200k_base count is over 131,072 is over the line. Its cell keeps its o200k_base count alone; its
tokens under the other three tokenizers, its round-trip fidelity, its budget fit and its inlined coverage are not
applicable, and it is left out of every statistic over those metrics. A serialisation requirement 80's bound rules
out (minified over 131,072 / 0.95 for yaml, ts-like and flat-paths, over 131,072 / 0.75 for unquoted) is over the line
with no count. It is never round-trip checked, so it stops nothing under requirements 32 and 66, and the run continues.
Token statistics include renders over the line wherever a count exists; an unwritten serialisation has no count and is
counted apart. The metrics marked not applicable are reported over sendable renders, each with its denominator. The
`x-` share (requirement 58: inline-stub + minified, an operation's x- tokens over its render's) is unchanged, so an
operation whose anchor render is over the line, having a count, stays in it.

The hand document is built through the real OpenAPI adapter. Long texts are words of "hello", one o200k_base token
each (tests/p2_assembly/test_budgeted_pass_bound.py relies on the same).
- getHuge (GET /huge) references Huge, a string schema whose `x-notes` key holds 221,264 words, the minified size of
  the Stripe render of criterion 1. Under inline-stub its minified and pretty renders count at least 221,264 and,
  with some dozens of tokens of structure, at most 222,264; yaml, ts-like, flat-paths and unquoted are ruled out. Its
  x- member is nearly all of its anchor render, so its x- share is above 0.999.
- getSmall (GET /small) references Small, one property: under inline-stub every render is a few dozen tokens and
  fits 1k, round-trips, and inlines its one reachable component (coverage 1). It has no x- key.
Measured together for W-BIG, the inline-stub cells hold one render over the line and one sendable render, so a
statistic over sendable renders is getSmall's alone: a denominator of 1, a round-trip share of 1, fits of 1 and a
coverage of 1 with coverage_operations 1, where entering getHuge would give 2 and halve the share and the fits. The
workload's x- share is the mean of about 1 and 0: about 0.5, where leaving getHuge out would give 0.

The model tokenizers are the external boundary: Measurements gets a counter here that counts a text as its number of
characters under each, so a model statistic that took getHuge's text in (over 1,300,000 characters) shows it, while
getSmall's texts are under 10,000 characters.

The run: stage 2a over a hand-written corpus (tests/p2_assembly/conftest.py, hand_stage_2a) whose W-GURU documents are
the getHuge document above (its query names GET /huge, the gold operation) and a reading document, whose one
operation, getReading (GET /reading), references Reading: a number schema with a description of 150,000 words and a
maximum of 1e400, a JSON number that overflows to infinity. Its inline-stub minified count, about 150,000, lies between
131,072 / 0.95 and 131,072 / 0.75, so its unquoted text is written, over the line by its own count, and yaml, ts-like
and flat-paths are not. The unquoted serialisation of 1e400 does not round-trip
(tests/p2_assembly/test_stage_2a_round_trip_stop.py), so a stage that round-trip checked this unquoted render would stop
the run under requirement 32. Pointers and the budgeted policies keep the component unexpanded, so the sendable renders
hold neither the long text nor the overflowing number. The run counts tokens under the real model tokenizers, so it
needs the network or a populated Hugging Face cache, as that file's runs do.
"""

import copy
import json

import pytest

from jsonrag.openapi import OpenApiAdapter
from p2_assembly.stage_2a import Measurements

SHA = "5e884898da28047151d0e56f8dc6292773603d0d6aabbdd62a11ef721d1542d8"
NAME = "huge.json"
HUGE_GET = f"{NAME}#/paths/~1huge/get"
SMALL_GET = f"{NAME}#/paths/~1small/get"
SIX = ["flat-paths", "minified", "pretty", "ts-like", "unquoted", "yaml"]
ALWAYS_WRITTEN = ["minified", "pretty"]
RULED_OUT = ["flat-paths", "ts-like", "unquoted", "yaml"]
MODEL_STATISTICS = [
    "median_deepseek-v4.1-flash",
    "p95_deepseek-v4.1-flash",
    "max_deepseek-v4.1-flash",
    "median_gemma-4-31b",
    "p95_gemma-4-31b",
    "max_gemma-4-31b",
    "median_gpt-oss-20b",
    "p95_gpt-oss-20b",
    "max_gpt-oss-20b",
]
FRACTION = 0.005


def hello(words):
    """A text of the given number of words of "hello", one o200k_base token each."""
    return " ".join(["hello"] * words)


def get_operation(operation_id, component):
    """A GET operation whose 200 response references the component named."""
    return {
        "operationId": operation_id,
        "responses": {
            "200": {
                "description": "ok",
                "content": {"application/json": {"schema": {"$ref": f"#/components/schemas/{component}"}}},
            }
        },
    }


HUGE_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Huge notes", "version": "1.0.0"},
    "paths": {
        "/huge": {"get": get_operation("getHuge", "Huge")},
        "/small": {"get": get_operation("getSmall", "Small")},
    },
    "components": {
        "schemas": {
            "Huge": {"type": "string", "x-notes": hello(221_264)},
            "Small": {"type": "object", "properties": {"name": {"type": "string", "description": "Registered name"}}},
        }
    },
}

READING_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Hand reading", "version": "1.0.0"},
    "paths": {"/reading": {"get": get_operation("getReading", "Reading")}},
    "components": {
        "schemas": {"Reading": {"type": "number", "maximum": "OVERFLOW", "description": hello(150_000)}},
    },
}
# The document as text, its maximum the number 1e400, which no Python float writes.
READING_TEXT = json.dumps(READING_DOCUMENT).replace('"OVERFLOW"', "1e400") + "\n"

PETS_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Hand pets", "version": "1.0.0"},
    "paths": {
        "/pets": {
            "get": {
                "operationId": "listPets",
                "summary": "List pets",
                "responses": {
                    "200": {
                        "description": "The pets",
                        "content": {"application/json": {"schema": {"type": "array", "items": {"type": "string"}}}},
                    }
                },
            }
        }
    },
}

GURU_HUGE = "guru-huge.json"
GURU_READING = "guru-reading.json"
BIG_PETS = "big-pets.json"


class CharacterCounter:
    """Counts a text as its number of characters under each of the three model tokenizers."""

    def count_others(self, text: str) -> dict[str, int]:
        return {"deepseek-v4.1-flash": len(text), "gemma-4-31b": len(text), "gpt-oss-20b": len(text)}


@pytest.fixture(scope="module")
def huge_measurements():
    """getHuge, then getSmall, measured for W-BIG in every cell."""
    measurements = Measurements(CharacterCounter())
    graph = OpenApiAdapter().build(copy.deepcopy(HUGE_DOCUMENT), NAME, SHA)
    reported = []
    measurements.measure("w-big", NAME, graph, HUGE_GET, reported.append)
    measurements.measure("w-big", NAME, graph, SMALL_GET, reported.append)
    return measurements


@pytest.fixture(scope="module")
def inline_stub_records(huge_measurements, read_table):
    """The W-BIG inline-stub records of the cells table, by serialisation."""
    _, records = read_table(huge_measurements.cell_table())
    return {
        record["serialisation"]: record
        for record in records
        if record["workload"] == "w-big" and record["policy"] == "inline-stub"
    }


def inline_stub_cells(measurements, serialisation):
    """The measured inline-stub cells of one serialisation, one per operation."""
    return [
        cell for cell in measurements.cells if cell.policy == "inline-stub" and cell.serialisation == serialisation
    ]


@pytest.mark.parametrize("serialisation", ALWAYS_WRITTEN)
def test_cell_of_a_render_over_the_line_keeps_its_o200k_base_count_alone(serialisation, huge_measurements):
    cells = inline_stub_cells(huge_measurements, serialisation)
    assert [
        (sorted(cell.tokens), cell.tokens["o200k_base"] >= 221_264) for cell in cells if cell.is_over_the_line
    ] == [(["o200k_base"], True)]


@pytest.mark.parametrize("serialisation", RULED_OUT)
def test_cell_ruled_out_by_the_bound_has_no_token_count(serialisation, huge_measurements):
    cells = inline_stub_cells(huge_measurements, serialisation)
    assert [cell.tokens for cell in cells if cell.is_over_the_line] == [None]


@pytest.mark.parametrize("serialisation", SIX)
def test_cell_of_a_render_over_the_line_marks_round_trip_and_coverage_not_applicable(
    serialisation, huge_measurements
):
    cells = inline_stub_cells(huge_measurements, serialisation)
    assert [(cell.is_round_trip, cell.coverage) for cell in cells if cell.is_over_the_line] == [(None, None)]


@pytest.mark.parametrize("serialisation", ALWAYS_WRITTEN)
def test_cell_table_token_statistics_include_the_count_of_a_render_over_the_line(serialisation, inline_stub_records):
    assert 221_264 <= float(inline_stub_records[serialisation]["max_o200k_base"]) <= 222_264


@pytest.mark.parametrize("serialisation", ALWAYS_WRITTEN)
def test_cell_table_counts_a_render_over_the_line_with_a_count(serialisation, inline_stub_records):
    record = inline_stub_records[serialisation]
    assert (float(record["over_the_line"]), float(record["unwritten"])) == (1.0, 0.0)


@pytest.mark.parametrize("serialisation", RULED_OUT)
def test_cell_table_counts_an_unwritten_serialisation_apart_from_the_token_statistics(
    serialisation, inline_stub_records
):
    # getSmall's render alone has a count, a few dozen tokens.
    record = inline_stub_records[serialisation]
    assert (float(record["unwritten"]), float(record["max_o200k_base"]) <= 1_000) == (1.0, True)


@pytest.mark.parametrize("serialisation", SIX)
def test_cell_table_counts_the_sendable_renders(serialisation, inline_stub_records):
    assert float(inline_stub_records[serialisation]["sendable"]) == 1.0


@pytest.mark.parametrize("serialisation", ALWAYS_WRITTEN)
def test_cell_table_model_tokenizer_statistics_are_over_sendable_renders_alone(serialisation, inline_stub_records):
    record = inline_stub_records[serialisation]
    assert {column: float(record[column]) <= 10_000 for column in MODEL_STATISTICS} == dict.fromkeys(
        MODEL_STATISTICS, True
    )


@pytest.mark.parametrize("serialisation", ["minified", "pretty", "unquoted"])
def test_cell_table_round_trip_share_is_over_sendable_renders(serialisation, inline_stub_records):
    assert float(inline_stub_records[serialisation]["round_trip_share"]) == pytest.approx(1.0, abs=FRACTION)


@pytest.mark.parametrize("serialisation", SIX)
def test_cell_table_budget_fit_is_over_sendable_renders_with_its_denominator(serialisation, inline_stub_records):
    record = inline_stub_records[serialisation]
    columns = ["fit_1k", "fit_4k", "fit_16k", "fit_operations"]
    assert {column: float(record[column]) for column in columns} == pytest.approx(
        dict.fromkeys(columns, 1.0), abs=FRACTION
    )


@pytest.mark.parametrize("serialisation", SIX)
def test_cell_table_coverage_is_over_sendable_renders_with_its_denominator(serialisation, inline_stub_records):
    record = inline_stub_records[serialisation]
    columns = ["coverage_mean", "coverage_operations"]
    assert {column: float(record[column]) for column in columns} == pytest.approx(
        dict.fromkeys(columns, 1.0), abs=FRACTION
    )


def test_share_table_x_share_includes_an_operation_whose_anchor_render_is_over_the_line(
    huge_measurements, read_table
):
    _, records = read_table(huge_measurements.share_table())
    assert [float(record["extension_token_share"]) for record in records if record["workload"] == "w-big"] == [
        pytest.approx(0.5, abs=FRACTION)
    ]


@pytest.fixture(scope="module")
def over_the_line_corpus(tmp_path_factory, hand_stage_2a):
    """The hand-written corpus root: W-GURU with the huge and the reading documents, W-BIG with a pets document."""
    return hand_stage_2a.build_corpus(
        tmp_path_factory.mktemp("over-the-line-corpus"),
        [
            (GURU_HUGE, HUGE_DOCUMENT, "GET", "/huge", "read the huge notes"),
            (GURU_READING, READING_TEXT, "GET", "/reading", "read the overflowing reading"),
        ],
        [(BIG_PETS, PETS_DOCUMENT, "GET", "/pets", "list the pets")],
    )


@pytest.fixture(scope="module")
def over_the_line_run(hand_stage_2a, over_the_line_corpus):
    """Stage 2a over the two W-GURU documents: its result."""
    result, _ = hand_stage_2a.run(over_the_line_corpus, [GURU_HUGE, GURU_READING])
    return result


def inline_stub_rows(result, document):
    """The run's inline-stub rows of one document, by serialisation."""
    return {
        row.serialisation: row
        for row in result.operation_rows
        if row.document == document and row.policy == "inline-stub"
    }


def test_stage_2a_run_over_renders_over_the_line_ends_complete_with_no_stop(over_the_line_run):
    assert (over_the_line_run.status, over_the_line_run.stop) == ("complete", "")


@pytest.mark.parametrize(
    ("document", "has_no_count"),
    [
        pytest.param(
            GURU_HUGE,
            {"flat-paths": True, "minified": False, "pretty": False, "ts-like": True, "unquoted": True, "yaml": True},
            id="huge-minified-and-pretty-alone-written",
        ),
        pytest.param(
            GURU_READING,
            {"flat-paths": True, "minified": False, "pretty": False, "ts-like": True, "unquoted": False, "yaml": True},
            id="reading-unquoted-written-beside-minified-and-pretty",
        ),
    ],
)
def test_stage_2a_rows_over_the_line_have_a_count_only_where_written(document, has_no_count, over_the_line_run):
    rows = inline_stub_rows(over_the_line_run, document)
    assert {serialisation: row.tokens is None for serialisation, row in rows.items()} == has_no_count


@pytest.mark.parametrize(
    ("document", "written"),
    [
        pytest.param(GURU_HUGE, ["minified", "pretty"], id="huge"),
        pytest.param(GURU_READING, ["minified", "pretty", "unquoted"], id="reading-unquoted-by-its-own-count"),
    ],
)
def test_stage_2a_written_rows_over_the_line_keep_a_count_over_the_line(document, written, over_the_line_run):
    rows = inline_stub_rows(over_the_line_run, document)
    assert {
        serialisation: row.tokens > 131_072 for serialisation, row in rows.items() if row.tokens is not None
    } == dict.fromkeys(written, True)


@pytest.mark.parametrize("document", [pytest.param(GURU_HUGE, id="huge"), pytest.param(GURU_READING, id="reading")])
def test_stage_2a_rows_over_the_line_carry_no_round_trip_and_the_over_the_line_flag(document, over_the_line_run):
    rows = inline_stub_rows(over_the_line_run, document)
    assert {serialisation: (row.is_round_trip, row.flag) for serialisation, row in rows.items()} == dict.fromkeys(
        SIX, (None, "over the line")
    )
