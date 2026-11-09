"""Run one arm over the tasks: 4 renders + the A/A repeat of stub-minified per task.

Usage: python harness/run.py <arm.json> --tasks N [--workers K] [--tag dryrun|measure]

Order: the 40 tasks in one seeded order shared by every arm (so a run stopped early still has complete
paired blocks for the tasks it did); inside a task block the five calls are shuffled by a seed derived from
the arm and task. Each call is graded at once. Rows go to runs/<arm>.tsv (no response text; committed); full
records stay in work/ (gitignored, they contain corpus text).
"""
import argparse
import json
import os
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from common import SEED, SUB, WORK, load_doc, ntok, operation_unit, queries
from grade import grade
from llm import Client, DailyLimit, EndpointError, SpendCapReached, log_cost
from render import RENDERS, render

SYSTEM = (
    "You plan HTTP requests for an API. You are given one API operation and a user's request. Reply with "
    "exactly one JSON object and nothing else, with these keys:\n"
    '- "method": the HTTP method\n'
    '- "path": the path template exactly as written in the operation, with its {placeholders} kept\n'
    '- "path_params": an object mapping each path placeholder to its value\n'
    '- "query": an object of query parameters\n'
    '- "headers": an object of header parameters the operation defines (leave out authentication)\n'
    '- "body": the request body as JSON, or null if there is none\n'
    "Take values from the user's request; where it gives none, choose plausible values that satisfy the "
    "operation's schema. Include every required parameter and every required body field."
)
USER = "Operation:\n{render}\n\nUser request: {query}"
CELLS = [(r, "rep1") for r in RENDERS] + [("stub-minified", "rep2")]
HDR = ("ts\tarm\ttask\trender\trep\tvalid\treason\trequested_model\tresolved_model\tprovider\tprompt_tokens\t"
       "completion_tokens\treasoning_tokens\tcost_usd\tfinish_reason\tcap_hit\tcached\tinput_o200k\tlatency_s\n")


def task_order():
    tasks = json.load(open(os.path.join(SUB, "harness", "tasks.json")))["tasks"]
    order = list(tasks)
    random.Random(SEED).shuffle(order)
    return order


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("arm")
    ap.add_argument("--tasks", type=int, default=40)
    ap.add_argument("--workers", type=int, default=1)
    a = ap.parse_args()
    arm = json.load(open(a.arm))
    name = arm["name"]
    qtext = {q["id"]: q["query"] for q in queries()}
    tasks = task_order()[: a.tasks]
    os.makedirs(os.path.join(SUB, "runs"), exist_ok=True)
    os.makedirs(os.path.join(WORK, "raw"), exist_ok=True)
    out_tsv = os.path.join(SUB, "runs", f"{name}.tsv")
    raw = os.path.join(WORK, "raw", f"{name}.jsonl")
    done = set()
    if os.path.exists(out_tsv):
        for i, line in enumerate(open(out_tsv)):
            if i:
                f = line.split("\t")
                if f[5] in ("0", "1") and f[7] == arm["model"]:
                    done.add((f[2], f[3], f[4]))
    else:
        open(out_tsv, "w").write(HDR)
    client = Client(arm)
    wlock = threading.Lock()
    stop = {"why": None}

    def do_block(t):
        if stop["why"]:
            return
        doc = load_doc(t["doc"])
        unit = operation_unit(doc, *t["gold_op"])
        cells = list(CELLS)
        random.Random(f"{SEED}-{name}-{t['id']}").shuffle(cells)
        for r, rep in cells:
            if stop["why"]:
                return
            if (t["id"], r, rep) in done:
                continue
            text = render(doc, unit, r)
            user = USER.format(render=text, query=qtext[t["id"]])
            messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]
            nin = ntok(SYSTEM) + ntok(user)
            try:
                rec, cached = client.call(messages, rep, est_tokens=nin + 1100)
            except SpendCapReached:
                stop["why"] = "spend cap"
                return
            except DailyLimit as e:
                stop["why"] = f"daily limit: {e}"
                return
            except EndpointError as e:
                stop["why"] = f"endpoint error: {e}"
                return
            valid, reason = grade(t["doc"], unit, t["gold_op"], rec.get("content"))
            u = rec.get("usage") or {}
            rt = ((u.get("completion_tokens_details") or {}).get("reasoning_tokens")) or 0
            ct = u.get("completion_tokens") or 0
            cap = int(rec.get("finish_reason") == "length" or ct >= arm["params"].get(
                "max_tokens", arm["params"].get("max_completion_tokens", 1024)))
            log_cost(name, t["id"], r, rep, arm["model"], rec, cached)
            row = [time.strftime("%Y-%m-%dT%H:%M:%S"), name, t["id"], r, rep, int(valid),
                   reason.replace("\t", " ").replace("\n", " ")[:200], arm["model"], rec.get("model"),
                   rec.get("provider"), u.get("prompt_tokens"), ct, rt, f"{float(u.get('cost') or 0):.8f}",
                   rec.get("finish_reason"), cap, int(cached), nin, rec.get("latency_s")]
            with wlock:
                with open(out_tsv, "a") as f:
                    f.write("\t".join(str(x) for x in row) + "\n")
                with open(raw, "a") as f:
                    f.write(json.dumps({"task": t["id"], "render": r, "rep": rep, "cached": cached,
                                        "record": rec, "valid": valid, "reason": reason}) + "\n")
            print(f"{name} {t['id']} {r} {rep} valid={int(valid)} {reason[:60]} cached={int(cached)}",
                  flush=True)

    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        list(ex.map(do_block, tasks))
    client.close()
    if client.rl:
        print("groq rate-limit headers (last):", {k: v for k, v in client.rl.items() if k != "tok"})
    print(f"STOP: {stop['why'] or 'completed'}")
    sys.exit(0 if not stop["why"] else 3)


if __name__ == "__main__":
    main()
