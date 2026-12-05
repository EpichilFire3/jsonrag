"""Demo: one plain question about a CycloneDX SBOM, from any LangChain chat model.

    python -m jsonrag.download_metaschemas      # once, after installing
    uv run --with langchain-groq scripts/demo_sbom_question.py groq:openai/gpt-oss-20b

The model is a LangChain model string, so its provider's package (here `langchain-groq`) and key (`GROQ_API_KEY`) are
the caller's. It fetches a public SBOM from a pinned commit of github.com/CycloneDX/bom-examples, builds a
`CycloneDX15Retriever` on it and asks one question with no plan prompt and no reply key, then prints the answer.
"""

import argparse
import urllib.request

from langchain.agents import create_agent
from langchain.chat_models import init_chat_model

from jsonrag.integrations.langchain import RetrieverMiddleware
from jsonrag.known_retrievers import CycloneDX15Retriever

SBOM = (
    "https://raw.githubusercontent.com/CycloneDX/bom-examples/7d9172d00c88c05a8f1ccb90589d111870fc9d86/"
    "SBOM/cern-lhc-vdm-editor-e564943/bom.json"
)
QUESTION = "Which version of string_decoder does this SBOM list, and what does that component do?"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("model", help="a LangChain model string, such as groq:openai/gpt-oss-20b")
    args = parser.parse_args()

    # Before the build, so a missing provider package or key fails at once, not after minutes of building.
    model = init_chat_model(args.model)
    with urllib.request.urlopen(SBOM, timeout=60) as response:
        retriever = CycloneDX15Retriever(response.read())
    agent = create_agent(model, middleware=[RetrieverMiddleware(retriever)])
    state = agent.invoke({"messages": [{"role": "user", "content": QUESTION}]})

    print(f"Question: {QUESTION}")
    print(state["messages"][-1].text)


if __name__ == "__main__":
    main()
