"""The bridge check (the P2-assembly spec, requirement 37): phase 0's 40 tasks on phase 0's own stub-minified render
(its cycles-only inlining), through OpenRouter to Groq, graded by phase 0's grader. The run stops, and the user decides,
when validity differs from phase 0's first-sample rows on gpt-oss-20b by more than 3 points. Phase 0 sent the same
render to Groq directly, so a larger difference means the route changes what the model does, which would make P2's
measured rows incomparable with phase 0's.

The result is recorded when the check ends, whichever way it ends."""

from pathlib import Path

from jsonrag.contracts import Frozen
from jsonrag_eval.clients import ChatMessage
from p2_assembly.gates import BRIDGE_CHECK, Endpoint, GateRecord, GateStopped, send, write_gate_record
from p2_assembly.phase_0 import SMALL_MODEL, Phase0, hash_harness, read_first_sample

LIMIT_POINTS = 3


class BridgeRow(Frozen):
    task: str
    was_valid: bool  # phase 0's first sample
    is_valid: bool
    provider: str | None


class BridgeRecord(GateRecord):
    stop: str
    rows: list[BridgeRow]
    was_valid: int  # tasks phase 0's first sample passed
    is_valid: int  # tasks passed now; counts only the rows sent when the check stopped early
    limit_points: int
    harness: dict[str, str]  # sha256 of phase 0's grader, render and prompt files


def run_bridge_check(endpoint: Endpoint, phase_0: Phase0, directory: Path) -> BridgeRecord:
    """Sends the 40 tasks, records the result in `directory` and returns it; raises the GateStopped, after recording,
    when the check stops. A RunPaused pauses the run: it propagates with no record. Its replies are cached in a
    directory of its own."""
    first_sample = read_first_sample()
    client = endpoint.make_client(SMALL_MODEL, directory / "bridge_cache")
    rows: list[BridgeRow] = []
    tasks = phase_0.read_tasks()
    stopped: GateStopped | None = None
    try:
        for task in tasks:
            messages = (
                ChatMessage(role="system", content=phase_0.system),
                ChatMessage(role="user", content=phase_0.build_user_text(task)),
            )
            reply = send(client, SMALL_MODEL, messages)
            rows.append(
                BridgeRow(
                    task=task.id,
                    was_valid=first_sample[task.id],
                    is_valid=phase_0.is_valid(task, reply.content),
                    provider=reply.provider,
                )
            )
    except GateStopped as caught:
        stopped = caught
    was = sum(row.was_valid for row in rows)
    now = sum(row.is_valid for row in rows)
    # Integer counts: a difference of more than 3 points over n tasks is more than 3n/100 tasks.
    if not stopped and abs(now - was) * 100 > LIMIT_POINTS * len(tasks):
        stopped = GateStopped(
            f"validity is {now}/{len(tasks)} through OpenRouter and {was}/{len(tasks)} in phase 0's first sample, "
            f"more than {LIMIT_POINTS} points apart"
        )
    record = BridgeRecord(
        has_passed=stopped is None,
        stop=str(stopped or ""),
        rows=rows,
        was_valid=was,
        is_valid=now,
        limit_points=LIMIT_POINTS,
        harness=hash_harness(),
    )
    write_gate_record(record, directory / BRIDGE_CHECK)
    if stopped:
        raise stopped
    return record
