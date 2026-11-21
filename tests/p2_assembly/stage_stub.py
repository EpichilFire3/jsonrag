"""What the stage 2b run tests share (.spec/p2-assembly-card.md, Behaviour 17 and 19, Failure 40, Addendum requirements
39, 45, 46, 52, 53, 64, 70 and 71).

A measured run starts only in a directory that holds a passed dry run and a passed bridge check (requirements 36 and 37).
Each gate writes its record as a file in the directory it is given, named gates.DRY_RUN or gates.BRIDGE_CHECK, and the
measured run reads only whether each passed (gates.require_gates), so write_gate_records writes a plain GateRecord per
file named. The stage writes its rows to measured_rows.jsonl and its status to run_status.json in the same directory.

A pinned model the stub answers with NOT_FOUND_BODY at status 404 fails its call at once (requirement 53); one it answers
with TRANSIENT_BODY at status 503 is retried until its 8 attempts are used, which pauses the run (requirement 39).

count_repeated_bodies counts, per model, the request bodies the stub received more than once: per model each distinct
text reaches the provider once (requirement 70) except each task's anchor, sent once for the anchor and once, identical,
for its repeat (requirement 52).

STANDING_USAGE is the usage the provider stub's standing answer reports for each pinned model, 12 prompt tokens, 3
output tokens and no cost, as a row of a reply records it; the run tests read it back from the rows the stage writes and
the grading tests build their rows with it.

JumpingClock is the clock of the ceiling and stall tests: it reads 0 seconds until the stub has received a given number of
chat requests and a fixed later time from then on, so a test moves time by what the stage has sent, not by waiting.
"""

import json
from collections import Counter

from jsonrag_eval.pinned import Usage
from p2_assembly.gates import BRIDGE_CHECK, DRY_RUN, GateRecord, write_gate_record

ROWS_FILE = "measured_rows.jsonl"
STATUS_FILE = "run_status.json"
PASSED_GATES = {DRY_RUN: True, BRIDGE_CHECK: True}
STANDING_USAGE = Usage(prompt_tokens=12, output_tokens=3, reasoning_tokens=None, cost=0.0)
# Requirement 40: no progress for 10 minutes counts as stalled.
STALL_SECONDS = 600.0
NOT_FOUND_BODY = '{"error": {"message": "Model not found", "code": 404}}'
TRANSIENT_BODY = '{"error": {"message": "Provider returned error", "code": 503}}'


class JumpingClock:
    """Reads 0 seconds until the stub has received `after` chat requests, then `late` seconds."""

    def __init__(self, stub, after: int, late: float) -> None:
        self.stub = stub
        self.after = after
        self.late = late

    def __call__(self) -> float:
        return self.late if len(self.stub.read_chat_requests()) >= self.after else 0.0


def write_gate_records(directory, gates):
    """Write a gate record for each gate file named in gates, passed or not as given; a gate not named has none."""
    for name, has_passed in gates.items():
        write_gate_record(GateRecord(has_passed=has_passed), directory / name)


def count_repeated_bodies(stub, models):
    """Per model given, how many times each request body that reached the stub more than once was sent, sorted."""
    sent = Counter((body["model"], json.dumps(body, sort_keys=True)) for body in stub.read_chat_requests())
    return {
        model: sorted(count for (sent_model, _), count in sent.items() if sent_model == model and count > 1)
        for model in models
    }
