"""Smoke run: the LangChain integration and the MCP server, end to end, on one document and one OpenRouter model.

    python -m jsonrag.download_metaschemas      # once, after installing
    export OPENROUTER_API_KEY=...
    uv run --with langchain-openai scripts/smoke_integrations.py z-ai/glm-5.3:free path/to/airflow.yaml

It builds a retriever once and saves it. It asks the same questions twice. First through `RetrieverMiddleware` on a
LangChain agent, then through the MCP server (`python -m jsonrag.integrations.mcp`, started over stdio and read by the
`mcp` client) whose tools are given to the same model in a plain tool-call loop. For each question it records the
tool calls the model made and its answer, and writes the whole run to a Markdown transcript.

This checks that the plumbing works, not how well. The keyword check beside each answer is a hint for the reader, not a
grade, and the run is too small to score anything. The default questions fit the Apache Airflow 2.5.3 description in the
evaluation corpus (`apache.org__airflow__2.5.3__openapi.yaml`); for another document pass `--questions` with a JSON list
of {"question": ..., "expect": [...]}.

The model is any OpenRouter id. The script refuses one that does not end in `:free`, unless `--allow-paid` is given, so
a smoke run never spends credit by accident. The key is read from `OPENROUTER_API_KEY`, sent to OpenRouter only, and
withheld from the MCP server's environment.
"""

import argparse
import asyncio
import json
import os
import sys
import tempfile
from datetime import date
from pathlib import Path
from typing import Any

from jsonrag.integrations.mcp import resolve_class

BASE_URL = "https://openrouter.ai/api/v1"
TOOL_LIMIT = 15
LANGCHAIN_NOTE = (
    "The middleware runs `retrieve` itself on every question and puts the Context in front of the model, so a question "
    "with no tool calls was still answered through the retriever. The tool calls counted below are the model's own."
)
QUESTIONS: list[dict[str, Any]] = [
    {
        "question": "Which HTTP method and path clears a DAG run, and what does the request body of that operation contain?",
        "expect": ["post", "/dags/{dag_id}/dagRuns/{dag_run_id}/clear", "dry_run"],
    },
    {
        "question": "What HTTP status code does deleting a pool return when it succeeds?",
        "expect": ["204"],
    },
    {
        "question": "Which fields of the Pool schema are read-only?",
        "expect": ["occupied_slots", "open_slots", "queued_slots", "used_slots"],
    },
    {
        "question": "Which security schemes does this API description define?",
        "expect": ["basic", "googleopenid", "kerberos"],
    },
    {
        "question": "Which query parameter filters the list of runs of a DAG by state, and can it be given more than once?",
        "expect": ["state", "repeated|more than once|multiple|or condition"],
    },
]


def check(answer: str, expect: list[str]) -> str:
    """A hint, not a grade: each expected item (alternatives split by `|`) is found in the answer, ignoring case."""
    lowered = answer.lower()
    found = [any(option.lower() in lowered for option in item.split("|")) for item in expect]
    return f"{sum(found)}/{len(expect)} expected items found"


def describe_call(name: str, arguments: Any) -> str:
    return f"{name}({json.dumps(arguments, ensure_ascii=False)[:300]})"


def make_model(model_id: str):
    from langchain_openai import ChatOpenAI  # a package the lock does not hold: `uv run --with langchain-openai`

    return ChatOpenAI(
        model=model_id,
        base_url=BASE_URL,
        api_key=os.environ["OPENROUTER_API_KEY"],
        temperature=0,
        max_retries=6,
        timeout=180,
    )


def run_langchain(model_id: str, retriever, questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    from langchain.agents import create_agent

    from jsonrag.integrations.langchain import RetrieverMiddleware

    agent = create_agent(make_model(model_id), middleware=[RetrieverMiddleware(retriever)])
    results = []
    for item in questions:
        state = agent.invoke({"messages": [{"role": "user", "content": item["question"]}]})
        calls = [
            describe_call(call["name"], call["args"])
            for message in state["messages"]
            for call in (getattr(message, "tool_calls", None) or [])
        ]
        returned = sum(1 for message in state["messages"] if message.type == "tool")
        answer = state["messages"][-1].text
        results.append({"item": item, "calls": calls, "returned": returned, "answer": answer})
        print(f"[langchain] {len(calls)} tool calls: {item['question']}", file=sys.stderr)
    return results


async def run_mcp(model_id: str, build: Path, class_name: str, questions: list[dict[str, Any]]) -> tuple[list, list]:
    from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
    from mcp import Client, StdioServerParameters

    environment = {key: value for key, value in os.environ.items() if key != "OPENROUTER_API_KEY"}
    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "jsonrag.integrations.mcp", class_name, str(build)],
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
        for item in questions:
            messages: list[Any] = [SystemMessage(instructions), HumanMessage(item["question"])]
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
            results.append({"item": item, "calls": calls, "returned": returned, "errors": errors, "answer": reply.text})
            print(f"[mcp] {len(calls)} tool calls: {item['question']}", file=sys.stderr)
    return [tool.name for tool in listed], results


def write_section(lines: list[str], title: str, results: list[dict[str, Any]], note: str = "") -> None:
    lines += [f"## {title}", ""]
    if note:
        lines += [note, ""]
    for number, result in enumerate(results, 1):
        item = result["item"]
        lines += [f"### Q{number}. {item['question']}", ""]
        lines += [f"Tool calls made: {len(result['calls'])}; answered by the integration: {result['returned']}", ""]
        lines += [f"- `{call}`" for call in result["calls"]] or ["- (none)"]
        lines += ["", "Answer:", ""]
        lines += [f"> {line}".rstrip() for line in (result["answer"].strip() or "(empty)").splitlines()]
        lines += [
            "",
            f"Keyword hint: {check(result['answer'], item['expect'])} (expect: {', '.join(item['expect'])})",
            "",
        ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("model", help="an OpenRouter model id that supports tools, such as z-ai/glm-5.3:free")
    parser.add_argument("document", type=Path, help="the document to build a retriever on")
    parser.add_argument("--class", dest="class_name", default="OpenAPI30Retriever", help="the retriever class name")
    parser.add_argument("--build", type=Path, help="the saved build to load if it exists, else to write")
    parser.add_argument("--questions", type=Path, help="a JSON list of {question, expect}")
    parser.add_argument("--transcript", type=Path, default=Path("smoke-transcript.md"))
    parser.add_argument("--only", choices=["langchain", "mcp"], help="run one integration only")
    parser.add_argument("--allow-paid", action="store_true", help="allow a model id that does not end in :free")
    args = parser.parse_args()

    if not args.model.endswith(":free") and not args.allow_paid:
        sys.exit(f"{args.model} does not end in :free; pass --allow-paid to spend credit on it")
    if not os.environ.get("OPENROUTER_API_KEY"):
        sys.exit("OPENROUTER_API_KEY is not set")
    questions = json.loads(args.questions.read_text()) if args.questions else QUESTIONS

    cls = resolve_class(args.class_name)
    build = args.build or Path(tempfile.mkdtemp(prefix="jsonrag-smoke-")) / "document.build.zip"
    if build.exists():
        retriever = cls.load(build)
    else:
        retriever = cls(args.document)
        retriever.save(build)

    lines = [
        "# Integration smoke run",
        "",
        f"- date: {date.today().isoformat()}",
        f"- model: `{args.model}` through {BASE_URL}",
        f"- document: `{args.document.name}` with `{args.class_name}`",
        "",
    ]
    if args.only != "mcp":
        write_section(
            lines, "LangChain: RetrieverMiddleware", run_langchain(args.model, retriever, questions), LANGCHAIN_NOTE
        )
    if args.only != "langchain":
        names, results = asyncio.run(run_mcp(args.model, build, args.class_name, questions))
        lines += [f"MCP tools offered: {', '.join(f'`{name}`' for name in names)}", ""]
        write_section(lines, "MCP: python -m jsonrag.integrations.mcp over stdio", results)
    args.transcript.write_text("\n".join(lines).rstrip() + "\n")
    print(f"wrote {args.transcript}", file=sys.stderr)


if __name__ == "__main__":
    main()
