# Integration smoke run

On 2026-12-15 the LangChain integration and the MCP server each answered five questions about one API description, through a
free OpenRouter model. This is a smoke check that the plumbing works: five questions on one document are no measure of
how accurate either integration is.

- model: `nvidia/nemotron-3-ultra-550b-a55b:free`, through OpenRouter as `init_chat_model("openrouter:<id>")` with
  `langchain-openrouter` (not in the lock, added with `uv run --with`)
- document: Apache Airflow 2.5.3 stable REST API, OpenAPI 3.0.3, 145 KB of YAML, 50 paths
  (`eval/corpus/data/w-guru/apache.org__airflow__2.5.3__openapi.yaml`), built with `OpenAPI30Retriever`
- script: `scripts/smoke_integrations.py`; full transcript: [integration-smoke-transcript.md](integration-smoke-transcript.md)
- an earlier try with `z-ai/glm-5.3:free` stopped on the provider's 429 (rate limit) before its first answer; the model was
  swapped, nothing else changed. A first rerun through `langchain-openrouter` hung because the script gave the request
  timeout in seconds where that client takes milliseconds; the script was fixed and run again. No paid model was used, and
  the key's usage figure was the same before and after the run.

## What was checked

The five questions have answers read off the document by hand: the method, path and body of the clear-a-DAG-run operation;
the status code of a successful pool deletion; the read-only fields of `Pool`; the security schemes the document defines; and the
query parameter that filters DAG runs by state, with whether it repeats.

| integration | the model called jsonrag's tools |
|---|---|
| LangChain `RetrieverMiddleware` (default `hybrid` preset) | 2 of 5 questions (3 calls: `expand_ref` twice, `search` once) |
| MCP server over stdio, tools handed to the same model | 5 of 5 questions (2 or 3 calls each: `retrieve`, `find_operations` or `search_text`, then `get_operation`, `search` or `expand_ref`) |

The transcript puts a keyword hint beside each answer; it is for the reader and is no grade.

In the LangChain run the middleware runs `retrieve` itself for each question and puts the Context before the model, so all five
questions went through the retriever; three were answered from that Context with no tool call of the model's own. In the MCP run the model
had to call the tools. Each run had one call returned as an error, on the security schemes question: `expand_ref` on
`#/components/securitySchemes` is refused, because the tool expands components that operations refer to by `$ref` and
security schemes are named in `security` lists instead. The refusal lists the nearest ids, and the model went on with
`search` and answered from its result. The transcript counts the calls returned as an error under each question. The MCP client was the `mcp` Python client; the
tool loop was a plain one written for the script, not an agent framework.

The MCP server loaded a saved build of the document (built once, before either half ran), so the run built the
embeddings once, which took a few minutes on CPU.

## Outcome

Both integrations worked: the model called the tools, got answers back through them, and used those answers. Five questions on one
document check that the plumbing works and are no measure of accuracy.
