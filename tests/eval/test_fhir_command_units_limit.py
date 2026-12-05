"""The two FHIR commands take the units limit of their builds: the agent harness (`python -m jsonrag_eval.fhir_agent`)
and the scripted FHIR test (`python -m jsonrag_eval.fhir_transfer`) each take `--max-units`.

Ticket #165 (FHIR-09): "The agent harness takes `--max-units`", and spec fhir-transfer, Behaviour 32: "The scripted FHIR
test is run after the changes with a documented `max_units`". What is read is the option on the command's own help,
which argparse prints and then exits with status 0; nothing is built and no model is called.
"""

import sys

import pytest

from jsonrag_eval import fhir_agent, fhir_transfer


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
