"""Recomputes VERDICT.md's figures from results/held-out: python recompute.py (standard library only).

A row with no reply (the document did not fit, or the product refused it) has no grade and counts as not right. An interval is
a 95% percentile bootstrap, 10,000 draws, seed 1, over each question's gap averaged over the two models: drawn by document,
since questions on one document are alike, and by question beside it."""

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
    ("jsonrag-default", "standard-tuned"),
    ("jsonrag-tuned", "standard-tuned"),
    ("jsonrag-tuned-tools", "standard-tuned"),
    ("jsonrag-tuned-tools", "jq-agent"),
)
TUNED = (
    "openapi-small",
    "openapi-large",
    "crd",
    "cyclonedx",
)  # the formats with a tuning score, so both sides were tuned on them
WITH_A_CLASS = (*TUNED, "fhir")  # GeoJSON was read through a mapping derived from its schema


def read_json(name):
    return json.loads((HELD_OUT / name).read_text(encoding="utf-8"))


def interval(gaps, cluster_of):
    clusters = defaultdict(list)
    for question, gap in gaps.items():
        clusters[cluster_of(question)].append(gap)
    groups = [(sum(found), len(found)) for found in clusters.values()]
    draw = random.Random(1)
    means = []
    for _ in range(10_000):
        drawn = draw.choices(groups, k=len(groups))
        means.append(sum(total for total, _ in drawn) / sum(count for _, count in drawn))
    means.sort()
    return f"[{100 * means[250]:+.1f}, {100 * means[9749]:+.1f}]"


def main():
    rows = [json.loads(line) for line in (HELD_OUT / "rows.jsonl").read_text(encoding="utf-8").splitlines()]
    pilot, document_of = set(read_json("draw.json")["run_zero"]), read_json("documents.json")
    models = sorted({row["model"] for row in rows})
    refused = {row["question"] for row in rows if row["arm"] == "jsonrag-tuned" and row["outcome"] == "not built"}
    groups = {
        "all": rows,
        "pilot's questions": [r for r in rows if r["question"] in pilot],
        "new questions": [r for r in rows if r["question"] not in pilot],
        "the four tuned formats": [r for r in rows if r["format"] in TUNED],
        "the five formats with a class": [r for r in rows if r["format"] in WITH_A_CLASS],
        "fhir without the refused patients": [
            r for r in rows if r["format"] == "fhir" and r["question"] not in refused
        ],
    }
    for key in ("model", "format", "kind"):
        groups |= {value: [r for r in rows if r[key] == value] for value in dict.fromkeys(r[key] for r in rows)}
    for grade in ("judge_grade", "script_grade"):
        print(f"\n{grade}: share right, %; gaps in points, 95% interval by document, then by question")
        for name, group in groups.items():
            right = defaultdict(dict)
            for row in group:
                right[row["question"]][row["arm"], row["model"]] = row[grade] == "right"
            print(f"\n  {name}: {len(right)} questions, {len({document_of[q] for q in right})} documents")
            for column in COLUMNS:
                print(f"    {column} {100 * fmean(r[grade] == 'right' for r in group if r['arm'] == column):.1f}")
            answering = [m for m in models if any(r["model"] == m for r in group)]
            for ours, theirs in CONTRASTS:
                gaps = {q: fmean(cells[ours, m] - cells[theirs, m] for m in answering) for q, cells in right.items()}
                by_document, by_question = interval(gaps, document_of.get), interval(gaps, str)
                print(f"    {ours} - {theirs}: {100 * fmean(gaps.values()):+.1f} {by_document} {by_question}")
    graded = [r for r in rows if r["script_grade"]]
    agreed = sum(r["script_grade"] == r["judge_grade"] for r in graded)
    print(f"\nscript and judge agree on {agreed} of {len(graded)} replies, {100 * agreed / len(graded):.1f}%")
    print("\nper answer, over answers a call was made for: tokens, USD")
    for column in COLUMNS:
        made = [r for r in rows if r["arm"] == column and r["llm_calls"]]
        tokens = fmean(r["prompt_tokens"] + r["output_tokens"] for r in made)
        print(f"  {column}: {tokens:.0f}, {fmean(r['cost'] for r in made):.5f}")


if __name__ == "__main__":
    main()
