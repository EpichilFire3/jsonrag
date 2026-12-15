"""Smoke run: the LangChain integration and the MCP server, end to end, on one document and one OpenRouter model.

    python -m jsonrag.download_metaschemas      # once, after installing
    export OPENROUTER_API_KEY=...
    uv run --with langchain-openrouter scripts/smoke_integrations.py z-ai/glm-5.3:free path/to/airflow.yaml

It builds an `OpenAPI30Retriever` once and saves it. It asks the same questions twice. First through
`RetrieverMiddleware` on a LangChain agent, then through the MCP server (`python -m jsonrag.integrations.mcp`, started
over stdio and read by the `mcp` client) whose tools are given to the same model in a plain tool-call loop. For each
question it records the tool calls the model made and its answer, and writes the whole run to
docs/integration-smoke-transcript.md, so a rerun replaces the committed record.

This checks that the plumbing works, not how well. The keyword check beside each answer is a hint for the reader, not a
grade, and the run is too small to measure anything. The questions fit the Apache Airflow 2.5.3 description in the
evaluation corpus (`apache.org__airflow__2.5.3__openapi.yaml`).

The model is an OpenRouter id, reached as `init_chat_model("openrouter:<id>")` like the demo scripts. The script refuses
one that does not end in `:free`, so a smoke run never spends credit. The key is read from `OPENROUTER_API_KEY`, sent to
OpenRouter only, and withheld from the MCP server's environment.
"""

import argparse
import asyncio
import json
import os
import sys
import tempfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, ToolMessage
from mcp import Client, StdioServerParameters

from jsonrag.integrations.langchain import RetrieverMiddleware
from jsonrag.openapi_retrievers import OpenAPI30Retriever

TRANSCRIPT = Path(__file__).resolve().parent.parent / "docs" / "integration-smoke-transcript.md"
TOOL_LIMIT = 15
LANGCHAIN_NOTE = (
    "The middleware runs `retrieve` itself on every question and puts the Context in front of the model, so a question "
    "with no tool calls was still answered through the retriever. The tool calls counted below are the model's own."
)


@dataclass(frozen=True)
class Question:
    text: str
    expect: tuple[str, ...]


@dataclass(frozen=True)
class Result:
    question: Question
    calls: list[str]
    returned: int
    errors: int
    answer: str


QUESTIONS = [
    Question(
        "Which HTTP method and path clears a DAG run, and what does the request body of that operation contain?",
        ("post", "/dags/{dag_id}/dagRuns/{dag_run_id}/clear", "dry_run"),
    ),
    Question("What HTTP status code does deleting a pool return when it succeeds?", ("204",)),
    Question(
        "Which fields of the Pool schema are read-only?",
        ("occupied_slots", "open_slots", "queued_slots", "used_slots"),
    ),
    Question("Which security schemes does this API description define?", ("basic", "googleopenid", "kerberos")),
    Question(
        "Which query parameter filters the list of runs of a DAG by state, and can it be given more than once?",
        ("state", "repeated|more than once|multiple|or condition"),
    ),
]


def check(answer: str, expect: tuple[str, ...]) -> str:
    """A hint, not a grade: each expected item (alternatives split by `|`) is found in the answer, ignoring case."""
    lowered = answer.lower()
    found = [any(option.lower() in lowered for option in item.split("|")) for item in expect]
    return f"{sum(found)}/{len(expect)} expected items found"


def describe_call(name: str, arguments: Any) -> str:
    return f"{name}({json.dumps(arguments, ensure_ascii=False)[:300]})"


def make_model(model_id: str) -> BaseChatModel:
    # The retries are for a free tier's 429s, which stopped an earlier run before its first answer.
    # langchain-openrouter takes `request_timeout` in milliseconds (langchain-openai takes seconds): 180 s here.
    return init_chat_model(f"openrouter:{model_id}", temperature=0, max_retries=6, request_timeout=180_000)


def run_langchain(model_id: str, retriever: OpenAPI30Retriever) -> list[Result]:
    agent = create_agent(make_model(model_id), middleware=[RetrieverMiddleware(retriever)])
    results = []
    for question in QUESTIONS:
        state = agent.invoke({"messages": [{"role": "user", "content": question.text}]})
        calls = [
            describe_call(call["name"], call["args"])
            for message in state["messages"]
            for call in (getattr(message, "tool_calls", None) or [])
        ]
        tool_messages = [message for message in state["messages"] if message.type == "tool"]
        errors = sum(message.status == "error" for message in tool_messages)
        results.append(Result(question, calls, len(tool_messages), errors, state["messages"][-1].text))
        print(f"[langchain] {len(calls)} tool calls: {question.text}", file=sys.stderr)
    return results


async def run_mcp(model_id: str, build: Path) -> tuple[list[str], list[Result]]:
    environment = {key: value for key, value in os.environ.items() if key != "OPENROUTER_API_KEY"}
    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "jsonrag.integrations.mcp", OpenAPI30Retriever.__name__, str(build)],
        env=environment,
    )
    results = []
    async with Client(server, read_timeout_seconds=300) as client:
        listed = (await client.list_tools()).tools
        specs = [
            {
                "type": "function",
                "function": {"name": tool.name, "description": tool.description or "", "parameters": tool.input_schema},
            }
            for tool in listed
        ]
        model = make_model(model_id).bind_tools(specs)
        instructions = client.instructions or ""
        for question in QUESTIONS:
            messages: list[BaseMessage] = [SystemMessage(instructions), HumanMessage(question.text)]
            calls: list[str] = []
            returned = 0
            errors = 0
            while True:
                reply = await model.ainvoke(messages)
                messages.append(reply)
                if not reply.tool_calls:
                    break
                for call in reply.tool_calls:
                    calls.append(describe_call(call["name"], call["args"]))
                    if len(calls) > TOOL_LIMIT:
                        text = "No more tool calls will be answered. Reply with your answer now."
                    else:
                        result = await client.call_tool(call["name"], call["args"])
                        text = "".join(block.text for block in result.content if hasattr(block, "text"))
                        returned += 1
                        errors += bool(result.is_error)
                    messages.append(ToolMessage(content=text, tool_call_id=call["id"]))
                if len(calls) > TOOL_LIMIT + 2:
                    break
            results.append(Result(question, calls, returned, errors, reply.text))
            print(f"[mcp] {len(calls)} tool calls: {question.text}", file=sys.stderr)
    return [tool.name for tool in listed], results


def write_section(lines: list[str], title: str, results: list[Result], note: str = "") -> None:
    lines += [f"## {title}", ""]
    if note:
        lines += [note, ""]
    for number, result in enumerate(results, 1):
        question = result.question
        lines += [f"### Q{number}. {question.text}", ""]
        counts = f"made {len(result.calls)}, answered {result.returned}, returned as an error {result.errors}"
        lines += [f"Tool calls: {counts}", ""]
        lines += [f"- `{call}`" for call in result.calls] or ["- (none)"]
        lines += ["", "Answer:", ""]
        lines += [f"> {line}".rstrip() for line in (result.answer.strip() or "(empty)").splitlines()]
        lines += [
            "",
            f"Keyword hint: {check(result.answer, question.expect)} (expect: {', '.join(question.expect)})",
            "",
        ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "model", help="an OpenRouter model id ending in :free that supports tools, such as z-ai/glm-5.3:free"
    )
    parser.add_argument("document", type=Path, help="the Apache Airflow 2.5.3 OpenAPI description")
    args = parser.parse_args()

    if not args.model.endswith(":free"):
        sys.exit(f"{args.model} does not end in :free; the smoke run uses a free model only")
    if not os.environ.get("OPENROUTER_API_KEY"):
        sys.exit("OPENROUTER_API_KEY is not set")

    # The MCP server loads a saved build, so the embeddings are built once, here.
    retriever = OpenAPI30Retriever(args.document)
    build = Path(tempfile.mkdtemp(prefix="jsonrag-smoke-")) / "document.build.zip"
    retriever.save(build)

    lines = [
        "# Integration smoke run",
        "",
        f"- date: {date.today().isoformat()}",
        f"- model: `{args.model}` through OpenRouter",
        f"- document: `{args.document.name}` with `{OpenAPI30Retriever.__name__}`",
        "",
    ]
    write_section(lines, "LangChain: RetrieverMiddleware", run_langchain(args.model, retriever), LANGCHAIN_NOTE)
    names, results = asyncio.run(run_mcp(args.model, build))
    lines += [f"MCP tools offered: {', '.join(f'`{name}`' for name in names)}", ""]
    write_section(lines, "MCP: python -m jsonrag.integrations.mcp over stdio", results)
    TRANSCRIPT.write_text("\n".join(lines).rstrip() + "\n")
    print(f"wrote {TRANSCRIPT}", file=sys.stderr)


if __name__ == "__main__":
    main()
