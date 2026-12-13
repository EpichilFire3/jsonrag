"""Recomputes VERDICT.md's figures from results/held-out/rows.jsonl: python recompute.py (standard library only).

A row with no reply (the document did not fit, or the product refused it) has no grade and counts as not right. An interval is
a percentile bootstrap over questions, each question's two models averaged first, 10,000 draws, seed 1."""

import json
import random
from collections import defaultdict
from pathlib import Path
from statistics import fmean

HELD_OUT = Path(__file__).parent / "results" / "held-out"
COLUMNS = (
    "standard-default",
    "standard-tuned",
    "jsonrag-default",
    "jsonrag-tuned",
    "jsonrag-tuned-tools",
    "jq-agent",
    "whole-document",
)
CONTRASTS = (
    ("jsonrag-default", "standard-default"),
    ("jsonrag-tuned", "standard-tuned"),
    ("jsonrag-tuned-tools", "standard-tuned"),
    ("jsonrag-tuned-tools", "jq-agent"),
)


def percent(found):
    return f"{100 * fmean(found):.1f}"


def main():
    rows = [json.loads(line) for line in (HELD_OUT / "rows.jsonl").read_text(encoding="utf-8").splitlines()]
    pilot = set(json.loads((HELD_OUT / "draw.json").read_text(encoding="utf-8"))["run_zero"])
    models = sorted({row["model"] for row in rows})
    for grade in ("judge_grade", "script_grade"):
        print(f"\n{grade}: share right, %")
        groups = {"all": rows}
        groups["pilot's questions"] = [r for r in rows if r["question"] in pilot]
        groups["new questions"] = [r for r in rows if r["question"] not in pilot]
        for key in ("model", "format", "kind"):
            groups |= {value: [r for r in rows if r[key] == value] for value in dict.fromkeys(r[key] for r in rows)}
        for name, group in groups.items():
            cells = [f"{c} {percent(r[grade] == 'right' for r in group if r['arm'] == c)}" for c in COLUMNS]
            print(f"  {name} ({len({r['question'] for r in group})}): " + ", ".join(cells))
        right = defaultdict(dict)
        for row in rows:
            right[row["question"]][row["arm"], row["model"]] = row[grade] == "right"
        for ours, theirs in CONTRASTS:
            gaps = [fmean(q[ours, m] - q[theirs, m] for m in models) for q in right.values()]
            draw = random.Random(1)
            means = sorted(fmean(draw.choices(gaps, k=len(gaps))) for _ in range(10_000))
            print(f"  {ours} - {theirs}: {100 * fmean(gaps):+.1f} [{100 * means[250]:+.1f}, {100 * means[9749]:+.1f}]")
    print("\nper answer, calls that were made: tokens, USD")
    for column in COLUMNS:
        made = [r for r in rows if r["arm"] == column and r["llm_calls"]]
        print(
            f"  {column}: {fmean(r['prompt_tokens'] + r['output_tokens'] for r in made):.0f}, {fmean(r['cost'] for r in made):.5f}"
        )


if __name__ == "__main__":
    main()
