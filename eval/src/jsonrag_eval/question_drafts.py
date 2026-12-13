"""The open-data question drafts, written by hand by a Claude subagent, as candidates the build confirms.

A draft is one JSON line `{"text", "op", "paths", "key"}` (the shape `question_writing.read_drafts` reads): a question about
a document with RFC 9535 JSONPaths and an operation, never the answer, which the gold scripts compute. The files live in
`eval/questions/drafts/<format>/<kind>/<document name>.jsonl`, the name of the document the build reads under its root.
No draft is reworded after the gold script has judged it: one that cannot be confirmed is dropped and counted.

Rebuilding the question records from the drafts, the stored sets and the scripted questions (PROBE and CRD are the
directories of the CycloneDX and SARIF files and of the Kubernetes CRD files; eval/corpus/crd_cyclonedx_sources.lock.json
pins the CycloneDX and CRD downloads, which fetch_unseen.py puts under eval/corpus/data/downloads/, and the two SARIF logs are
not in it):

    uv run python -m jsonrag_eval.question_sets stored w-guru w-soc w-big OUT/stored.jsonl
    uv run python -m jsonrag_eval.scripted_export PROBE CRD eval/corpus/data OUT/scripted.jsonl
    uv run python -m jsonrag_eval.question_drafts eval/questions/drafts OUT/drafts.jsonl
    uv run python -m jsonrag_eval.question_sets build OUT/records.json OUT/stored.jsonl OUT/scripted.jsonl OUT/drafts.jsonl
"""

import argparse
import re
from pathlib import Path
from typing import cast, get_args

from jsonrag_eval.question_sets import KINDS, Candidate, Format, Kind
from jsonrag_eval.question_writing import read_drafts

SOURCE = "claude-subagent"


def read_directory(directory: Path) -> tuple[list[Candidate], int]:
    """Every draft file under `directory` as candidates, and the number of lines that were not a readable draft."""
    candidates: list[Candidate] = []
    unreadable = 0
    for path in sorted(directory.glob("*/*/**/*.jsonl")):
        fmt, kind, *rest = path.relative_to(directory).parts
        if fmt not in get_args(Format) or kind not in KINDS:
            raise ValueError(f"{path}: not under a known format and kind")
        document = "/".join(rest).removesuffix(".jsonl")
        prefix = f"{fmt}-{kind}-{re.sub(r'[^A-Za-z0-9]+', '-', document).strip('-')}"
        found, bad = read_drafts(
            path.read_text(encoding="utf-8"), cast(Format, fmt), cast(Kind, kind), document, SOURCE, prefix
        )
        candidates += found
        unreadable += bad
    return candidates, unreadable


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m jsonrag_eval.question_drafts")
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    arguments = parser.parse_args()
    found, unreadable = read_directory(arguments.directory)
    arguments.output.write_text("".join(each.model_dump_json() + "\n" for each in found), encoding="utf-8")
    print(f"{len(found)} drafts, {unreadable} unreadable lines")


if __name__ == "__main__":
    main()
