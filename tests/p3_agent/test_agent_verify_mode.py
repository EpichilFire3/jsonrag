"""The verify mode (.epf3/spec/p3-agent-card.md, requirement 43: "A verify mode reproduces the decision from the
recorded rows with no calls"; ticket criterion 7; main's documented contract in the surface bundle).

A run directory holds graded_rows.jsonl (one GradedRow JSON object per line) and status.json (one RunStatus JSON
object). main([run directory]) writes VERDICT.md there; main([run directory, "--verify"]) exits 1 when VERDICT.md is not
what the recorded rows give. The rows are a whole run's from tests/p3_agent/agent_rows.py, in which the cheaper
unresolved runner-up is chosen; tmp_path is the run directory.
"""

from agent_rows import CHEAPER_2_PERCENT, IMPLICIT, SCREEN_MISSES, VERDICT_STATUS, build_run_rows

from p3_agent.decision import DEEPSEEK, GEMMA
from p3_agent.verdict import main

RUNNER_UP_CHOSEN = {(DEEPSEEK, "runner-up", "w-guru"): (2, 0), (GEMMA, "runner-up", "w-guru"): (2, 0)}
CHEAPER_RUNNER_UP = {"runner-up": CHEAPER_2_PERCENT}
# implicit level with hybrid on DeepSeek, so it is no longer clearly worse there and not eliminated.
IMPLICIT_LEVEL_ON_DEEPSEEK = {**SCREEN_MISSES, IMPLICIT: (2, 12)}


def write_run(directory, rows, status):
    """Write the run's rows and status into the run directory as the run records them."""
    (directory / "graded_rows.jsonl").write_text("".join(row.model_dump_json() + "\n" for row in rows), encoding="utf-8")
    (directory / "status.json").write_text(status.model_dump_json(), encoding="utf-8")


def write_verdict_of_the_run(directory):
    """The recorded run in the directory, and the VERDICT.md main writes from it."""
    write_run(directory, build_run_rows(RUNNER_UP_CHOSEN, tokens=CHEAPER_RUNNER_UP), VERDICT_STATUS)
    main([str(directory)])


def test_verify_mode_reproduces_the_written_verdict_with_no_calls(tmp_path, no_hosted_endpoint):
    write_verdict_of_the_run(tmp_path)
    assert main([str(tmp_path), "--verify"]) == 0


def test_verify_mode_exits_1_when_the_verdict_was_edited(tmp_path):
    write_verdict_of_the_run(tmp_path)
    verdict = tmp_path / "VERDICT.md"
    verdict.write_text(verdict.read_text(encoding="utf-8") + "\nA line added by hand.\n", encoding="utf-8")
    assert main([str(tmp_path), "--verify"]) == 1


def test_verify_mode_exits_1_when_the_rows_give_another_decision(tmp_path):
    write_verdict_of_the_run(tmp_path)
    changed = build_run_rows(RUNNER_UP_CHOSEN, screen_misses=IMPLICIT_LEVEL_ON_DEEPSEEK, tokens=CHEAPER_RUNNER_UP)
    write_run(tmp_path, changed, VERDICT_STATUS)
    assert main([str(tmp_path), "--verify"]) == 1
