"""The gates' records come before any measured row (.spec/p2-assembly-card.md, Behaviour 36 and 37; ticket #65
criterion 5).

A finished dry run and bridge check record their results before any measured row exists, and a measured run calls
gates.require_gates before its first row: it raises GateError naming each gate whose record is missing or did not
pass. The names are the gates module's DRY_RUN and BRIDGE_CHECK. With no gate run, both are named. With both gates
passed in one directory, against GateStub (tests/p2_assembly/gate_stub.py) on 127.0.0.1, the measured run may start.
The bridge check there is answered validly for 33 of phase 0's 40 tasks, as phase 0's first sample was; the dry run's
pinned endpoints are listed at no cost and its replies cost nothing, so its projection is far below USD 3.00. A gate
that passed or stopped alone is read the same way in tests/p2_assembly/test_dry_run.py and
tests/p2_assembly/test_bridge_check.py.
"""

import re

import pytest
from gate_stub import bridge_contents

from jsonrag_eval.clients import ClientFactory
from jsonrag_eval.spend import CostLog
from p2_assembly.bridge_check import run_bridge_check
from p2_assembly.dry_run import run_dry_run
from p2_assembly.gates import BRIDGE_CHECK, DRY_RUN, Endpoint, GateError, require_gates

API_KEY = "sk-or-v1-stub"
OPEN_WORKLOAD = "w-guru"
HARD_CAP = 3.0

GATES = [
    pytest.param(DRY_RUN, id="dry-run"),
    pytest.param(BRIDGE_CHECK, id="bridge-check"),
]


@pytest.mark.parametrize("gate", GATES)
def test_measured_run_refuses_to_start_without_a_gate_record(gate, tmp_path):
    directory = tmp_path / "gates"
    directory.mkdir()
    with pytest.raises(GateError, match=re.escape(gate)):
        require_gates(directory)


@pytest.mark.usefixtures("loopback_only")
def test_measured_run_may_start_once_both_gates_have_passed(
    tmp_path, gate_stub, phase_0, phase_0_selftest, gate_inputs, model_counter
):
    gate_stub.contents = bridge_contents(phase_0, phase_0_selftest, 33)
    cost_log = CostLog(tmp_path / "costs.tsv", hard_cap=HARD_CAP)
    endpoint = Endpoint(
        factory=ClientFactory(OPEN_WORKLOAD, cost_log), api_key=API_KEY, base_url=gate_stub.base_url, backoff=0.0
    )
    directory = tmp_path / "gates"
    directory.mkdir()
    run_bridge_check(endpoint, phase_0, directory)
    run_dry_run(endpoint, gate_inputs.plan, gate_inputs.inventory, model_counter, cost_log, directory)
    assert require_gates(directory) is None
