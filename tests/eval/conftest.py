"""Fixtures of the scripted FHIR test's run tests, over the harness of fhir_harness.py: the metaschema and mapping written
to the test's temporary directory, the one patient's observations as its file of lines, and every connection refused.

`run_questions` gives the rows of a run by the id of their question; `run_and_summarise` also summarises them and gives
the summary text and the per-question table's rows by question id.
"""

import csv
import json

import pytest
from fhir_harness import MAPPING, METASCHEMA, OBSERVATIONS, PATIENT

from jsonrag.mapping import Mapping
from jsonrag_eval.fhir_transfer import Present, run, summarise
from jsonrag_eval.scripted_questions import make_class


@pytest.fixture
def run_questions(tmp_path, no_hosted_endpoint):
    """The rows of a run over the one patient, by the id of their question."""
    metaschema = tmp_path / "records.schema.json"
    metaschema.write_text(json.dumps(METASCHEMA), encoding="utf-8")
    mapping = Mapping.model_validate(MAPPING)
    patients = tmp_path / "patients"
    patients.mkdir()
    lines = "".join(json.dumps(observation) + "\n" for observation in OBSERVATIONS)
    (patients / f"{PATIENT}.ndjson").write_text(lines, encoding="utf-8")
    work = tmp_path / "work"
    work.mkdir()
    present = Present(types=frozenset({"Observation"}), open_visit=frozenset())

    def ask_all(questions, **options):
        rows = list(run(questions, make_class(metaschema, mapping), patients, work, present, **options))
        return {row["id"]: row for row in rows}

    return ask_all


@pytest.fixture
def run_and_summarise(run_questions, tmp_path):
    """Run the questions over the one patient and summarise the rows: the summary text and the per-question table's
    rows by question id."""
    output = tmp_path / "output"
    output.mkdir()

    def ask_all(questions, **options):
        rows = run_questions(questions, **options)
        summary = summarise(list(rows.values()), questions, output)
        with (output / "fhir-transfer-per-question.tsv").open(newline="", encoding="utf-8") as table:
            written = {row["id"]: row for row in csv.DictReader(table, delimiter="\t")}
        return summary, written

    return ask_all
