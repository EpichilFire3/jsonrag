"""The two FHIR commands take the units limit of their builds: the agent harness (`python -m jsonrag_eval.fhir_agent`)
and the scripted FHIR test (`python -m jsonrag_eval.fhir_transfer`) each take `--max-units`.

Ticket #165 (FHIR-09): "The agent harness takes `--max-units`", and spec fhir-transfer, Behaviour 32: "The scripted FHIR
test is run after the changes with a documented `max_units`". What is read is the option on the command's own help,
which argparse prints and then exits with status 0; nothing is built and no model is called.
"""

import csv
import json
import sys

import pytest
from fhir_harness import OBSERVATIONS, PATIENT, ask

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


def test_agent_harness_records_its_max_units_in_run_json(monkeypatch, tmp_path, no_hosted_endpoint):
    # Ticket criterion 3: "it takes `--max-units` and records the value in `run.json`". A stub run (`--stub-cost`, no key)
    # of the agent harness over the one patient's file in `<work>/patients/`, which the --demo zip is not read for; 300
    # questions so that the fixed sample of 300 is all of them, and `--count 1` to ask the first. `run.json` is written
    # to --output.
    work = tmp_path / "work"
    patients = work / "patients"
    patients.mkdir(parents=True)
    lines = "".join(json.dumps(observation) + "\n" for observation in OBSERVATIONS)
    (patients / f"{PATIENT}.ndjson").write_text(lines, encoding="utf-8")
    questions = tmp_path / "questions.csv"
    columns = [
        "main_table_name",
        "patient_fhir_id",
        "proc_query",
        "question_id",
        "question",
        "template",
        "true_answer",
        "val_dict",
    ]
    query = "select count(*) from chartevents"
    with questions.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        for number in range(300):
            writer.writerow(["chartevents", PATIENT, query, f"q{number:03d}", "How many?", "How many?", "[[2]]", "{}"])
    output = tmp_path / "output"
    output.mkdir()
    arguments = ["--questions", questions, "--work", work, "--output", output, "--sample", tmp_path / "sample.txt"]
    arguments += ["--limit", "1.00", "--seed", "1", "--stub-cost", "0.001", "--count", "1", "--max-units", "7777"]
    monkeypatch.setattr(sys, "argv", ["jsonrag_eval.fhir_agent", *map(str, arguments)])
    fhir_agent.main()
    record = json.loads((output / "run.json").read_text(encoding="utf-8"))
    assert record["max_units"] == 7777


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
