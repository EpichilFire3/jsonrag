"""Check whether Groq's and Gemini's free tiers accept the tool schemas of a retriever built on an open document.

    GROQ_API_KEY=... GEMINI_API_KEY=... uv run scripts/check_tool_schemas.py

The keys are read first. An API whose key is not set is named as skipped and the other is still checked; with neither
key set the script exits with one line that names both variables, before any download. Stripe's public OpenAPI
description, at the commit the corpus pins, is built with a stand-in embedder (the tool specs need the document, not its
vectors). Each API gets a call with no tool, the measured set, the schema set and every tool alone, through the
evaluation package's client factory, with one user message that asks for no tool call; a table of accepted, rejected
and no answer is printed, with the provider's own words for each refusal and each failure. Only a refusal of the
request is "rejected"; a rate limit, an outage or a tool call the model wrote badly is "no answer" and judges no
schema. A rejected schema is a fault of the core: nothing here rewrites one.
"""

import os
import sys
import tempfile
import urllib.request
from collections.abc import Sequence
from pathlib import Path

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
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
KEY_VARIABLES = {"groq": "GROQ_API_KEY", "gemini": "GEMINI_API_KEY"}
GROQ_MODEL = "openai/gpt-oss-20b"
GEMINI_MODEL = "gemini-2.5-flash"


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
    groups = {"no tools": (), "measured set": specs.measured, "schema set": specs.schema}
    groups |= {f"{spec.name} alone": (spec,) for spec in (*specs.measured, *specs.schema)}

    with tempfile.TemporaryDirectory() as directory:
        factory = ClientFactory("w-big", CostLog(Path(directory) / "cost.tsv", hard_cap=0.0001))
        routing = ProviderPreferences()
        clients: dict[str, ChatClient] = {}
        if keys["groq"]:
            clients["groq"] = factory.llm(provider="groq", api_key=keys["groq"], model=GROQ_MODEL, routing=routing)
        if keys["gemini"]:
            # A free tier reports no cost; a price of 0 lets the meter log the call at nothing instead of failing closed.
            clients["gemini"] = factory.llm(
                provider="other",
                api_key=keys["gemini"],
                model=GEMINI_MODEL,
                routing=routing,
                base_url=GEMINI_URL,
                price_per_token=0.0,
            )
        for api, client in clients.items():
            for group, members in groups.items():
                print(f"{api}\t{group}\t{try_tools(client, members)}")


if __name__ == "__main__":
    main()
