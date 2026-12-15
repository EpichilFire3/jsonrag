# Integration smoke run

On 2026-12-15 the LangChain integration and the MCP server each answered five questions about one API description, through a
free OpenRouter model. This is a smoke check that the plumbing works, not a score: five questions on one document say nothing
about how well either integration retrieves.

- model: `nvidia/nemotron-3-ultra-550b-a55b:free`, through OpenRouter's OpenAI-compatible endpoint with `langchain-openai`
  (not in the lock, added with `uv run --with`)
- document: Apache Airflow 2.5.3 stable REST API, OpenAPI 3.0.3, 145 KB of YAML, 50 paths
  (`eval/corpus/data/w-guru/apache.org__airflow__2.5.3__openapi.yaml`), built with `OpenAPI30Retriever`
- script: `scripts/smoke_integrations.py`; full transcript: [integration-smoke-transcript.md](integration-smoke-transcript.md)
- an earlier try with `z-ai/glm-5.3:free` stopped on the provider's 429 (rate limit) before its first answer; the model was
  swapped, nothing else changed. No paid model was used, and the key's usage figure was the same before and after the run.

## What was checked

The five questions have answers I read off the document by hand: the method, path and body of the clear-a-DAG-run operation;
the status code of a successful pool deletion; the read-only fields of `Pool`; the security schemes the document defines; and the
query parameter that filters DAG runs by state, with whether it repeats.

| integration | the model called jsonrag's tools | answers right |
|---|---|---|
| LangChain `RetrieverMiddleware` (default `hybrid` preset) | 1 of 5 questions (5 calls: `expand_ref`, `search`, `search_text`) | 5 of 5 |
| MCP server over stdio, tools handed to the same model | 5 of 5 questions (2 calls each: `retrieve`, then `get_operation`, `find_operations` or `search`) | 5 of 5 |

In the LangChain run the middleware runs `retrieve` itself for each question and puts the Context before the model, so all five
questions went through the retriever; four were answered from that Context with no tool call of the model's own. In the MCP run the model
had to call the tools, and every call came back with text and no error flag. The MCP client was the `mcp` Python client; the
tool loop was a plain one written for the script, not an agent framework.

The MCP server loaded a saved build of the document (built once by the LangChain half of the run), so the run built the
embeddings once, which took a few minutes on CPU.

## Outcome

Both integrations worked: the model called the tools, got answers back through them, and used those answers. The run gives no
score.
