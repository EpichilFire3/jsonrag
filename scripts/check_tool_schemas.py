"""Check whether Groq's free tier and Google's API accept the tool schemas of an open document, and what LangChain's
Gemini package does to them.

    GROQ_API_KEY=... OPENROUTER_API_KEY=... uv run scripts/check_tool_schemas.py
    GROQ_API_KEY=... OPENROUTER_API_KEY=... uv run --with langchain-google-genai scripts/check_tool_schemas.py

The keys are read first. An API whose key is not set is named as skipped and the other is still checked; with neither
key set the script exits with one line that names both variables, before any download. Stripe's public OpenAPI
description, at the commit the corpus pins, is built with a stand-in embedder (the tool specs need the document, not its
vectors). Each API gets a call with no tool, the measured set, the schema set and every tool alone, through the
evaluation package's client factory, with one user message that asks for no tool call; a table of accepted, rejected
and no answer is printed, with the provider's own words for each refusal and each failure. Only a refusal of the
request is "rejected"; a rate limit, an outage or a tool call the model wrote badly is "no answer" and judges no
schema, and the run is made again later. A rejected schema is a fault of the core: nothing here rewrites one.

The second API is `google/gemma-4-31b-it:free` on OpenRouter, through the factory's default address for that provider,
with the request's provider routing pinned to Google AI Studio and fallbacks off. Google reads a tool schema as its own
function declaration, and a schema that Groq takes may not be one it takes; a route that fell back to another provider
would test that provider's reading instead. The document is open, so the factory's rule for restricted content does
not apply. A free variant reports a cost of 0, and the cost meter fails closed on any other: a reply priced above 0
stops the check with the meter's own error, which is neither "rejected" nor "no answer". A free variant takes about 20
requests a minute, so the check waits between its calls to that route; the Groq route's rate is unchanged.

LangChain's Gemini package is also run, on the machine, with no key and no request, over the same tools: its
conversion of each tool into a Google function declaration is compared with the tool's parameters, by key path, and
what it removed, added or changed is printed. The package's routes to Google need a Gemini key and are not run. When
the package is not installed, one line says that this part is skipped and how to install it; the API checks still run.
"""

import importlib.util
import logging
import os
import re
import sys
import tempfile
import time
import urllib.request
from collections.abc import Iterator, Sequence
from pathlib import Path

from pydantic import JsonValue

from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag.remote import ProviderError, ProviderPreferences, RetriesExhausted
from jsonrag.tools import ToolSpec
from jsonrag_eval.clients import ChatClient, ChatMessage, ClientFactory
from jsonrag_eval.clients import ToolSpec as WireTool
from jsonrag_eval.fhir_transfer import StubEmbedder
from jsonrag_eval.pinned import TOOL_CALL_REJECTIONS
from jsonrag_eval.spend import CostLog

STRIPE_SPEC = (
    "https://raw.githubusercontent.com/stripe/openapi/6360907ca278d6aecff118df90167e94aaba1437/openapi/spec3.json"
)
KEY_VARIABLES = {"groq": "GROQ_API_KEY", "openrouter": "OPENROUTER_API_KEY"}
GROQ_MODEL = "openai/gpt-oss-20b"
OPENROUTER_MODEL = "google/gemma-4-31b-it:free"
# OpenRouter's name for the endpoint is "Google AI Studio", which the repo's own records of this model carry as the
# provider of a reply (experiments/phase_0/P0-llm-screen/costs.tsv). The slug is believed to be that name in lower case
# with hyphens and has not been confirmed by a request: a wrong slug leaves no allowed provider, so the control row
# fails and no other row says anything.
GOOGLE_PROVIDER_SLUG = "google-ai-studio"
# A free variant on OpenRouter takes about 20 requests a minute, one every 3 seconds; the extra second is margin.
OPENROUTER_PAUSE_SECONDS = 4.0
# The cost log stops at a total that reaches its cap, so the smallest positive cap lets a cost of 0 through and stops
# at any price above it.
NO_COST_CAP = sys.float_info.min


def try_tools(client: ChatClient, specs: Sequence[ToolSpec]) -> str:
    tools = [WireTool(name=spec.name, description=spec.description, parameters=spec.parameters) for spec in specs]
    try:
        client.call([ChatMessage(role="user", content="Say hello. Call no tool.")], tools=tools)
    except ProviderError as error:
        words = " ".join(str(error).split())
        # An outage, a rate limit or a tool call the model wrote badly says nothing of the schemas.
        if isinstance(error, RetriesExhausted) or any(known in error.body for known in TOOL_CALL_REJECTIONS):
            return "no answer: " + words
        return "rejected: " + words
    return "accepted"


def fold_key(path: tuple[str | int, ...]) -> tuple[str | int, ...]:
    # The package writes its keys in snake case (`additional_properties`), a JSON Schema in camel case.
    return tuple(re.sub(r"(?<!^)(?=[A-Z])", "_", step).lower() if isinstance(step, str) else step for step in path)


def flatten(node: JsonValue, path: tuple[str | int, ...] = ()) -> Iterator[tuple[tuple[str | int, ...], JsonValue]]:
    children = node.items() if isinstance(node, dict) else enumerate(node) if isinstance(node, list) else ()
    yield path, None if children else node
    for step, child in children:
        yield from flatten(child, (*path, step))


def describe_conversion(spec: ToolSpec) -> str:
    """What the conversion of langchain-google-genai removes, adds or changes in the tool's parameters, by key path."""
    # The package has no public function for this: the conversion is run at the request, inside the chat model, and
    # `convert_to_genai_function_declarations` is the call it makes there, reached through its private module.
    from langchain_google_genai._function_utils import convert_to_genai_function_declarations

    tool = {"name": spec.name, "description": spec.description, "parameters": spec.parameters}
    declaration = convert_to_genai_function_declarations([tool])[0].function_declarations[0]
    # A tool with no property is converted to no parameters at all.
    converted = declaration.parameters.model_dump(mode="json", exclude_none=True) if declaration.parameters else {}
    before = {fold_key(path): (path, value) for path, value in flatten(spec.parameters)}
    after = {fold_key(path): (path, value) for path, value in flatten(converted)}
    # Of a removed or added subtree only its top is named.
    removed = [path for key, (path, _) in before.items() if key not in after and key[:-1] in after]
    added = [path for key, (path, _) in after.items() if key not in before and key[:-1] in before]
    changed = [
        path
        for key, (path, value) in before.items()
        # The package writes a type in capitals.
        if key in after and value is not None and str(value).lower() != str(after[key][1]).lower()
    ]
    found = {"removed": removed, "added": added, "changed": changed}
    shown = [
        f"{name}: " + ", ".join("/".join(map(str, path)) for path in paths) for name, paths in found.items() if paths
    ]
    return "; ".join(shown) or "unchanged"


def print_conversions(specs: Sequence[ToolSpec]) -> None:
    if importlib.util.find_spec("langchain_google_genai") is None:
        print(
            "gemini conversion\tskipped: langchain-google-genai is not installed;"
            " run `uv run --with langchain-google-genai scripts/check_tool_schemas.py`"
        )
        return
    # The package logs each key it drops, one line per key; the table below says the same once per tool.
    logging.getLogger("langchain_google_genai._function_utils").setLevel(logging.ERROR)
    for spec in specs:
        print(f"gemini conversion\t{spec.name}\t{describe_conversion(spec)}")


def main() -> None:
    keys = {api: os.environ.get(variable) for api, variable in KEY_VARIABLES.items()}
    if not any(keys.values()):
        sys.exit(f"Set {' and/or '.join(KEY_VARIABLES.values())}: no API can be checked without a key.")
    for api, key in keys.items():
        if not key:
            print(f"{api}\tskipped: {KEY_VARIABLES[api]} is not set")

    with urllib.request.urlopen(STRIPE_SPEC, timeout=60) as response:
        specs = OpenAPI30Retriever(response.read(), embedder=StubEmbedder()).tool_specs(measured=True, schema=True)
    # The first row is the control: a bad key or model fails it, and then no other row says anything about a schema.
    print_conversions((*specs.measured, *specs.schema))
    groups = {"no tools": (), "measured set": specs.measured, "schema set": specs.schema}
    groups |= {f"{spec.name} alone": (spec,) for spec in (*specs.measured, *specs.schema)}

    with tempfile.TemporaryDirectory() as directory:
        factory = ClientFactory("w-big", CostLog(Path(directory) / "cost.tsv", hard_cap=NO_COST_CAP))
        clients: dict[str, ChatClient] = {}
        if keys["groq"]:
            clients["groq"] = factory.llm(
                provider="groq", api_key=keys["groq"], model=GROQ_MODEL, routing=ProviderPreferences()
            )
        if keys["openrouter"]:
            clients["openrouter"] = factory.llm(
                provider="openrouter",
                api_key=keys["openrouter"],
                model=OPENROUTER_MODEL,
                routing=ProviderPreferences(order=(GOOGLE_PROVIDER_SLUG,), allow_fallbacks=False),
            )
        for api, client in clients.items():
            for position, (group, members) in enumerate(groups.items()):
                if api == "openrouter" and position:
                    time.sleep(OPENROUTER_PAUSE_SECONDS)
                print(f"{api}\t{group}\t{try_tools(client, members)}")


if __name__ == "__main__":
    main()
