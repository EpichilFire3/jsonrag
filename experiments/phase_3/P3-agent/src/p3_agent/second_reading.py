"""Addendum 11's second reading of the P3 run, offline and free: every recorded final reply read by a repair parser and
graded with two grader fixes, so a failure can be told apart as syntactic (the reply's JSON), a grader artefact or
semantic (the plan). The recorded grades and the pre-registered decision stay as they are; this reading decides only
the second half of the dual verdict, for a deployment that reads replies through such a parser.

The repair parser (`read_reply`), tried in order, the first that gives a JSON object winning:

  as sent          phase 0's own parse (the whole reply one JSON object, one surrounding fence stripped);
  extracted        the text from the reply's first "{" to its last "}", or the first complete JSON object in the reply
                   that holds "requests";
  closed           that text with the brackets it leaves open closed at its end (P2's `append_closers`);
  closer inserted  that text with each missing closer inserted before the closer that does not match it, and any
                   bracket still open closed at the end, strings respected;
  quoted           that text with each bare placeholder written as a JSON value (BOOK_PRICE, <new-vcores>,
                   {repo_id}) quoted, then as it is, closed or with closers inserted.

The text starts at the reply's first "{" that opens a JSON object (a "{" followed by a quote or "}"), so a brace in the
prose before the plan ("GET /render/{renderId}") is not taken for it.

A reply with no JSON object in it is prose only (a refusal, a question back, an explanation: a plan not given, so a
semantic failure); one that has an object none of the readings parses is unparseable (a syntactic failure); a task with
no final reply has no plan. Nothing else is repaired.

The grader fixes (`FixedPlanGrader`), both found by the 20-row by-eye check after the run, so both are post hoc:

  query-string gold  a gold path that carries a query string (Flickr's "/rest?method=flickr.x") is aimed at by a
                     request to the bare path whose query holds the same pairs; the request is graded under the gold
                     path;
  placeholders       a parameter value that is a placeholder (a bracketed name: <x>, {x}, {{x}}, ${x}; a YOUR_ prefix;
                     the parameter's own name written as its value) stands for a value the task does not give: it is
                     replaced by the value phase 0's selftest builds for that parameter, which phase 0 accepts, or
                     dropped when the selftest builds none. Presence is still checked; bodies are not touched.

Phase 0's grader itself is unchanged. `python -m p3_agent.second_reading <results>` writes second_reading.jsonl in the
run directory over the run's rows and the hybrid converge follow-up's (results_hybrid_converge/ beside it) (`follow_up`); `--verify` regrades and checks the
file is what the rows give."""

import argparse
import json
import random
import re
from collections.abc import Iterable, Mapping, Sequence
from functools import cache
from pathlib import Path
from typing import Literal
from urllib.parse import parse_qsl

from jsonrag.contracts import Frozen
from jsonrag_eval.queries import Query, Workload
from p2_assembly.grading import append_closers
from p2_assembly.phase_0 import Phase0, Phase0Task
from p3_agent.decision import (
    Decision,
    GradedRow,
    RunStatus,
    decide_converge,
    decide_screen,
)
from p3_agent.plan_grading import PRIMARY_LIMIT, AgentOutcome, Plan, PlanGrade, PlanGrader, PlanRequest

SECOND_READING = "second_reading.jsonl"
HYBRID_CONVERGE = "results_hybrid_converge"  # the follow-up's run directory, beside the results directory
RERUNS = "results_reruns"  # the diagnostic re-runs' directory, beside the results directory; never decides

Reading = Literal[
    "as sent", "extracted", "closed", "closer inserted", "quoted", "unparseable", "prose only", "no reply"
]
Source = Literal["run", "hybrid converge"]
PARAM_GROUPS = ("path_params", "query", "headers", "cookies")
PAIRS = {"{": "}", "[": "]"}
DECODER = json.JSONDecoder()
JSON_START = re.compile(r'\{\s*["}]')
# A bare placeholder in a value position (after ":", "[" or ","), up to the next ",", "}" or "]".
BARE = re.compile(r'([:\[,]\s*)(<[^<>"\n]+>|\{[A-Za-z_][\w.\-]*\}|[A-Za-z_][\w.\-]*)(?=\s*[,}\]])')
PLACEHOLDER = re.compile(r"<[^<>]+>|\{\{?\s*[\w.\- ]+\s*\}?\}|\$\{[^{}]+\}|(?i:your)[_\- ][\w\-]+")


def _object(text: str) -> bool:
    try:
        return isinstance(json.loads(text), dict)
    except (ValueError, RecursionError):
        return False


def insert_closers(text: str) -> str:
    """`text` from its first bracket to where that bracket closes, each missing closer inserted before a closer that does
    not match the open bracket, and what is still open closed at the end; strings are respected."""
    out: list[str] = []
    stack: list[str] = []
    in_string = escaped = False
    for ch in text:
        if in_string:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch in PAIRS:
            stack.append(PAIRS[ch])
        elif ch in "}]":
            while stack and stack[-1] != ch:
                out.append(stack.pop())
            if not stack:
                break  # a closer with nothing open: the object ended
            stack.pop()
        out.append(ch)
        if not stack and ch in "}]":
            break
    return "".join(out) + "".join(reversed(stack))


def quote_bare(text: str) -> str:
    """`text` with each bare placeholder in a value position quoted; strings are left as they are."""
    out, start, in_string, escaped = [], 0, False, False
    pieces: list[tuple[bool, str]] = []  # (inside a string, text)
    for i, ch in enumerate(text):
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                pieces.append((True, text[start : i + 1]))
                start, in_string = i + 1, False
        elif ch == '"':
            pieces.append((False, text[start:i]))
            start, in_string = i, True
    pieces.append((in_string, text[start:]))

    def quote(match: re.Match[str]) -> str:
        token = match.group(2)
        return match.group(0) if token in ("true", "false", "null") else match.group(1) + json.dumps(token)

    for is_string, piece in pieces:
        out.append(piece if is_string else BARE.sub(quote, piece))
    return "".join(out)


def read_reply(phase_0: Phase0, reply: str | None) -> tuple[str | None, Reading]:
    """The text the repair parser reads from a final reply, and how it read it (see the module's docstring)."""
    if reply is None:
        return None, "no reply"
    if phase_0.parse(reply) is not None:
        return reply, "as sent"
    starts = [match.start() for match in JSON_START.finditer(reply)]
    if not starts:
        return reply, "prose only"
    end = reply.rfind("}")
    text = reply[starts[0] : end + 1] if end > starts[0] else reply[starts[0] :]
    if _object(text):
        return text, "extracted"
    for start in starts:
        try:
            value, _ = DECODER.raw_decode(reply[start:])
        except (ValueError, RecursionError):
            continue
        if isinstance(value, dict) and "requests" in value:
            return json.dumps(value), "extracted"
    if _object(closed := append_closers(text)):
        return closed, "closed"
    if _object(inserted := insert_closers(text)):
        return inserted, "closer inserted"
    quoted = quote_bare(text)
    for candidate in (quoted, append_closers(quoted), insert_closers(quoted)):
        if _object(candidate):
            return candidate, "quoted"
    return reply, "unparseable"


def is_placeholder(value: object, name: str) -> bool:
    if not isinstance(value, str):
        return False
    text = value.strip()

    def bare(s: str) -> str:
        return re.sub(r"[^a-z0-9]", "", s.lower())

    return bool(PLACEHOLDER.fullmatch(text)) or (bare(text) != "" and bare(text) == bare(name))


class RepairedPlanGrader(PlanGrader):
    """Phase 0's grader on the plan the repair parser reads; the grader is not fixed."""

    def read_plan(self, reply: str | None) -> Plan | None:
        text, _ = read_reply(self.phase_0, reply)
        return super().read_plan(text)


class FixedPlanGrader(RepairedPlanGrader):
    """The repair parser and the two grader fixes: the second reading's grader."""

    def __init__(
        self, phase_0: Phase0, queries: Mapping[str, Query], harnesses: Mapping[Workload, Phase0] | None = None
    ) -> None:
        super().__init__(phase_0, queries, harnesses)
        self.substituted = 0  # placeholder values replaced or dropped, over every request graded
        self.requeried = 0  # requests matched to a query-string gold path

    @cache  # noqa: B019 - one grader per regrade; the selftest's request for one gold operation never changes
    def selftest_request(self, task: str, method: str, path: str) -> Mapping[str, object]:
        """Phase 0's synthetic valid request for the gold operation, its random draws seeded by the operation."""
        query = self.queries[task]
        state = random.getstate()
        random.seed(f"{task}|{method}|{path}")
        try:
            return self.harnesses[query.workload].build_gold_request(Phase0Task(task, query.doc, (method, path), ""))
        finally:
            random.setstate(state)

    def target(self, query: Query, request: PlanRequest) -> PlanRequest:
        ops = {(op.method, op.path) for gold in query.gold for op in gold.operations}
        method = request.method.upper()
        if (method, request.path) not in ops:
            asked = request.params.get("query")
            for gold_method, gold_path in sorted(ops):
                base, _, string = gold_path.partition("?")
                if not string or gold_method != method or request.path != base or not isinstance(asked, dict):
                    continue
                if all(str(asked.get(key)) == value for key, value in parse_qsl(string)):
                    request = request.model_copy(update={"path": gold_path})
                    self.requeried += 1
                    break
        if (method, request.path) not in ops:
            return request
        built = self.selftest_request(query.id, method, request.path)
        params: dict[str, object] = {}
        for group, values in request.params.items():
            if group not in PARAM_GROUPS or not isinstance(values, dict):
                params[group] = values
                continue
            stand_ins = built.get(group) or {}
            kept: dict[str, object] = {}
            for name, value in values.items():
                if not is_placeholder(value, name):
                    kept[name] = value
                    continue
                self.substituted += 1
                if isinstance(stand_ins, dict) and name in stand_ins:
                    kept[name] = stand_ins[name]
            params[group] = kept
        return request.model_copy(update={"params": params})


class SecondRow(Frozen):
    """One row's second reading. `is_strict` is its recorded primary success, `is_repaired` its primary success with the
    repair parser and phase 0's grader, and `grade` its grade with the repair parser and the grader fixes."""

    source: Source
    stage: str
    label: str
    model: str
    task: str
    is_repeat: bool
    reading: Reading
    is_strict: bool
    is_repaired: bool
    grade: PlanGrade

    @property
    def key(self) -> tuple[str, str, str, str, str, bool]:
        return (self.source, self.stage, self.label, self.model, self.task, self.is_repeat)


def regrade(
    rows: Iterable[tuple[Source, GradedRow]], repaired: RepairedPlanGrader, fixed: FixedPlanGrader
) -> list[SecondRow]:
    out = []
    for source, row in rows:
        agent = row.agent
        outcome = AgentOutcome(agent.cell, agent.model, agent.task, len(agent.calls), agent.plan)
        out.append(
            SecondRow(
                source=source,
                stage=row.stage,
                label=row.label,
                model=agent.model,
                task=agent.task,
                is_repeat=row.is_repeat,
                reading=read_reply(fixed.phase_0, agent.plan)[1],
                is_strict=row.is_primary,
                is_repaired=repaired.grade(outcome).succeeds_at(PRIMARY_LIMIT),
                grade=fixed.grade(outcome),
            )
        )
    return out


def second_rows(rows: Sequence[GradedRow], seconds: Sequence[SecondRow], source: Source) -> list[GradedRow]:
    """`rows` with each grade replaced by its second reading's."""
    by_key = {second.key: second.grade for second in seconds if second.source == source}
    return [
        row.model_copy(
            update={"grade": by_key[(source, row.stage, row.label, row.agent.model, row.agent.task, row.is_repeat)]}
        )
        for row in rows
    ]


def decide_second(rows: Sequence[GradedRow], status: RunStatus) -> Decision:
    """The pre-registered rules on the second reading's rows (the run's and the hybrid converge follow-up's): the screen
    rule unchanged; the converge rule over the second reading's lead and runner-up when converge ran both, with no
    minified challenger (the minified question is the first reading's: Addendum 11)."""
    if status.state != "complete":
        return Decision(status.state, f"the run is {status.state}: {status.reason or 'no reason recorded'}")
    screen = decide_screen(rows)
    ran = {row.label for row in rows if row.stage == "converge" and not row.is_repeat}
    missing = [cell for cell in (screen.lead, screen.runner_up) if cell and cell not in ran]
    if missing:
        return Decision("complete", screen=screen, converge_note=f"converge did not run {', '.join(missing)}")
    return Decision("complete", screen=screen, converge=decide_converge(rows, screen, with_minified=False))


def read_rows(path: Path) -> list[GradedRow]:
    if not path.exists():
        return []
    return [GradedRow.model_validate_json(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def read_second(run: Path) -> list[SecondRow]:
    path = run / SECOND_READING
    if not path.exists():
        return []
    return [SecondRow.model_validate_json(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def build(run: Path) -> tuple[str, str]:
    """The second reading's file over the run in `run` and its hybrid converge follow-up, and a summary line."""
    from p1_retrieval.run import CORPUS, find_main_checkout
    from p3_agent.plan_grading import load_harnesses
    from p3_agent.task_sets import load_set, read_task_sets
    from p3_agent.verdict import ROWS

    corpus = find_main_checkout() / CORPUS
    task_sets = read_task_sets()
    queries = {query.id: query for name in task_sets["sets"] for query in load_set(task_sets, name, corpus)}
    harnesses = load_harnesses(corpus)
    repaired = RepairedPlanGrader(harnesses["w-guru"], queries, harnesses)
    fixed = FixedPlanGrader(harnesses["w-guru"], queries, harnesses)
    sources: list[tuple[Source, GradedRow]] = [
        *(("run", row) for row in read_rows(run / ROWS)),
        *(("hybrid converge", row) for row in read_rows(run.parent / HYBRID_CONVERGE / ROWS)),
    ]
    seconds = regrade(sources, repaired, fixed)
    text = "".join(second.model_dump_json() + "\n" for second in seconds)
    summary = (
        f"{len(seconds)} rows; {fixed.requeried} requests matched to a query-string gold path, "
        f"{fixed.substituted} placeholder values replaced or dropped"
    )
    return text, summary


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="python -m p3_agent.second_reading", description="The P3 run's second reading (Addendum 11)."
    )
    parser.add_argument("run", type=Path, help="the run directory (results/)")
    parser.add_argument("--verify", action="store_true", help=f"check that {SECOND_READING} is what the rows give")
    arguments = parser.parse_args(argv)
    text, summary = build(arguments.run)
    path = arguments.run / SECOND_READING
    if arguments.verify:
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            raise SystemExit(f"{SECOND_READING} is not what the recorded rows give")
        print(f"second reading reproduced: {summary}")
        return
    path.write_text(text, encoding="utf-8")
    print(f"wrote {path}: {summary}")


if __name__ == "__main__":
    main()
