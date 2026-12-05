"""Check whether Groq's free tier and an OpenRouter free variant accept the tool schemas of an open document.

    GROQ_API_KEY=... OPENROUTER_API_KEY=... uv run scripts/check_tool_schemas.py

The keys are read first. An API whose key is not set is named as skipped and the other is still checked; with neither
key set the script exits with one line that names both variables, before any download. Stripe's public OpenAPI
description, at the commit the corpus pins, is built with a stand-in embedder (the tool specs need the document, not its
vectors). Each API gets a call with no tool, the measured set, the schema set and every tool alone, through the
evaluation package's client factory, with one user message that asks for no tool call; a table of accepted, rejected
and no answer is printed, with the provider's own words for each refusal and each failure. Only a refusal of the
request is "rejected"; a rate limit, an outage or a tool call the model wrote badly is "no answer" and judges no
schema. A rejected schema is a fault of the core: nothing here rewrites one.

The second API is `nvidia/nemotron-3-ultra-550b-a55b:free` on OpenRouter, through the factory's default address for
that provider. The document is open, so the factory's rule for restricted content does not apply. A free variant
reports a cost of 0, and the cost meter fails closed on any other: a reply priced above 0 stops the check with the
meter's own error, which is neither "rejected" nor "no answer". A free variant takes about 20 requests a minute, so
the check waits between its calls to that route; the Groq route's rate is unchanged.
"""

import os
import sys
import tempfile
import time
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
KEY_VARIABLES = {"groq": "GROQ_API_KEY", "openrouter": "OPENROUTER_API_KEY"}
GROQ_MODEL = "openai/gpt-oss-20b"
OPENROUTER_MODEL = "nvidia/nemotron-3-ultra-550b-a55b:free"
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
        factory = ClientFactory("w-big", CostLog(Path(directory) / "cost.tsv", hard_cap=NO_COST_CAP))
        routing = ProviderPreferences()
        clients: dict[str, ChatClient] = {}
        if keys["groq"]:
            clients["groq"] = factory.llm(provider="groq", api_key=keys["groq"], model=GROQ_MODEL, routing=routing)
        if keys["openrouter"]:
            clients["openrouter"] = factory.llm(
                provider="openrouter", api_key=keys["openrouter"], model=OPENROUTER_MODEL, routing=routing
            )
        for api, client in clients.items():
            for position, (group, members) in enumerate(groups.items()):
                if api == "openrouter" and position:
                    time.sleep(OPENROUTER_PAUSE_SECONDS)
                print(f"{api}\t{group}\t{try_tools(client, members)}")


if __name__ == "__main__":
    main()
