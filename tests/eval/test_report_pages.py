"""The final comparison's written results (jsonrag_eval.report_write, jsonrag_eval.report_pages): the full report, the
README headline block, the summary page with its index row, and the writer's command.

Spec items (final-comparison): Behaviour 28 (the report's sections: headline, full tables, "where we lose", scatter,
token-cost lines, the Stripe bonus set apart, the out-of-the-box column, agreement rates with every disagreeing reply,
the change log with reasons), 29 (the README carries the headline only, wins only, each figure linking to the report,
equal to the report's figures), 30 (the summary page beside the earlier ones); Failure 32 and 33 ("ran out of window" and
"does not fit the window" shown as their own segments); Data flow, Report 1 to 3; Addendum 1 Behaviour 1 (the command
runs on fixture rows with no paid call and no network) and 2 (figures rest on the held-out run only: a tuning row is
refused).

Every input is a hand-written row or record (report_fixtures). Every file the writer touches is under tmp_path: the
README is a small one the test writes there, never the repo's own, and nothing is written under any results/ directory.
"""

import re

import pytest
from report_fixtures import (
    CHARTED,
    MODEL_A,
    MODEL_B,
    NO_FIT,
    RAN_OUT,
    TIED,
    UNREADABLE,
    R,
    W,
    cell,
    charted_and_tied_rows,
    choices_for_every_format,
    records_for,
    slice_row,
    sweep_row,
)
from sweep_fixtures import FIRST_PIPELINE

from jsonrag_eval.report_charts import pct
from jsonrag_eval.report_pages import (
    BLOCK_END,
    BLOCK_START,
    add_index_row,
    apply_block,
    headline_rows,
    readme_block,
    summary_page,
)
from jsonrag_eval.report_tables import headline, kind_cells
from jsonrag_eval.report_write import Change, main, write_report
from jsonrag_eval.unseen_formats import DocumentOutcome, OutOfTheBox

REPORT_LINK = "results/final-comparison/report.md"
CHART_LINK = "results/final-comparison/headline.svg"

DISAGREEING = ("ctx-judge-says-wrong", "ctx-judge-unreadable")
OVERSIZE_DOCUMENT = "fhir/patient-1.json"
CHANGE = Change(
    when="2026-12-08",
    change="Dropped the second counting question of the patient bundle",
    reason="Its gold named a field the bundle lacks",
)
# Markdown inline links, [text](target), for reading a block's text without its link targets.
INLINE_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")


def report_rows():
    """The headline rows of report_fixtures, the fhir patient bundle too large for the whole-document window (140,000
    tokens per question), and four find-unit questions under jsonrag context only: one reply whose grades match, one the
    judge called wrong, one the judge could not read, and one that ran out of window."""
    return [
        *charted_and_tied_rows(),
        *cell("whole-document", MODEL_A, [NO_FIT, NO_FIT], prefix="fh", fmt=TIED, given_tokens=140_000),
        *cell("whole-document", MODEL_B, [NO_FIT, NO_FIT], prefix="fh", fmt=TIED, given_tokens=140_000),
        slice_row("ctx-agree", "jsonrag-context", MODEL_A, R, kind="find_unit"),
        slice_row(DISAGREEING[0], "jsonrag-context", MODEL_A, R, kind="find_unit", judge=W),
        slice_row(DISAGREEING[1], "jsonrag-context", MODEL_A, W, kind="find_unit", judge=UNREADABLE),
        slice_row("ctx-ran-out", "jsonrag-context", MODEL_A, RAN_OUT, kind="find_unit"),
    ]


def bonus_rows():
    return [
        slice_row("stripe-0", "whole-document", MODEL_A, R),
        slice_row("stripe-1", "whole-document", MODEL_A, W),
    ]


def report_sweep_rows():
    return [
        sweep_row("sw-0", "jsonrag", "hybrid", True),
        sweep_row("sw-1", "jsonrag", "hybrid", False),
        sweep_row("sw-0", "standard", FIRST_PIPELINE.ranking, True, pipeline=FIRST_PIPELINE, k=10),
        sweep_row("sw-1", "standard", FIRST_PIPELINE.ranking, True, pipeline=FIRST_PIPELINE, k=10),
        sweep_row("sw-0", "recipe", "hybrid", True, k=10),
        sweep_row("sw-1", "recipe", "hybrid", False, k=10),
        sweep_row("sd-0", "standard", FIRST_PIPELINE.ranking, False, pipeline=FIRST_PIPELINE, k=10, kind="deep_fact"),
        sweep_row("sd-1", "standard", FIRST_PIPELINE.ranking, False, pipeline=FIRST_PIPELINE, k=10, kind="deep_fact"),
    ]


def out_of_the_box():
    return (
        OutOfTheBox(
            format="geojson",
            is_success=True,
            documents=(DocumentOutcome(document="geojson/harbour.json", built=True),),
        ),
        OutOfTheBox(format="azure-arm", is_success=False, stage="derive", message="no schema matched the template"),
    )


@pytest.fixture
def report():
    rows = report_rows()
    sweep = report_sweep_rows()
    bonus = bonus_rows()
    return write_report(
        records_for([*rows, *sweep, *bonus]),
        choices_for_every_format(),
        sweep,
        rows,
        bonus=bonus,
        results=out_of_the_box(),
        changes=(CHANGE,),
    )


@pytest.fixture
def result():
    return headline(report_rows())


def test_report_has_a_where_we_lose_section(report):
    assert "where we lose" in report.lower()


@pytest.mark.parametrize("segment", [RAN_OUT, NO_FIT], ids=["ran-out-of-window", "does-not-fit-the-window"])
def test_report_shows_window_outcomes_as_their_own_segments(report, segment):
    assert segment in report


@pytest.mark.parametrize("question_id", DISAGREEING, ids=["judge-said-wrong", "judge-unreadable"])
def test_report_lists_every_disagreeing_reply(report, question_id):
    assert question_id in report


def test_report_logs_each_change_with_its_reason(report):
    assert [CHANGE.change in report, CHANGE.reason in report] == [True, True]


def test_report_names_the_token_cost_of_each_oversize_document(report):
    assert OVERSIZE_DOCUMENT in report


def test_report_sets_the_stripe_bonus_apart(report):
    assert "stripe" in report.lower()


@pytest.mark.parametrize("name", ["geojson", "azure"], ids=["geojson", "azure-arm"])
def test_report_names_both_unseen_formats_out_of_the_box(report, name):
    assert name in report.lower()


@pytest.mark.parametrize("model", [MODEL_A, MODEL_B])
def test_report_tables_name_every_answering_model(report, model):
    assert model in report


def test_report_carries_every_headline_figure(report, result):
    cells = [text for row in headline_rows(result) for text in row]
    assert cells != []
    assert [text for text in cells if text not in report] == []


def test_report_refuses_a_tuning_row():
    rows = [*report_rows(), slice_row("tune-0", "jsonrag-tools", MODEL_A, R, split="tuning")]
    with pytest.raises(ValueError, match="tuning"):
        write_report(records_for(rows), choices_for_every_format(), report_sweep_rows(), rows)


def test_report_holds_a_retrieval_row_per_format_and_kind(report):
    cells = kind_cells(report_sweep_rows())
    assert {(entry.format, entry.kind) for entry in cells} == {(CHARTED, "find_unit"), (CHARTED, "deep_fact")}
    lines = report.splitlines()
    missing = [
        (entry.format, entry.kind, entry.rung)
        for entry in cells
        if not any(
            entry.format in line
            and (entry.kind in line or entry.kind.replace("_", " ") in line)
            and pct(entry.every_field) in line
            for line in lines
        )
    ]
    assert missing == []


def test_readme_block_links_the_report(result):
    assert REPORT_LINK in readme_block(result, REPORT_LINK, CHART_LINK)


def test_readme_block_links_the_chart(result):
    assert CHART_LINK in readme_block(result, REPORT_LINK, CHART_LINK)


def test_readme_block_carries_every_headline_figure(result):
    text = INLINE_LINK.sub(r"\1", readme_block(result, REPORT_LINK, CHART_LINK))
    cells = [cell_text for row in headline_rows(result) for cell_text in row]
    assert cells != []
    assert [cell_text for cell_text in cells if cell_text not in text] == []


def test_readme_block_shows_no_left_off_format(result):
    assert [entry.format for entry in result.left_off] == [TIED]
    assert TIED not in readme_block(result, REPORT_LINK, CHART_LINK).lower()


def test_each_headline_rate_links_the_report(result):
    counts = [sum(REPORT_LINK in text for text in row) for row in headline_rows(result, link=REPORT_LINK)]
    assert len(counts) == 1
    assert counts[0] >= 3


README = "# jsonrag\n\nIntro.\n"
NEW_BLOCK = f"{BLOCK_START}\nnew headline\n{BLOCK_END}"
MARKED_README = f"# jsonrag\n\nIntro.\n\n{BLOCK_START}\nold headline\n{BLOCK_END}\n\n## Install\n"


def test_apply_block_replaces_the_marked_block():
    text = apply_block(MARKED_README, NEW_BLOCK)
    assert ["old headline" in text, "new headline" in text, text.count(BLOCK_START)] == [False, True, 1]


def test_apply_block_keeps_the_text_around_the_marked_block():
    text = apply_block(MARKED_README, NEW_BLOCK)
    assert [text.startswith("# jsonrag\n\nIntro.\n"), text.rstrip().endswith("## Install")] == [True, True]


def test_apply_block_appends_the_block_when_the_readme_has_none():
    assert BLOCK_START not in README
    text = apply_block(README, NEW_BLOCK)
    assert [text.startswith("# jsonrag\n\nIntro."), text.rstrip().endswith(NEW_BLOCK)] == [True, True]


INDEX = (
    "# Experiments\n\nEach experiment's summary page.\n\n"
    "| Experiment | Question | Result |\n| --- | --- | --- |\n"
    "| [P1](p1.md) | a | b |\n| [P2](p2.md) | c | d |\n\n"
    "Older notes live in the paper.\n"
)
LAST_ROW = "| [P2](p2.md) | c | d |"


def added_lines(text):
    return [line for line in text.splitlines() if line not in INDEX.splitlines()]


def test_index_gets_one_row_after_the_last_row_of_its_table():
    lines = add_index_row(INDEX).splitlines()
    added = added_lines("\n".join(lines))
    assert len(added) == 1
    assert lines.index(added[0]) == INDEX.splitlines().index(LAST_ROW) + 1


def test_index_row_names_the_final_comparison_page():
    added = added_lines(add_index_row(INDEX))
    assert [("final-comparison" in line, line.startswith("|")) for line in added] == [(True, True)]


def test_index_that_has_the_row_is_unchanged():
    once = add_index_row(INDEX)
    assert add_index_row(once) == once


def test_summary_page_links_the_report(result):
    assert REPORT_LINK in summary_page(result, REPORT_LINK, (2, 1), 0.5)


def write_inputs(directory, rows):
    """RECORDS, CHOICES, SWEEP_ROWS and SLICE_ROWS under directory, as the stored-row readers read them."""
    sweep = report_sweep_rows()
    paths = [directory / name for name in ("records.json", "choices.json", "sweep-rows.jsonl", "slice-rows.jsonl")]
    paths[0].write_text(records_for([*rows, *sweep]).model_dump_json(), encoding="utf-8")
    paths[1].write_text(choices_for_every_format().model_dump_json(), encoding="utf-8")
    paths[2].write_text("".join(f"{row.model_dump_json()}\n" for row in sweep), encoding="utf-8")
    paths[3].write_text("".join(f"{row.model_dump_json()}\n" for row in rows), encoding="utf-8")
    return [str(path) for path in paths]


@pytest.fixture
def output(tmp_path):
    directory = tmp_path / "output"
    directory.mkdir()
    return directory


@pytest.fixture
def readme(tmp_path):
    path = tmp_path / "README.md"
    path.write_text(README, encoding="utf-8")
    return path


@pytest.fixture
def written(tmp_path, output, readme, no_hosted_endpoint):
    main([*write_inputs(tmp_path, report_rows()), str(output), "--readme", str(readme)])
    return output


def test_writer_writes_the_report_and_both_figures(written):
    assert {"report.md", "scatter.svg", "headline.svg"} <= {path.name for path in written.iterdir()}


def test_writer_puts_the_headline_into_the_readme(written, readme):
    text = readme.read_text(encoding="utf-8")
    assert [text.startswith("# jsonrag\n\nIntro."), BLOCK_START in text] == [True, True]


EARLIER_PAGE = "p0-embed-screen.md"
EARLIER_ROW = "| [P0-embed-screen](p0-embed-screen.md) | Which embedder ranks the fields best? |"
EXPERIMENTS_INDEX = f"# Experiments\n\n| experiment | question in one line |\n| --- | --- |\n{EARLIER_ROW}\n"


@pytest.fixture
def experiments(tmp_path):
    """A summary directory in the shape of docs/experiments: one earlier page and the index README.md listing it."""
    directory = tmp_path / "experiments"
    directory.mkdir()
    (directory / EARLIER_PAGE).write_text("# P0 embed screen\n", encoding="utf-8")
    (directory / "README.md").write_text(EXPERIMENTS_INDEX, encoding="utf-8")
    return directory


@pytest.fixture
def summarised(tmp_path, output, experiments, no_hosted_endpoint):
    assert not (experiments / "final-comparison.md").exists()
    main([*write_inputs(tmp_path, report_rows()), str(output), "--summary-dir", str(experiments)])
    return experiments


def test_writer_writes_the_summary_page_beside_the_earlier_pages(summarised):
    assert {EARLIER_PAGE, "final-comparison.md"} <= {path.name for path in summarised.iterdir()}


def test_writer_adds_the_summary_page_row_to_the_index(summarised):
    lines = (summarised / "README.md").read_text(encoding="utf-8").splitlines()
    added = [line for line in lines if line not in EXPERIMENTS_INDEX.splitlines()]
    assert [("final-comparison.md" in line, line.startswith("|")) for line in added] == [(True, True)]


def test_writer_keeps_the_earlier_rows_of_the_index(summarised):
    assert EARLIER_ROW in (summarised / "README.md").read_text(encoding="utf-8").splitlines()


def test_writer_refuses_a_tuning_row_and_writes_no_report(tmp_path, output, no_hosted_endpoint):
    rows = [*report_rows(), slice_row("tune-0", "jsonrag-tools", MODEL_A, R, split="tuning")]
    arguments = [*write_inputs(tmp_path, rows), str(output)]
    with pytest.raises(ValueError, match="tuning"):
        main(arguments)
    assert not (output / "report.md").exists()
