"""The verify mode (.epf3/spec/p3-agent-card.md, requirement 43: "A verify mode reproduces the decision from the
recorded rows with no calls"; ticket criterion 7; main's documented contract in the surface bundle).

A run directory holds graded_rows.jsonl (one GradedRow JSON object per line), status.json (one RunStatus JSON object),
manifest.json (the verdict module's Manifest, the run manifest plus the spend cap) and cost_log.tsv (a CostLog).
main([run directory]) writes VERDICT.md there; main([run directory, "--verify"]) returns when VERDICT.md is what the
recorded rows give and raises SystemExit when it is not. The rows are a whole run's from tests/p3_agent/agent_rows.py,
in which the cheaper unresolved runner-up is chosen; tmp_path is the run directory.
"""

import pytest
from agent_rows import CHEAPER_2_PERCENT, IMPLICIT, SCREEN_MISSES, SPEND, VERDICT_STATUS, build_run_rows

from jsonrag_eval.spend import CostLog
from p3_agent.decision import DEEPSEEK, GEMMA
from p3_agent.verdict import ByokRow, ByokSpend, Manifest, main

RUNNER_UP_CHOSEN = {(DEEPSEEK, "runner-up", "w-guru"): (2, 0), (GEMMA, "runner-up", "w-guru"): (2, 0)}
CHEAPER_RUNNER_UP = {"runner-up": CHEAPER_2_PERCENT}
# implicit level with hybrid on DeepSeek, so it is no longer clearly worse there and not eliminated.
IMPLICIT_LEVEL_ON_DEEPSEEK = {**SCREEN_MISSES, IMPLICIT: (2, 12)}


def write_run(directory, rows):
    """Write the run's rows, status, manifest and cost log into the run directory as the run records them. A cost log
    that is already there is continued by CostLog, so it is written once."""
    lines = "".join(row.model_dump_json() + "\n" for row in rows)
    (directory / "graded_rows.jsonl").write_text(lines, encoding="utf-8")
    (directory / "status.json").write_text(VERDICT_STATUS.model_dump_json(), encoding="utf-8")
    manifest = Manifest(
        commit="a" * 40,
        schema_versions={},
        corpus_digest="b" * 64,
        model_revisions={},
        config="",
        cost_usd=SPEND.logged_usd,
        credit_before=SPEND.credit_before,
        credit_after=SPEND.credit_after,
        diagnostics={},
        status="complete",
        cap_usd=SPEND.cap_usd,
    )
    (directory / "manifest.json").write_text(manifest.model_dump_json(), encoding="utf-8")
    if not (directory / "cost_log.tsv").exists():
        CostLog(directory / "cost_log.tsv", SPEND.cap_usd).append(SPEND.logged_usd, False, DEEPSEEK, "Parasail")


def write_verdict_of_the_run(directory):
    """The recorded run in the directory, and the VERDICT.md main writes from it."""
    write_run(directory, build_run_rows(RUNNER_UP_CHOSEN, tokens=CHEAPER_RUNNER_UP))
    main([str(directory)])


def test_main_writes_the_verdict_into_the_run_directory(tmp_path):
    write_verdict_of_the_run(tmp_path)
    assert "Gate 2" in (tmp_path / "VERDICT.md").read_text(encoding="utf-8")


def test_verify_mode_reproduces_the_written_verdict_with_no_calls(tmp_path, no_hosted_endpoint):
    write_verdict_of_the_run(tmp_path)
    assert main([str(tmp_path), "--verify"]) is None


def test_verify_mode_fails_when_the_verdict_was_edited(tmp_path):
    write_verdict_of_the_run(tmp_path)
    verdict = tmp_path / "VERDICT.md"
    verdict.write_text(verdict.read_text(encoding="utf-8") + "\nA line added by hand.\n", encoding="utf-8")
    with pytest.raises(SystemExit) as failed:
        main([str(tmp_path), "--verify"])
    assert failed.value.code not in (0, None)


def test_verify_mode_fails_when_the_rows_give_another_decision(tmp_path):
    write_verdict_of_the_run(tmp_path)
    changed = build_run_rows(RUNNER_UP_CHOSEN, screen_misses=IMPLICIT_LEVEL_ON_DEEPSEEK, tokens=CHEAPER_RUNNER_UP)
    write_run(tmp_path, changed)
    with pytest.raises(SystemExit) as failed:
        main([str(tmp_path), "--verify"])
    assert failed.value.code not in (0, None)


def test_verdict_reports_the_spend_billed_to_the_users_own_key_from_the_run_directory(tmp_path):
    """byok_costs.json (a ByokSpend) beside the rows: the verdict reports what the run billed to the user's own key,
    and the verify mode reproduces it."""
    write_run(tmp_path, build_run_rows(RUNNER_UP_CHOSEN, tokens=CHEAPER_RUNNER_UP))
    rows = (
        ByokRow(stage="converge", label=IMPLICIT, task="t1", is_repeat=False, usd=0.25),
        ByokRow(stage="converge", label=IMPLICIT, task="t1", is_repeat=True, usd=0.125),
    )
    byok = ByokSpend(provider="Nebius", model=GEMMA, usd=0.375, source="Read from the key.", rows=rows)
    (tmp_path / "byok_costs.json").write_text(byok.model_dump_json(), encoding="utf-8")
    main([str(tmp_path)])
    verdict = (tmp_path / "VERDICT.md").read_text(encoding="utf-8")
    assert "USD 0.3750 billed there" in verdict
    assert "| converge | 0.3750 |" in verdict
    assert main([str(tmp_path), "--verify"]) is None
