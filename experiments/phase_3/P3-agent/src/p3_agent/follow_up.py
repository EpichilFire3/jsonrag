"""Addendum 11's follow-ups of the P3 run, each a run of its own in a directory beside results/, so no file of the run
changes and no call of the run is paid for again:

    python -m p3_agent.follow_up hybrid-converge [--cap USD]
        hybrid, unquoted, on converge's 200 tasks on the three converge models, in results_hybrid_converge/. Its rows
        are converge rows labelled hybrid; the second reading (`second_reading`) decides with them, the first never.
    python -m p3_agent.follow_up reruns [--cap USD]
        the diagnostic re-runs, in results_reruns/, deciding nothing and counted nowhere: R1 the screen replies that
        stopped at max_tokens, their task replayed from the run's own replies and the cut reply sent again at 16,384
        tokens; R2 the screen tasks whose tool call the provider rejected, replayed the same way and the rejected call
        sent again unchanged; R3 the posterity rows its wall clock cut, run as posterity runs them.

Each goes through the run's machinery (`P3Run`): the free run-start checks before any paid call, its own cost log under
its own cap, the run's stage limits (never under 10 minutes) and pauses, and a resume that answers every call already
made from its own response cache. There is no preflight: the follow-ups send what the run's preflight already bounded.
R1 and R2 replay from a response cache seeded with the run's replies (results/response_cache.jsonl.gz); every seeded reply
is removed again after the re-runs, so the directory keeps only what they paid for, packed as response_cache.jsonl.gz (P2's name)."""

import argparse
import gzip
import json
from collections.abc import Callable, Collection, Sequence
from pathlib import Path

from jsonrag.run_start import RunStartFailed, check_run_start
from jsonrag.stage_limits import RunPaused, StageLimits, wall_clock_limit
from jsonrag_eval import pinned
from jsonrag_eval.clients import ChatMessage, ToolSpec
from jsonrag_eval.pinned import Completion
from jsonrag_eval.spend import CostLog, SpendCapReached
from p2_assembly.recorded_run import read_last_paid_at, wait_for_settlement
from p3_agent import decision
from p3_agent.agent_task import AgentModel, AgentRow
from p3_agent.decision import GEMMA
from p3_agent.recorded_run import P3_PINS
from p3_agent.run import CAP_USD, CONVERGE_MODELS, Arm, P3Run, Pieces, Progress, Slot, Step, cap_in_force, load_rows
from p3_agent.second_reading import HYBRID_CONVERGE, RERUNS
from p3_agent.task_sets import TaskSets, read_task_sets
from p3_agent.verdict import COST_LOG, MANIFEST, ROWS, STATUS, Manifest

HYBRID_CAP_USD = 1.00  # S2 projected at about USD 0.37 of OpenRouter credit (Addendum 11)
RERUNS_CAP_USD = 0.04  # inside the diagnostics budget of USD 0.05 (Addendum 11)
RERUN_MAX_TOKENS = 16_384  # R1: four times the agent loop's 4,096
MIN_STEP_SECONDS = 600.0
PACK = "response_cache.jsonl.gz"
# Addendum 11: OpenRouter lists Crusoe's gemma endpoint with its quantization unknown since 2026-11-30 (bf16 before); the
# user ruled it fine, so the follow-ups pin gemma to Crusoe with no quantization filter, no fallbacks as before.
FOLLOW_UP_PINS = {**P3_PINS, GEMMA: P3_PINS[GEMMA].model_copy(update={"quantization": None})}


def screen_arm(row: decision.GradedRow) -> Arm:
    """The arm a screen row was made under, so its replay reads the run's cached replies under the same tag."""
    return Arm(stage="screen", name=row.grade.cell, cell=row.grade.cell)


class SendCutAgain:
    """R1: a reply that stopped at max_tokens is sent again with max_tokens at RERUN_MAX_TOKENS, the request otherwise
    the same; the cached cut reply proves the request is the run's own."""

    def __init__(self, inner: AgentModel) -> None:
        self.inner = inner
        self.resent = 0

    def call(self, messages: Sequence[ChatMessage], tag: str = "", tools: Sequence[ToolSpec] = ()) -> Completion:
        reply = self.inner.call(messages, tag, tools)
        if reply.finish_reason != "length":
            return reply
        before = pinned.AGENT_SETTINGS["max_tokens"]
        pinned.AGENT_SETTINGS["max_tokens"] = RERUN_MAX_TOKENS  # the client sends this dict (P2's rerun did the same)
        try:
            self.resent += 1
            return self.inner.call(messages, tag, tools)
        finally:
            pinned.AGENT_SETTINGS["max_tokens"] = before


class FollowUp(P3Run):
    """One follow-up: the slots of one step, priced from the run's screen rows, then the balance settled and the run
    marked complete. No verdict is written: the run's verdict reads the follow-up."""

    def __init__(
        self,
        directory: Path,
        task_sets: TaskSets,
        pieces: Pieces,
        cap: float,
        step: Step,
        slots: Callable[[P3Run], Sequence[Slot]],
        priced_by: Sequence[decision.GradedRow],
        cost_log: CostLog,
        wrap: Callable[[str, AgentModel], AgentModel] | None = None,
        report: Callable[[str], None] = print,
    ) -> None:
        super().__init__(directory, task_sets, pieces, cap, report=report, cost_log=cost_log, may_move_commit=True)
        self.follow_step: Step = step
        self.follow_slots = list(slots(self))
        self.priced_by = priced_by
        if wrap is not None:
            self.models = {model: wrap(model, client) for model, client in self.models.items()}

    def slots(self, step: Step) -> list[Slot]:
        return self.follow_slots

    def screen_rows(self, cells: Collection[str]) -> list[AgentRow]:
        return [row.agent for row in self.priced_by if row.stage == "screen" and row.agent.cell in cells]

    def gate(self, spend: float, step_seconds: float) -> StageLimits:
        limits = super().gate(spend, step_seconds)
        if limits.limit_seconds < wall_clock_limit(MIN_STEP_SECONDS):
            return StageLimits(wall_clock_limit(MIN_STEP_SECONDS), clock=self.clock)
        return limits

    def run(self) -> decision.RunStatus:
        try:
            self.start()
            if self.follow_step not in self.progress.finished:
                self.step = self.follow_step
                if not self.is_checked:
                    check_run_start(
                        self.pieces.verify_corpus,
                        self.pieces.read_balance,
                        self.remaining_cap,
                        self.pieces.check_drift,
                    )
                    self.is_checked = True
                # A model whose pin OpenRouter does not list goes last, and the follow-up pauses before its slots.
                listed = [slot for slot in self.follow_slots if slot.model in self.pieces.prices]
                unlisted = sorted({slot.model for slot in self.follow_slots} - set(self.pieces.prices))
                projected = self.project(listed)
                self.run_slots(listed, self.gate(projected.cost, projected.seconds))
                if unlisted:
                    detail = f"{', '.join(unlisted)}: no endpoint listed at the pin; resumes when it is listed"
                    raise RunPaused("provider", self.step, detail)
                self.save_progress(Progress(finished=(*self.progress.finished, self.follow_step)))
            self.step = "verdict"
            settled = wait_for_settlement(
                self.pieces.read_balance, read_last_paid_at(self.cost_log.path), sleep=self.sleep
            )
            self.manifest = self.manifest.model_copy(update={"credit_after": settled.balance})
            self.save_manifest("complete")
            status = decision.RunStatus(state="complete", commit=self.manifest.commit)
            (self.directory / STATUS).write_text(status.model_dump_json(indent=1) + "\n")
            return status
        except (RunPaused, SpendCapReached) as stop:
            return self.pause(stop)


def hybrid_slots(run: P3Run) -> list[Slot]:
    arm = Arm(stage="converge", name="hybrid", cell="hybrid")
    return run.cross([arm], CONVERGE_MODELS, run.tasks["sets"]["converge"])


def rerun_slots(rows: Sequence[decision.GradedRow]) -> Callable[[P3Run], list[Slot]]:
    """R1 and R2's rows (screen rows cut at max_tokens or with a rejected tool call), then R3's posterity slots that
    have no row in the run."""
    by_task = {task["id"]: task for name in ("screen", "converge") for task in read_task_sets()["sets"][name]}

    def slots(run: P3Run) -> list[Slot]:
        chosen = [row for row in rows if row.stage == "screen" and (row.agent.is_rejected or is_cut(row))]
        done = {(row.stage, row.label, row.grade.model, row.grade.task, row.is_repeat) for row in rows}
        posterity = [slot for slot in run.posterity_slots("implicit") if tuple(slot.key) not in done]
        return [*(Slot(screen_arm(row), row.agent.model, by_task[row.grade.task]) for row in chosen), *posterity]

    return slots


CUT: set[tuple[str, str, str]] = set()  # (cell, model, task) of the screen rows whose final reply stopped at max_tokens


def is_cut(row: decision.GradedRow) -> bool:
    return (row.grade.cell, row.agent.model, row.grade.task) in CUT


def find_cut(results: Path, rows: Sequence[decision.GradedRow]) -> set[tuple[str, str, str]]:
    """The run's rows whose final reply is a cached reply that stopped at max_tokens (finish reason length)."""
    with gzip.open(results / PACK, "rt", encoding="utf-8") as pack:
        cut = {
            reply["content"]
            for line in pack
            if (reply := json.loads(line)["reply"]).get("finish_reason") == "length" and not reply.get("tool_calls")
        }
    return {(row.grade.cell, row.agent.model, row.grade.task) for row in rows if row.agent.plan in cut}


def run_reply_ids(results: Path) -> set[str]:
    with gzip.open(results / PACK, "rt", encoding="utf-8") as pack:
        return {json.loads(line)["id"] for line in pack}


def seed_cache(results: Path, responses: Path) -> None:
    """Writes the run's replies into the follow-up's response cache, where a resume finds them again."""
    responses.mkdir(parents=True, exist_ok=True)
    with gzip.open(results / PACK, "rt", encoding="utf-8") as pack:
        for line in pack:
            entry = json.loads(line)
            path = responses / f"{entry['id']}.json"
            if not path.exists():
                path.write_text(json.dumps(entry["reply"]), encoding="utf-8")


def unseed_and_pack(results: Path, responses: Path) -> int:
    """Removes every reply that is the run's (seeded, or a turn the run had already paid for), then packs what the
    follow-up paid for."""
    for name in run_reply_ids(results):
        (responses / f"{name}.json").unlink(missing_ok=True)
    return pack_cache(responses)


def pack_cache(responses: Path) -> int:
    files = sorted(responses.glob("*.json"))
    pack = responses.parent / PACK
    with gzip.open(pack, "wt", encoding="utf-8") as out:
        for path in files:
            out.write(json.dumps({"id": path.stem, "reply": json.loads(path.read_text(encoding="utf-8"))}) + "\n")
    with gzip.open(pack, "rt", encoding="utf-8") as back:
        read = {entry["id"]: entry["reply"] for entry in map(json.loads, back)}
    for path in files:
        if read[path.stem] != json.loads(path.read_text(encoding="utf-8")):
            raise SystemExit(f"{pack} does not read back {path.name}; nothing removed")
    for path in files:
        path.unlink()
    responses.rmdir()
    return len(files)


def main(argv: Sequence[str] | None = None) -> None:
    from p1_retrieval.run import CORPUS, find_main_checkout, read_key
    from p3_agent.recorded_run import KEY_NAME, KEYS, RESULTS, build_pieces, verify_corpus_script

    parser = argparse.ArgumentParser(prog="python -m p3_agent.follow_up", description="Addendum 11's follow-ups.")
    parser.add_argument("which", choices=("hybrid-converge", "reruns"))
    parser.add_argument("--cap", type=float, default=None, help="the follow-up's cap (default: its own)")
    arguments = parser.parse_args(argv)
    is_hybrid = arguments.which == "hybrid-converge"
    directory = RESULTS.parent / (HYBRID_CONVERGE if is_hybrid else RERUNS)
    run_rows = load_rows(RESULTS / ROWS)
    spent = Manifest.model_validate_json((RESULTS / MANIFEST).read_text()).cost_usd
    default = HYBRID_CAP_USD if is_hybrid else RERUNS_CAP_USD
    cap = (
        arguments.cap
        if arguments.cap is not None
        else cap_in_force(directory, None)
        if (directory / MANIFEST).exists()
        else default
    )
    if cap > CAP_USD - spent:
        raise SystemExit(f"USD {cap:.2f} is over what the card's USD {CAP_USD:.2f} cap leaves after the run")
    status_path = directory / STATUS
    if status_path.exists() and decision.RunStatus.model_validate_json(status_path.read_text()).state == "complete":
        raise SystemExit(f"{directory} is complete; nothing is rerun")
    task_sets = read_task_sets()
    corpus = find_main_checkout() / CORPUS
    directory.mkdir(parents=True, exist_ok=True)
    cost_log = CostLog(directory / COST_LOG, cap)
    pieces = build_pieces(
        RESULTS,
        task_sets,
        corpus,
        read_key(KEYS.expanduser(), KEY_NAME),
        cost_log,
        (),
        lambda: verify_corpus_script(find_main_checkout()),
        unlisted_ok=True,
        pins=FOLLOW_UP_PINS,
    )
    if is_hybrid:
        follow = FollowUp(directory, task_sets, pieces, cap, "converge", hybrid_slots, run_rows, cost_log)
    else:
        CUT.update(find_cut(RESULTS, run_rows))
        seed_cache(RESULTS, directory / "responses")
        follow = FollowUp(
            directory,
            task_sets,
            pieces,
            cap,
            "posterity",
            rerun_slots(run_rows),
            run_rows,
            cost_log,
            wrap=lambda model, client: SendCutAgain(client),
        )
        (directory / "slots.json").write_text(
            json.dumps([[*slot.key, slot.arm.tag or f"{slot.arm.name}:{slot.model}"] for slot in follow.follow_slots])
            + "\n"
        )
    try:
        status = follow.run()
    except RunStartFailed as refused:
        raise SystemExit(str(refused)) from refused
    if status.state != "complete":
        raise SystemExit(f"{status.state} at {status.stage}: {status.reason}")
    kept = pack_cache(directory / "responses") if is_hybrid else unseed_and_pack(RESULTS, directory / "responses")
    print(f"complete; commit {status.commit}; logged USD {cost_log.total:.4f}; {kept} replies packed in {PACK}")


if __name__ == "__main__":
    main()
