"""What the stage 2b run tests share (.spec/p2-assembly-card.md, Behaviour 17 and 19, Failure 40, Addendum requirements
39, 45, 46, 52, 53, 64, 70 and 71).

A measured run starts only in a directory that holds a passed dry run and a passed bridge check (requirements 36 and 37).
Each gate writes its record as a file in the directory it is given, dry_run.json or bridge_check.json, and the measured
run reads only whether each passed (gates.require_gates), so write_gate_records writes a plain GateRecord per file named.
The stage writes its rows to measured_rows.jsonl and its status to run_status.json in the same directory.

read_zero_seconds is a clock that never moves, so neither the ceiling nor the stall rule can stop a run that does not
mean to test them. discard_line takes the stage's progress lines and keeps none.

The gate module is imported when first used, so a gate module that fails to import fails only the tests that write
records.
"""

ROWS_FILE = "measured_rows.jsonl"
STATUS_FILE = "run_status.json"
DRY_RUN_FILE = "dry_run.json"
BRIDGE_CHECK_FILE = "bridge_check.json"
PASSED_GATES = {DRY_RUN_FILE: True, BRIDGE_CHECK_FILE: True}
# Requirement 40: no progress for 10 minutes counts as stalled.
STALL_SECONDS = 600.0


def write_gate_records(directory, gates):
    """Write a gate record for each gate file named in gates, passed or not as given; a gate not named has none."""
    from p2_assembly.gates import GateRecord, write_gate_record

    for name, has_passed in gates.items():
        write_gate_record(GateRecord(has_passed=has_passed), directory / name)


def read_zero_seconds():
    """A clock that reads 0 seconds whenever it is read."""
    return 0.0


def discard_line(line):
    """Take one progress line and keep none."""
    return None
