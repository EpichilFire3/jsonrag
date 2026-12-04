"""Check whether Groq's and Gemini's free tiers accept the tool schemas of a retriever built on an open document.

    GROQ_API_KEY=... GEMINI_API_KEY=... uv run scripts/check_tool_schemas.py

Stripe's public OpenAPI description, at the commit the corpus pins, is built with a stand-in embedder (the tool specs
need the document, not its vectors). Each API gets a call with no tool, the measured set, the schema set and every tool alone, through the
evaluation package's client factory, with one user message that asks for no tool call; a table of accepted and
rejected is printed, with the provider's own words for each refusal. A rejected schema is a ticket against the core:
nothing here rewrites one.
"""

import os
import tempfile
import urllib.request
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag.protocols import Embedder
from jsonrag.remote import ProviderError, ProviderPreferences
from jsonrag.tools import ToolSpec
from jsonrag_eval.clients import ChatClient, ChatMessage, ClientFactory
from jsonrag_eval.clients import ToolSpec as WireTool
from jsonrag_eval.spend import CostLog

STRIPE_SPEC = (
    "https://raw.githubusercontent.com/stripe/openapi/6360907ca278d6aecff118df90167e94aaba1437/openapi/spec3.json"
)
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
GROQ_MODEL = "openai/gpt-oss-20b"
GEMINI_MODEL = "gemini-2.5-flash"


class StandInEmbedder(Embedder):
    """Names no model, so nothing is cached and every text embeds as a one."""

    model = ""
    revision = ""
    input_limit = 512

    def count_tokens(self, texts, mode):
        return [1] * len(texts)

    def embed(self, texts, mode):
        return np.ones((len(texts), 1), dtype=np.float32)


def try_tools(client: ChatClient, specs: Sequence[ToolSpec]) -> str:
    tools = [WireTool(name=spec.name, description=spec.description, parameters=spec.parameters) for spec in specs]
    try:
        client.call([ChatMessage(role="user", content="Say hello. Call no tool.")], tools=tools)
    except ProviderError as refusal:
        return "rejected: " + " ".join(str(refusal).split())
    return "accepted"


def main() -> None:
    with urllib.request.urlopen(STRIPE_SPEC, timeout=60) as response:
        specs = OpenAPI30Retriever(response.read(), embedder=StandInEmbedder()).tool_specs(measured=True, schema=True)
    # The first row is the control: a bad key or model fails it, and then no other row says anything about a schema.
    groups = {"no tools": (), "measured set": specs.measured, "schema set": specs.schema}
    groups |= {f"{spec.name} alone": (spec,) for spec in (*specs.measured, *specs.schema)}

    with tempfile.TemporaryDirectory() as directory:
        factory = ClientFactory("w-big", CostLog(Path(directory) / "cost.tsv", hard_cap=0.0001))
        routing = ProviderPreferences()
        # A free tier reports no cost; a price of 0 lets the meter log the call at nothing instead of failing closed.
        clients = {
            "groq": factory.llm(provider="groq", api_key=os.environ["GROQ_API_KEY"], model=GROQ_MODEL, routing=routing),
            "gemini": factory.llm(
                provider="other",
                api_key=os.environ["GEMINI_API_KEY"],
                model=GEMINI_MODEL,
                routing=routing,
                base_url=GEMINI_URL,
                price_per_token=0.0,
            ),
        }
        for api, client in clients.items():
            for group, members in groups.items():
                print(f"{api}\t{group}\t{try_tools(client, members)}")


if __name__ == "__main__":
    main()
