"""The gates' records come before any measured row (.spec/p2-assembly-card.md, Behaviour 36 and 37; ticket #65
criterion 5).

A finished dry run and bridge check record their results before any measured row exists, and a measured run calls
gates.require_gates before its first row: it raises GateError naming each gate whose record is missing, unreadable or
did not pass. The names are the gates module's DRY_RUN and BRIDGE_CHECK. With no gate run, both are named. With both
gates passed in one directory, against the provider stub standing in for OpenRouter on 127.0.0.1 (openrouter_stub), the
measured run may start. The hand plan and its inventory stand in for the committed plan's (the gates read neither's content), and phase 0's
harness holds the one task of the pets corpus, answered validly as its first sample was; the dry run's pinned endpoints are listed at no cost and its replies cost nothing, so its projection is far
below USD 3.00. Each gate's own checks are in tests/p2_assembly/test_dry_run.py and tests/p2_assembly/test_bridge_check.py; the stops
and the pause at one request are in tests/p2_assembly/test_gate_send_stops.py, and here is what either gate records on
them: a gate that stopped records that it did not pass and leaves the measured run refused, naming it; one that paused
(RunPaused) writes no record; one that passed alone leaves the other named.

Gate records are typed: gates.read_gate_record reads one as the model given and raises GateError on a
missing record, one that is not JSON, or one not shaped as the model; a record written with gates.write_gate_record
reads back as itself. A passed bridge check whose record is then overwritten with text that is not JSON, or with JSON
of another shape, leaves the measured run refused, the bridge check named. The record files are the files a gate wrote
directly in its directory (list_record_files); its reply cache is a subdirectory of its own.
"""

import re

import pytest
from gate_stub import GPT_OSS, REPLY_PROVIDER

from jsonrag_eval.pinned import RunPaused
from jsonrag_eval.spend import CostLog
from p2_assembly.bridge_check import BridgeRecord, run_bridge_check
from p2_assembly.dry_run import DryRunRecord, run_dry_run
from p2_assembly.gates import (
    BRIDGE_CHECK,
    DRY_RUN,
    GateError,
    GateRecord,
    GateStopped,
    read_gate_record,
    require_gates,
    write_gate_record,
)

HARD_CAP = 3.0
DATA_POLICY_REFUSAL = (
    '{"error": {"message": "No endpoints found matching your data policy (Paid model training). '
    'Configure: https://openrouter.ai/settings/privacy", "code": 404}}'
)
TRANSIENT_BODY = '{"error": {"message": "Provider returned error", "code": 503}}'
GATE_RECORDS = {DRY_RUN: DryRunRecord, BRIDGE_CHECK: BridgeRecord}


@pytest.fixture
def phase_0(hand_phase_0, monkeypatch):
    """Phase 0's harness over the pets corpus, whose one task phase 0's first sample passed."""
    monkeypatch.setattr("p2_assembly.bridge_check.read_first_sample", lambda: {"guru-0001": True})
    return hand_phase_0


@pytest.fixture
def build_bridge_contents(pets_bridge_replies):
    """The bridge check's answers: the one valid reply the pets task has, whatever count of valid replies is asked."""
    return lambda valid: pets_bridge_replies


@pytest.fixture
def run_gate(tmp_path, openrouter_stub, make_gate_endpoint, phase_0, build_bridge_contents, gate_inputs, model_counter):
    """Run one gate by name in the test's gate directory, over the stub, which answers every model validly. The
    function carries the gate directory as `directory`."""
    openrouter_stub.answer_model(GPT_OSS, provider=REPLY_PROVIDER[GPT_OSS], contents=build_bridge_contents(33))
    cost_log = CostLog(tmp_path / "costs.tsv", hard_cap=HARD_CAP)
    endpoint = make_gate_endpoint(openrouter_stub, cost_log)
    directory = tmp_path / "gates"
    directory.mkdir()

    def run(gate):
        if gate == DRY_RUN:
            return run_dry_run(endpoint, gate_inputs.plan, gate_inputs.inventory, model_counter, cost_log, directory)
        return run_bridge_check(endpoint, phase_0, directory)

    run.directory = directory
    return run


GATES = [
    pytest.param(DRY_RUN, id="dry-run"),
    pytest.param(BRIDGE_CHECK, id="bridge-check"),
]

RECORD_DEFECTS = [
    pytest.param("not json", id="unreadable-not-json"),
    pytest.param('{"passed": true}', id="malformed-the-old-passed-key"),
    pytest.param("[true]", id="malformed-an-array"),
]

PASSED_BRIDGE_FIELDS = {
    "has_passed": True,
    "stop": "",
    "rows": [
        {"task": "q-001", "was_valid": True, "is_valid": True, "provider": "Groq"},
        {"task": "q-002", "was_valid": False, "is_valid": True, "provider": None},
    ],
    "was_valid": 33,
    "is_valid": 34,
    "limit_points": 3,
    "harness": {"grade.py": "0" * 64},
}

# Each record is built in its test, from (the record's model, its fields), so a model that refuses the fields fails
# that case alone.
WRITTEN_RECORDS = [
    pytest.param(GateRecord, {"has_passed": True}, id="gate-record-passed"),
    pytest.param(GateRecord, {"has_passed": False}, id="gate-record-not-passed"),
    pytest.param(BridgeRecord, PASSED_BRIDGE_FIELDS, id="bridge-record-with-rows"),
]


@pytest.mark.parametrize("gate", GATES)
def test_measured_run_refuses_to_start_without_a_gate_record(gate, tmp_path):
    directory = tmp_path / "gates"
    directory.mkdir()
    with pytest.raises(GateError, match=re.escape(gate)):
        require_gates(directory)


@pytest.mark.usefixtures("refuse_off_loopback")
def test_measured_run_may_start_once_both_gates_have_passed(
    tmp_path, openrouter_stub, make_gate_endpoint, phase_0, build_bridge_contents, gate_inputs, model_counter
):
    openrouter_stub.answer_model(GPT_OSS, provider=REPLY_PROVIDER[GPT_OSS], contents=build_bridge_contents(33))
    cost_log = CostLog(tmp_path / "costs.tsv", hard_cap=HARD_CAP)
    endpoint = make_gate_endpoint(openrouter_stub, cost_log)
    directory = tmp_path / "gates"
    directory.mkdir()
    run_bridge_check(endpoint, phase_0, directory)
    run_dry_run(endpoint, gate_inputs.plan, gate_inputs.inventory, model_counter, cost_log, directory)
    assert require_gates(directory) is None


@pytest.mark.usefixtures("refuse_off_loopback")
@pytest.mark.parametrize("text", RECORD_DEFECTS)
def test_measured_run_refuses_to_start_on_an_unreadable_or_malformed_bridge_record(
    text, tmp_path, openrouter_stub, make_gate_endpoint, phase_0, build_bridge_contents, list_record_files
):
    openrouter_stub.answer_model(GPT_OSS, provider=REPLY_PROVIDER[GPT_OSS], contents=build_bridge_contents(33))
    endpoint = make_gate_endpoint(openrouter_stub, CostLog(tmp_path / "costs.tsv", hard_cap=HARD_CAP))
    directory = tmp_path / "gates"
    directory.mkdir()
    run_bridge_check(endpoint, phase_0, directory)
    for path in list_record_files(directory):
        path.write_text(text, encoding="utf-8")
    with pytest.raises(GateError, match=re.escape(BRIDGE_CHECK)):
        require_gates(directory)


@pytest.mark.parametrize("text", RECORD_DEFECTS)
def test_gate_record_that_is_unreadable_or_malformed_is_refused(text, tmp_path):
    path = tmp_path / "record.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(GateError):
        read_gate_record(GateRecord, path)


def test_missing_gate_record_is_refused(tmp_path):
    with pytest.raises(GateError):
        read_gate_record(GateRecord, tmp_path / "record.json")


def test_gate_record_shaped_as_another_gates_record_is_refused(tmp_path):
    path = tmp_path / "record.json"
    write_gate_record(GateRecord(has_passed=True), path)
    with pytest.raises(GateError):
        read_gate_record(BridgeRecord, path)


@pytest.mark.parametrize(("model", "fields"), WRITTEN_RECORDS)
def test_gate_record_reads_back_as_the_record_written(model, fields, tmp_path):
    record = model(**fields)
    path = tmp_path / "record.json"
    write_gate_record(record, path)
    assert read_gate_record(model, path) == record


@pytest.mark.usefixtures("refuse_off_loopback")
@pytest.mark.parametrize("gate", GATES)
def test_stopped_gate_records_that_it_did_not_pass_and_leaves_the_measured_run_refused(
    gate, openrouter_stub, run_gate, list_record_files
):
    for model in REPLY_PROVIDER:
        openrouter_stub.refuse_model(model, 404, DATA_POLICY_REFUSAL)
    with pytest.raises(GateStopped):
        run_gate(gate)
    records = [read_gate_record(GATE_RECORDS[gate], path) for path in list_record_files(run_gate.directory)]
    assert [record.has_passed for record in records] == [False]
    with pytest.raises(GateError, match=re.escape(gate)):
        require_gates(run_gate.directory)


@pytest.mark.usefixtures("refuse_off_loopback")
@pytest.mark.parametrize("gate", GATES)
def test_paused_gate_writes_no_record(gate, openrouter_stub, run_gate, list_record_files):
    for model in REPLY_PROVIDER:
        openrouter_stub.refuse_model(model, 503, TRANSIENT_BODY)
    with pytest.raises(RunPaused):
        run_gate(gate)
    assert list_record_files(run_gate.directory) == []


@pytest.mark.usefixtures("refuse_off_loopback")
@pytest.mark.parametrize(("passed", "missing"), [(DRY_RUN, BRIDGE_CHECK), (BRIDGE_CHECK, DRY_RUN)])
def test_measured_run_names_only_the_gate_that_has_not_run_when_the_other_passed(passed, missing, run_gate):
    run_gate(passed)
    with pytest.raises(GateError) as refused:
        require_gates(run_gate.directory)
    message = str(refused.value)
    assert (passed in message, missing in message) == (False, True)
