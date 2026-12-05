"""The two FHIR commands take the units limit of their builds: the agent harness (`python -m jsonrag_eval.fhir_agent`)
and the scripted FHIR test (`python -m jsonrag_eval.fhir_transfer`) each take `--max-units`.

Ticket #165 (FHIR-09): "The agent harness takes `--max-units`", and spec fhir-transfer, Behaviour 32: "The scripted FHIR
test is run after the changes with a documented `max_units`". What is read is the option on the command's own help,
which argparse prints and then exits with status 0; nothing is built and no model is called.
"""

import sys

import pytest
from fhir_harness import ask

from jsonrag_eval import fhir_agent, fhir_transfer
from jsonrag_eval.fhir_transfer import summarise

COUNT_HEART_RATES = ask(
    "count",
    "chartevents",
    "Count the number of times that patient {patient_id} had a {vital_name} measurement",
    ("Heart Rate",),
    "[[2]]",
)


@pytest.mark.parametrize(
    ("command", "program"),
    [
        pytest.param(fhir_agent.main, "jsonrag_eval.fhir_agent", id="agent-harness"),
        pytest.param(fhir_transfer.main, "jsonrag_eval.fhir_transfer", id="scripted-test"),
    ],
)
def test_fhir_command_takes_the_max_units_option(monkeypatch, capsys, command, program):
    monkeypatch.setattr(sys, "argv", [program, "--help"])
    with pytest.raises(SystemExit):
        command()
    assert "--max-units" in capsys.readouterr().out


def test_scripted_summary_states_the_max_units_of_the_run_on_its_second_line(run_questions, tmp_path):
    # summarise's docstring: "`max_units` is the limit the run used (None: the product's), stated on the second line",
    # and the module's: "the value in the summary's `max_units` line". The one patient's three units fit in 5000.
    rows = run_questions([COUNT_HEART_RATES], max_units=5000)
    output = tmp_path / "summary"
    output.mkdir()
    summary = summarise(list(rows.values()), [COUNT_HEART_RATES], output, max_units=5000)
    second = summary.splitlines()[1]
    assert "max_units" in second.lower()
    assert "5000" in second


def test_scripted_summary_has_a_max_units_line_when_the_product_default_was_used(run_questions, tmp_path):
    # The same second line is there with no limit given (None: the product's); the text of its value is not specified.
    rows = run_questions([COUNT_HEART_RATES])
    output = tmp_path / "summary"
    output.mkdir()
    summary = summarise(list(rows.values()), [COUNT_HEART_RATES], output)
    assert "max_units" in summary.splitlines()[1].lower()
