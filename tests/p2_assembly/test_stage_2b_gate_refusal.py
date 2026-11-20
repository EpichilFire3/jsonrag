"""Stage 2b starts only after both gates have passed (.spec/p2-assembly-card.md, Stage 2b data flow step 2 and Failure 36
and 37; ticket criterion: given a dry run or bridge check that has not passed, when stage 2b starts, then no measured row
is written).

run_stage_2b raises GateError, before any row, when a gate did not pass. A gate has not passed when its record is
missing or records that it did not pass; each gate writes its record as the file gates.DRY_RUN or gates.BRIDGE_CHECK
names in the directory the measured run is given (write_gate_records, tests/p2_assembly/stage_stub.py). A refused run writes no
measured_rows.jsonl and sends nothing, the ceiling's sample included.

The plan is the two-task plan (build_stage_inputs), run by run_stage against the provider stub on 127.0.0.1;
refuse_off_loopback refuses any other connection.
"""

import pytest
from stage_stub import ROWS_FILE

from p2_assembly.gates import BRIDGE_CHECK, DRY_RUN, GateError

pytestmark = pytest.mark.usefixtures("refuse_off_loopback")

GATES_NOT_PASSED = [
    pytest.param({}, id="no-gate-record"),
    pytest.param({BRIDGE_CHECK: True}, id="dry-run-missing"),
    pytest.param({DRY_RUN: True}, id="bridge-check-missing"),
    pytest.param({DRY_RUN: False, BRIDGE_CHECK: True}, id="dry-run-not-passed"),
    pytest.param({DRY_RUN: True, BRIDGE_CHECK: False}, id="bridge-check-not-passed"),
]


@pytest.mark.parametrize("gates", GATES_NOT_PASSED)
def test_stage_2b_refuses_to_start_without_both_gates_passed(gates, run_stage):
    with pytest.raises(GateError):
        run_stage(gates=gates)


@pytest.mark.parametrize("gates", GATES_NOT_PASSED)
def test_refused_stage_2b_writes_no_row_and_sends_nothing(gates, run_stage, openrouter_stub, tmp_path):
    with pytest.raises(GateError):
        run_stage(gates=gates)
    assert ((tmp_path / "run" / ROWS_FILE).exists(), openrouter_stub.read_chat_requests()) == (False, [])
