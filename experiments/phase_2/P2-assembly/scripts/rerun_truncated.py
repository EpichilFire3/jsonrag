"""Stage 2b's truncated replies again at max_tokens 4096 (the user's request of 2026-11-23, recorded as an addendum).

Reads the recorded run's rows in results/, takes every row whose reply stopped at max_tokens (finish reason length),
rebuilds its request exactly as the run did, and proves it is the run's own request: with max_tokens at the run's 1024
the body must find the run's cached reply in results/response_cache.jsonl.gz (the run's response cache, packed
one line per file, its id the cache key). Only when all of them do are they sent again,
the same body with max_tokens 4096, on the same pinned routes, cached and cost-logged in the output folder. Each new
reply is graded with the run's grader. Nothing in results/ is written.

Usage: uv run --frozen python experiments/phase_2/P2-assembly/scripts/rerun_truncated.py [--check]
(--check rebuilds and matches the requests and sends nothing)
"""

import gzip
import json
import sys
import tempfile
from pathlib import Path

from jsonrag_eval import pinned
from jsonrag_eval.clients import ChatMessage, ClientFactory
from jsonrag_eval.spend import CostLog
from p1_retrieval.run import CORPUS, find_main_checkout, read_key
from p2_assembly.dry_run import REPEAT_TAG
from p2_assembly.gates import Endpoint, send
from p2_assembly.grading import Grader, append_closers
from p2_assembly.phase_0 import load_phase_0
from p2_assembly.plan_2b import read_plan
from p2_assembly.prompts import TaskPrompts, render_task_texts
from p2_assembly.recorded_run import KEY_NAME, KEYS, PLAN
from p2_assembly.stage_2b import MeasuredRow

HERE = Path(__file__).resolve().parents[1]
RESULTS = HERE / "results"
OUT = HERE / "results_max_tokens_4096"
MAX_TOKENS = 4096
CAP_USD = 0.50  # this rerun's own cap; the run logged USD 1.035 of its USD 4.00


def body_for(client, messages: tuple[ChatMessage, ...]) -> dict:
    """The body ChatClient.call builds (eval/src/jsonrag_eval/clients.py), for the cache lookup."""
    body = {"model": client._model, "messages": [m.model_dump(mode="json") for m in messages]}
    body |= pinned.SETTINGS | {"reasoning": dict(client._pin.reasoning)}
    if client._routing.model_fields_set:
        body["provider"] = client._routing.model_dump(mode="json", exclude_none=True)
    return body


def main() -> None:
    rows = [
        MeasuredRow.model_validate_json(line) for line in (RESULTS / "measured_rows.jsonl").read_text().splitlines()
    ]
    truncated = [row for row in rows if row.finish_reason == "length"]
    corpus = find_main_checkout() / CORPUS
    plan = read_plan(PLAN)
    phase_0 = load_phase_0(corpus)
    tasks = {t.query_id: t for t in plan.request_tasks if t.query_id in {r.task for r in truncated}}
    assert len(tasks) == len({r.task for r in truncated}), "a truncated row is not a request task of the plan"
    cells = {cell.label: cell for cell in plan.cells}
    texts = render_task_texts(corpus, list(tasks.values()), plan.cells)
    prompts = TaskPrompts(corpus, phase_0)
    grader = Grader(phase_0, plan)

    out = Path(tempfile.mkdtemp()) if "--check" in sys.argv else OUT
    out.mkdir(exist_ok=True)
    endpoint = Endpoint(
        ClientFactory("w-guru", CostLog(out / "costs.tsv", CAP_USD)), read_key(KEYS.expanduser(), KEY_NAME)
    )
    clients = {model: endpoint.make_client(model, out / "response_cache") for model in {r.model for r in truncated}}
    with gzip.open(RESULTS / "response_cache.jsonl.gz", "rt", encoding="utf-8") as pack:
        run_replies = {line["id"]: line["reply"] for line in map(json.loads, pack)}
    keys = pinned.ResponseCache(Path(tempfile.mkdtemp()))  # only its key scheme is used

    planned = []
    for row in truncated:
        task = tasks[row.task]
        messages = prompts.build_messages(task, texts[task.doc, task.operation][cells[row.cell]])
        tag = REPEAT_TAG if row.is_repeat else ""
        original = run_replies.get(
            keys._path(clients[row.model]._url, body_for(clients[row.model], messages), tag).stem
        )
        assert original is not None and original["content"] == row.content, (
            f"not the run's request: {row.call} {row.model}"
        )
        planned.append((row, messages, tag))
    print(f"{len(planned)} truncated rows; every rebuilt request matches the run's cached one", flush=True)
    if "--check" in sys.argv:
        return

    pinned.SETTINGS["max_tokens"] = MAX_TOKENS
    records = []
    for n, (row, messages, tag) in enumerate(planned, 1):
        reply = send(clients[row.model], row.model, messages, tag)
        record = {
            "task": row.task,
            "cell": row.cell,
            "is_repeat": row.is_repeat,
            "model": row.model,
            "max_tokens": MAX_TOKENS,
            "provider": reply.provider,
            "finish_reason": reply.finish_reason,
            "output_tokens": reply.usage.output_tokens if reply.usage else None,
            "cost_usd": reply.usage.cost if reply.usage else None,
            "strict_at_1024": grader.is_correct(row, row.content),
            "repaired_at_1024": grader.is_correct(row, append_closers(row.content)),
            "strict": grader.is_correct(row, reply.content),
            "repaired": grader.is_correct(row, append_closers(reply.content)),
            "attempts": reply.attempts,
            "duration_seconds": reply.duration_seconds,
            "content": reply.content,
        }
        records.append(record)
        print(
            f"[{n}/{len(planned)}] {row.task} {row.cell}{' (repeat)' if row.is_repeat else ''} {row.model.split('/')[1]}: "
            f"{record['finish_reason']} {record['output_tokens']} tokens, valid {record['strict_at_1024']} -> {record['strict']}",
            flush=True,
        )
    (OUT / "rows.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records))
    spent = sum(r["cost_usd"] or 0.0 for r in records)
    print(f"wrote {OUT / 'rows.jsonl'}; spent USD {spent:.4f}", flush=True)


if __name__ == "__main__":
    main()
