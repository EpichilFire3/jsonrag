"""Writing the questions a source set lacks. A writer, a Claude subagent for open data or DeepSeek V4.1 Flash for restricted
data, is shown a document and asked for questions with a recipe each (JSONPaths and an operation, or a key), never an
answer: the gold scripts compute it (`question_gold`). The writer is injected, so a stub answers in the tests at no cost.

    uv run python -m jsonrag_eval.question_writing brief FORMAT KIND DOCUMENT COUNT
    uv run python -m jsonrag_eval.question_writing write-restricted SOURCE FORMAT KIND DOCUMENT NAME COUNT OUTPUT --limit USD

`write-restricted` is the only paid path: DeepSeek V4.1 Flash on its pinned provider with data collection denied, the key
read from the environment by `agent_run.connect` and nowhere else, every call logged against `--limit`. The paid command
runs at the attended run only.
"""

import argparse
import json
import re
from pathlib import Path

import tiktoken
from pydantic import ValidationError

from jsonrag_eval.agent_run import AgentModel, connect
from jsonrag_eval.clients import ChatMessage
from jsonrag_eval.question_gold import Recipe
from jsonrag_eval.question_sets import RESTRICTED_SOURCES, Candidate, Format, Kind

MODEL = "deepseek/deepseek-v4.1-flash"
EXCERPT_TOKENS = 30_000
BRIEF_TOKENS = 600
REPLY_TOKENS_PER_QUESTION = 90
# USD per million tokens, input and output, DeepSeek V4.1 Flash on DeepInfra fp8, as listed 2026-11-18 in the table of
# docs/research/jsonrag/experiments.md, section B.
PRICE_IN, PRICE_OUT = 0.14e-6, 0.42e-6
KIND_ASKS: dict[Kind, str] = {
    "find_unit": (
        "a question whose answer is one unit of the document (one operation, request, component, feature, resource): "
        'give op "unit" and one path selecting that one unit, an object, never a leaf value'
    ),
    "deep_fact": "a question about one value that sits several levels down or behind a reference",
    "count_list": "a question that counts, or lists, the values of one key across the document",
    "join": "a question that needs one fact from one part of the document and one from another part",
    "absent_null": "a question about a key or value the document does not hold, or holds with the value null",
}
OPERATIONS = (
    'one of the words "value" (one scalar), "list" (several scalars), "count" (how many nodes), "unit" (one object), '
    '"absent" (no such key anywhere) or "null", never the answer'
)


def excerpt(text: str) -> str:
    """The document cut to its first EXCERPT_TOKENS tokens (o200k_base), the part a writer is shown."""
    encoding = tiktoken.get_encoding("o200k_base")
    tokens = encoding.encode(text)
    return text if len(tokens) <= EXCERPT_TOKENS else encoding.decode(tokens[:EXCERPT_TOKENS])


def brief(fmt: Format, kind: Kind, document: str, count: int) -> str:
    """The instruction a writer gets, with the document: `count` questions of one kind, each a JSON line."""
    return (
        f"Below is a {fmt} document. Write {count} questions of this kind: {KIND_ASKS[kind]}.\n"
        "Ask as a person would, never naming a JSON path in the question. For each question give, on one line of JSON, "
        '{"text": the question, "op": ' + OPERATIONS + ', "paths": RFC 9535 JSONPaths from the document root, '
        "selecting the values asked for (for a join, one path per part, each selecting one value, and the answer holds "
        'each in path order), "key": the bare key for absent or null}. '
        "Do not write the answer: a script reads it from the document. Reply with the JSON lines "
        f"and nothing else.\n\nDocument:\n{document}"
    )


def read_drafts(
    reply: str, fmt: Format, kind: Kind, document: str, source: str, prefix: str
) -> tuple[list[Candidate], int]:
    """The candidates in a writer's reply, and the number of lines that were not a readable draft."""
    candidates, unreadable = [], 0
    for line in reply.splitlines():
        if not line.strip().startswith("{"):
            continue
        try:
            draft = json.loads(line)
            recipe = Recipe(op=draft["op"], paths=tuple(draft.get("paths", ())), key=draft.get("key"))
            candidates.append(
                Candidate(
                    id=f"{prefix}-{len(candidates) + 1:03d}",
                    format=fmt,
                    kind=kind,
                    text=draft["text"],
                    document=document,
                    source=source,
                    recipe=recipe,
                )
            )
        except (json.JSONDecodeError, KeyError, ValidationError, TypeError):
            unreadable += 1
    return candidates, unreadable


def estimate_cost(calls: int, count: int) -> float:
    """USD for `calls` calls each of a full excerpt and brief in and `count` questions out, at the listed price."""
    per_call = (EXCERPT_TOKENS + BRIEF_TOKENS) * PRICE_IN + count * REPLY_TOKENS_PER_QUESTION * PRICE_OUT
    return calls * per_call


def write_restricted(
    client: AgentModel, model: str, fmt: Format, source: str, kind: Kind, name: str, text: str, count: int
) -> tuple[list[Candidate], int]:
    """Questions over a restricted document (`source` is `fhir`, `w-rest` or `w-pm`) from the pinned model alone: any other
    model, or a source that is not restricted, is refused before a byte is sent. `client` is the pinned DeepSeek client
    (`agent_run.connect`) or a stub."""
    if source not in RESTRICTED_SOURCES:
        raise ValueError(f"{source} is not restricted data; its questions are written by a Claude subagent")
    if model != MODEL:
        raise ValueError(f"restricted data goes only to {MODEL}, not {model}")
    messages = [ChatMessage(role="user", content=brief(fmt, kind, excerpt(text), count))]
    reply = client.call(messages, tag=f"write-{source}-{kind}")
    # each document's drafts are numbered from 1, so the id names the document
    document = re.sub(r"[^A-Za-z0-9]+", "-", name)
    return read_drafts(reply.content, fmt, kind, name, source, f"{source}-written-{kind}-{document}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m jsonrag_eval.question_writing")
    commands = parser.add_subparsers(dest="command", required=True)
    shown = commands.add_parser("brief", help="print the brief a subagent gets for an open-data document")
    paid = commands.add_parser(
        "write-restricted", help="PAID: DeepSeek V4.1 Flash writes questions over a restricted document"
    )
    paid.add_argument("source", choices=RESTRICTED_SOURCES)
    for each in (shown, paid):
        each.add_argument("format")
        each.add_argument("kind", choices=sorted(KIND_ASKS))
        each.add_argument("document", type=Path)
    shown.add_argument("count", type=int)
    paid.add_argument("name", help="the document's name in the question records")
    paid.add_argument("count", type=int)
    paid.add_argument("output", type=Path, help="candidates, appended as JSON Lines")
    paid.add_argument("--limit", type=float, required=True, help="the cost log's hard cap in USD")
    paid.add_argument("--cache", type=Path, default=Path("question-writing-cache"))
    paid.add_argument("--cost-log", type=Path, default=Path("question-writing-cost.tsv"))
    arguments = parser.parse_args()
    text = arguments.document.read_text(encoding="utf-8")
    if arguments.command == "brief":
        print(brief(arguments.format, arguments.kind, excerpt(text), arguments.count))
        return
    client = connect("w-rest", arguments.cache, arguments.cost_log, arguments.limit, MODEL)
    found, unreadable = write_restricted(
        client, MODEL, arguments.format, arguments.source, arguments.kind, arguments.name, text, arguments.count
    )
    with arguments.output.open("a", encoding="utf-8") as out:
        out.writelines(candidate.model_dump_json() + "\n" for candidate in found)
    print(f"{len(found)} drafts, {unreadable} unreadable lines")


if __name__ == "__main__":
    main()
