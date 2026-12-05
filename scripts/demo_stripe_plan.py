"""Demo: a request plan for a task on Stripe's API, from any LangChain chat model.

    python -m jsonrag.download_metaschemas      # once, after installing
    uv run --with langchain-groq scripts/demo_stripe_plan.py groq:openai/gpt-oss-20b [--schema]
    uv run --with langchain-openrouter scripts/demo_stripe_plan.py openrouter:nvidia/nemotron-3-ultra-550b-a55b:free

The model is a LangChain model string, so its provider's package and key are the caller's: `langchain-groq` and
`GROQ_API_KEY` for the first line above, `langchain-openrouter` and `OPENROUTER_API_KEY` for the second. It fetches
Stripe's public OpenAPI description from a pinned commit of github.com/stripe/openapi and builds a retriever, which
takes about a minute with cached vectors and about 5 minutes without: a real application builds once at start-up.
It then runs one task with the plan prompt of the agent experiment and the reply key `requests`, and prints the plan
with the label that says how the reply was read. `--schema` adds the schema set of tools.
"""

import argparse
import json
import urllib.request

from langchain.agents import create_agent
from langchain.chat_models import init_chat_model

from jsonrag.integrations.langchain import RetrieverMiddleware
from jsonrag.openapi_retrievers import OpenAPI30Retriever

STRIPE_SPEC = (
    "https://raw.githubusercontent.com/stripe/openapi/6360907ca278d6aecff118df90167e94aaba1437/openapi/spec3.json"
)
PLAN_FORM = (
    '{"requests": [{"method": ..., "path": ..., "params": {"path_params": {...}, "query": {...}, "headers": {...}, '
    '"cookies": {...}}, "body": {...}}, ...]}'
)
PLAN_PROMPT = (
    "You turn a task about an API into the HTTP requests that carry it out. When you are done, reply with only a "
    f"JSON object of the form {PLAN_FORM}, "
    "one request for each operation the task needs, with every parameter and body field the task gives a value for."
)
TASK = "Create a customer named Jenny Rosen with the email jenny.rosen@example.com, then charge her 2000 US cents."


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("model", help="a LangChain model string, such as groq:openai/gpt-oss-20b")
    parser.add_argument("--schema", action="store_true", help="also give the model the schema set of tools")
    args = parser.parse_args()

    # Before the build, so a missing provider package or key fails at once, not after minutes of building.
    model = init_chat_model(args.model)
    with urllib.request.urlopen(STRIPE_SPEC, timeout=60) as response:
        retriever = OpenAPI30Retriever(response.read())
    # A free tier takes few tokens a minute (Groq's takes 8,000 for this model); without a budget the first request
    # is larger than that.
    middleware = RetrieverMiddleware(retriever, budget=2500, schema=args.schema, reply_key="requests")
    agent = create_agent(model, middleware=[middleware], system_prompt=PLAN_PROMPT)
    state = agent.invoke({"messages": [{"role": "user", "content": TASK}]})

    print(f"Task: {TASK}")
    print(json.dumps(state["jsonrag_reply"], indent=2))
    print(f"Read as: {state['jsonrag_reading']}")


if __name__ == "__main__":
    main()
