"""Run 1's report command (jsonrag_eval.rerun_report.main): the README and the summary page are written only when run 1
wins.

Spec items (final-comparison-rerun): Behaviour 29 (run 1 wins when jsonrag tuned with tools beats standard tuned, by the
script grade averaged over the two models, on at least 3 of the 6 formats; then the README carries the headline linked to
the full report and a summary page sits beside earlier experiments' pages; otherwise neither is written), and the
technical constraint that run 1's results stay out of the README and documentation unless run 1 wins.

The command's inputs and outputs are the ones the ledger's "Bundle, round 2" lists: TUNE/check-1.json and recall.json,
HELD_OUT_SWEEP/recall.json, RUN/check-2.json, RUN/held-out/rows.jsonl and draw.json; it writes OUTPUT/report.md always,
and the README block (in place) and SUMMARY_DIR/final-comparison.md only on a win. Every row is written by hand
(report_fixtures.rows_with_wins: 3 winning formats win, 2 do not) inside the test's temporary directory; nothing is
read from or written to the repository's own README or docs.
"""

import pytest
from report_fixtures import rows_with_wins

from jsonrag_eval.rerun_report import main
from jsonrag_eval.rerun_sweep import Check
from jsonrag_eval.slice_run import Draw

FINDINGS = "docs/findings/final-comparison-pilot.md"
README = "# jsonrag\n\nRetrieval over JSON documents by their schema.\n"
INDEX = (
    "# Experiments\n\n"
    "| Experiment | Question | Result |\n"
    "| --- | --- | --- |\n"
    "| [Phase 0](phase-0.md) | Which serialisation reads best? | unquoted notation |\n"
)


def report_run(directory, wins, finished=None):
    """main over inputs with `wins` winning formats; the README and the summary directory it was given, which holds the
    summary page `finished` when one is given."""
    rows = rows_with_wins(wins)
    tune = directory / "tune"
    tune.mkdir()
    (tune / "check-1.json").write_text(
        Check(name="check 1", figures=(), needed=2, passed=True).model_dump_json(), "utf-8"
    )
    (tune / "recall.json").write_text("[]", encoding="utf-8")
    sweep = directory / "held-out-sweep"
    sweep.mkdir()
    (sweep / "recall.json").write_text("[]", encoding="utf-8")
    run = directory / "run"
    held_out = run / "held-out"
    held_out.mkdir(parents=True)
    (run / "check-2.json").write_text(
        Check(name="check 2", figures=(), needed=3, passed=True).model_dump_json(), "utf-8"
    )
    (held_out / "rows.jsonl").write_text("".join(row.model_dump_json() + "\n" for row in rows), encoding="utf-8")
    ids = tuple(dict.fromkeys(row.question for row in rows))
    draw = Draw(seed=7, split="held_out", ids=ids, short=(), run_zero=ids[:1], left_out=0)
    (held_out / "draw.json").write_text(draw.model_dump_json(), encoding="utf-8")
    output = directory / "report"
    output.mkdir()
    readme = directory / "README.md"
    readme.write_text(README, encoding="utf-8")
    summary_dir = directory / "docs" / "experiments"
    summary_dir.mkdir(parents=True)
    (summary_dir / "README.md").write_text(INDEX, encoding="utf-8")
    if finished is not None:
        (summary_dir / "final-comparison.md").write_text(finished, encoding="utf-8")
    main(
        [
            str(tune),
            str(sweep),
            str(run),
            str(output),
            "--findings",
            FINDINGS,
            "--readme",
            str(readme),
            "--summary-dir",
            str(summary_dir),
        ]
    )
    return readme, summary_dir


@pytest.fixture
def won(tmp_path):
    return report_run(tmp_path, 3)


@pytest.fixture
def lost(tmp_path):
    return report_run(tmp_path, 2)


def test_report_command_on_a_win_writes_the_summary_page(won):
    _, summary_dir = won
    assert (summary_dir / "final-comparison.md").is_file()


def test_report_command_keeps_a_summary_page_finished_by_hand(tmp_path):
    _, summary_dir = report_run(tmp_path, 3, finished="# Finished by hand\n")
    assert (summary_dir / "final-comparison.md").read_text(encoding="utf-8") == "# Finished by hand\n"


def test_report_command_on_a_win_links_the_readme_to_the_report(won):
    readme, _ = won
    assert "report.md" not in README
    assert "report.md" in readme.read_text(encoding="utf-8")


def test_report_command_on_a_loss_leaves_the_readme_unchanged(lost):
    readme, _ = lost
    assert readme.read_text(encoding="utf-8") == README


def test_report_command_on_a_loss_writes_no_summary_page(lost):
    _, summary_dir = lost
    assert {path.name: path.read_text(encoding="utf-8") for path in summary_dir.iterdir()} == {"README.md": INDEX}
