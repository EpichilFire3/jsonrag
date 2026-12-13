# Using jsonrag

How to install `jsonrag` and use it from Python, from a LangChain agent and from an MCP client. The README says what it is
and what was measured; this page says how to run it. How to write a retriever class for another format is in
[ADAPTERS.md](ADAPTERS.md).

## Build at start-up, never inside a request

A retriever is built once, when your program starts, and then asked many times. Building validates the document, forms its
units and embeds their texts, which takes 28.8 to 84.1 seconds with cached vectors and 5 to 13 minutes without, on the GitHub
and Stripe API descriptions of the evaluation corpus (warm builds of 28.8 and 84.1 seconds, measured again on 2026-12-04, and cold builds of 753.9 and 306.7
seconds, measured 2026-12-02, in [core-benchmark.md](research/jsonrag/core-benchmark.md)). A request handler that builds
makes every request wait that long.

The LangChain integration and the MCP server never build for you: the first takes a retriever you built, the second builds
once at its start or loads a saved build. For a large document, save the build after the first build and load it on later
starts ([Saved build](#saved-build)).

## Install

`jsonrag` needs Python 3.12. It is not on PyPI; install it from the Git address:

```
pip install "jsonrag @ git+https://github.com/EpichilFire3/jsonrag.git"
pip install "jsonrag[langchain] @ git+https://github.com/EpichilFire3/jsonrag.git"
pip install "jsonrag[mcp] @ git+https://github.com/EpichilFire3/jsonrag.git"
```

With uv: `uv add "jsonrag[langchain] @ git+https://github.com/EpichilFire3/jsonrag.git"`.

The extra `jsonrag[langchain]` requires `langchain>=1.5`, and `jsonrag[mcp]` requires `mcp>=2.3`. Importing `jsonrag` alone loads
neither. The package holds no chat-model client: a LangChain model comes from the provider package you choose
(`langchain-groq`, `langchain-openrouter` and so on), with that provider's key in your environment.

After installing, and before a shipped class is imported, run once:

```
python -m jsonrag.download_metaschemas
```

It fetches the third-party metaschemas the shipped classes use, each from a fixed HTTPS address, keeps a file only when its
sha256 is the pinned one, and writes them to `~/.cache/jsonrag/metaschemas`. A second run makes no request. A shipped
class whose metaschema is missing or changed fails with an error that names this command.

## The embedding model

The first build downloads the embedding model, `BAAI/bge-base-en-v1.5` at a pinned revision, from Hugging Face into the Hugging
Face cache (`~/.cache/huggingface`). Of its files the library reads the ONNX model (`onnx/model.onnx`, 435,811,539 bytes, about 416 MiB), the
tokenizer and the config. The model is under the MIT licence. Later builds, and loading a saved build, use the cached
copy, and the model runs on your CPU: no text leaves the machine.

## The Python surface

```python
from pathlib import Path

from jsonrag import OpenAPI30Retriever

retriever = OpenAPI30Retriever(Path("stripe.json"))  # a Path, the document's text as a str, or a list of either
context = retriever.retrieve("refund a charge")      # the card, a blank line, the ranked units until the budget is full
print(context.text)
```

**Classes.** A retriever class is bound to one metaschema. `jsonrag` exports `OpenAPI30Retriever`, `OpenAPI31Retriever` and
`Swagger20Retriever`. Five more are bundled in `jsonrag.known_retrievers`: `CycloneDX15Retriever`, `FHIRR4Retriever`,
`KubernetesCRDV1Retriever`, `Postman21Retriever` and `SARIF210Retriever`. `FHIRR4Retriever` reads a FHIR R4 Bundle: its units
are the resources, each resource type its own unit type, a reference `<Type>/<id>` is an edge to that `<Type>` resource, and an
entry's `fullUrl` is context of its resource. A Bundle over the units cap needs `max_units`. A class for another format is made from its
metaschema with the derive command and codegen, described in [ADAPTERS.md](ADAPTERS.md).

**Building.** `Class(document, ...)` takes a `Path`, the document's text as a `str`, or a list of those (a document set, ranked together,
whose results are named `<document>#<pointer>`). A document that is not an instance of the class's metaschema is refused with
`DocumentRefused`, which lists every fault with the fix it proposes; pass the fixes you approve as `fixes=`. Other arguments:
`strict`, `embedder` (bge-base at a pinned revision by default, run locally), `cache_directory` (the shared embedding cache by
default), `budget` (a token cap on every Context), `ranking` (`"hybrid"`, the default, `"dense"` or `"lexical"`), `fusion_weight` (0.75, the default, or 0.5: the share of
the fused score that the dense order takes under `"hybrid"`), the settings of what a Context holds (`result_cap`: 10, 20, 40 or
`"until_full"`, the default; `division`: `"rank-greedy"` or `"equal-split"`, by default the size rule; `whole_document`: a
document that fits beside its card is the Context, on by default; `rest_unit`: everything outside every primary unit is one
more ranked unit, on by default; `query_card`: counts and value lists for the keys and values the query names, off by
default) and the limits `max_bytes`, `max_depth`,
`max_aliases` and `max_units`. `ranking="lexical"` orders units by bm25-ident alone: a build embeds nothing and loads no
embedding model (an `embedder` given with it is refused), and a query that shares no word with any unit's view text or lexical text returns no results. A build that must embed more than
256 texts logs one WARNING with the count, which names `ranking="lexical"`, because Python shows nothing below WARNING by
default and a long build looks like a hang. A document over `max_units` (13,524 by default) is refused, and the refusal states its unit count, the cap
and how to raise it.

**Asking.** `retrieve(query, budget=None, types=None)` returns a `Context`: `text` (what goes into a prompt), `tokens`, and
`results`, one `Match` per unit with its pointers, display name, score, text and `is_stub` and `is_pruned` flags (a document
that fits beside its card has no results: `whole` holds one `Match` for each document, at its root). `card` is the
document card, a short description of the document. The other calls are `get(pointer)`, `expand(pointer)`, `search(...)`,
`aggregate(...)`, `find_pointers(jsonpath)`, `search_options()` and `list_values(key)`. `skipped` lists the documents of a set that
were not recognised and `diagnostics` the coercions the build made. The same calls are offered to a model as tools:
`tool_specs()` gives each tool's name, description and JSON Schema, and `call_tool(name, arguments)` runs one. Both
default to the preset of seven tools (the four measured tools and aggregate, search and list_values); `schema=True` asks for
the whole schema set (ten tools with the four), and `call_tool` answers get, expand and search_options only then.

Every argument that takes a key also takes a place, `<owner>.<key>`, which covers every path into the owner, or a long
name, which selects one path: the metaschema's property names from the unit's type down to the key
(`operation.requestBody.content.*.schema.type`), a key the document chooses written `*`, no list positions, and a path
that re-enters a definition restarting from it (`Schema.type`). When a long name is also a place, the place wins.
`search_options()` lists the long names of a place that has several. A place the mapping lists in `datetime_places` holds
ISO 8601 dates and times: a `range` filter compares them as instants (a value written to less than full precision, such
as `2020-05`, is a period that matches a range it overlaps; a value with no offset is UTC), `aggregate` orders them as
instants in `min`, `max` and percentiles, and `group_by="day"`, `"month"` or `"year"` groups a datetime `group` by the date
as written in the value's own offset. A value coarser than the group is in no group.

## The LangChain integration

`jsonrag.integrations.langchain` turns a built retriever into an agent for any LangChain chat model. It reaches the retriever
only through `retrieve`, `tool_specs`, `call_tool` and the card, so it serves every retriever class alike.

```python
from pathlib import Path

from langchain.agents import create_agent
from jsonrag import OpenAPI30Retriever
from jsonrag.integrations.langchain import RetrieverMiddleware

retriever = OpenAPI30Retriever(Path("stripe.json"))                 # build once, at start-up
agent = create_agent("groq:openai/gpt-oss-20b", middleware=[RetrieverMiddleware(retriever)])
result = agent.invoke({"messages": [{"role": "user", "content": "How do I refund a charge?"}]})
```

For each model call the middleware replaces the latest human message, for that call only, with the Context of its text, a blank
line, `Task: ` and the text, and appends a short hint to the system prompt. The conversation's stored messages keep the bare
message and earlier human messages are sent bare. This is the layout the agent experiment
[P3](experiments/p3-agent.md) measured.

| argument | default | meaning |
|---|---|---|
| `preset` | `"hybrid"` | `"hybrid"` gives the Context and seven tools (the four measured tools and aggregate, search and list_values); `"implicit"` gives the Context only |
| `schema` | `False` | add the whole schema set of tools (get, expand and search_options besides the three of the preset; it is refused with `"implicit"`, which has no tools) |
| `tool_call_limit` | `15` | the retriever's tools answer at most this many calls per user turn; later calls are answered "No more tool calls will be answered. Reply with your answer now." and the tools are withdrawn for the rest of the turn |
| `reply_key` | none | read the final reply with the repair parser under this key |
| `budget` | none | the token budget of each Context |
| `types` | none | the primary unit types to rank, when only some are wanted |
| `gate` | always yes | a callable from the messages to yes or no, asked once per human message; on no the document card is sent in the Context's place |

With a `reply_key`, the returned state gains `jsonrag_reply` (the parsed object, or `None`) and `jsonrag_reading`, a label for how
the reply was read (`"unparseable"`, `"prose only"` and `"no reply"` give no object). The integration adds no output instruction
of its own: the reply's form is what your system prompt asks for. Override `read_query` to rewrite a follow-up before it is
searched. The middleware works under `invoke` and `ainvoke`, and serialises its calls on one retriever with a lock, because
LangChain runs the parallel tool calls of one turn on threads and the retriever is not stated safe under concurrent calls.

Two more pieces are public. `retriever_tools(retriever, schema=False)` makes the LangChain tools alone, for an agent you assemble
without the middleware. `DocumentRetriever(retriever, budget=None)` is a LangChain retriever: a query returns one `Document` per
result, in rank order, with the result's pointers, display name, score, token count and stub, pruned and whole-document flags
as metadata (a document that fits beside its card comes back whole, one `Document` for each document); `card` holds the
document card.

Not affiliated with or endorsed by LangChain, Inc.

## Saved build

```python
retriever = OpenAPI30Retriever(Path("stripe.json"))  # slow: once
retriever.save("stripe.build.zip")                  # refuses a path that exists

retriever = OpenAPI30Retriever.load("stripe.build.zip")   # starts in seconds, builds nothing
```

A saved build is one zip of plain parts (JSON, text, NumPy arrays and SQLite bytes) that holds what the build filled: the
documents, their unit graphs, default renders and leaf tables, the view texts and their vectors, the card, the skipped list and the
diagnostics. It is written beside the target and renamed, so a stopped save leaves no partial file. Loading parses, validates and
embeds no document, and runs no code from the file, which holds no pickle. `load` takes the same `embedder`, `cache_directory`,
`budget` and `ranking` arguments as the constructor, and answers every call as the saved retriever did. A build made with
`ranking="lexical"` holds no vectors: a `load` that names no ranking ranks as the build did, so it loads as lexical with no embedding model, and any other ranking named is refused before an embedding model is loaded.
A hybrid or dense build loaded with `ranking="lexical"` loads no model and leaves its saved vectors unused.

`load` raises `SavedBuildRefused` (from `jsonrag.saved_build`) and never builds when the file is stale, naming what differs: the
file format version, the `jsonrag` version (compared exactly while it is below 1.0), the class's mapping or metaschema hash, or
the embedder's model and revision. It also refuses a part that is missing, unreadable or whose sha256 differs from the manifest's,
naming the part. `save` refuses an embedder that declares no model or no revision, because the file records them.

A saved build is readable by the account that saved it alone: the file is made with mode 0600. A server that runs as another
account needs the build saved by that account, or the file's mode widened by hand (`chmod g+r`, or `chmod o+r` for any account),
and its directory open to that account.

Measured 2026-12-04 ([core-benchmark.md](research/jsonrag/core-benchmark.md)): a load, the embedder's load included, took
3.0 seconds for the GitHub API description and 1.7 seconds for Stripe's, against 28.8 and 84.1 seconds for a build with cached
vectors on the same run. The files were 203.8 MiB and 131.2 MiB. Since 2026-12-05 a leaf table is saved without its four
secondary indexes, which made them 191.7 MiB and 123.4 MiB in a measurement that day, and `load` builds the indexes. The layout inside the zip is in
[ARCHITECTURE.md](ARCHITECTURE.md).

## The MCP server

`jsonrag.integrations.mcp` serves one retriever over stdio to a client that only calls tools.

```
python -m jsonrag.integrations.mcp <Class> <document or saved build> [--schema-tools] [--budget TOKENS]
```

`<Class>` is a bare name, looked up among the classes `jsonrag` exports and the five bundled ones, or `module:Class`, which is
imported (the second form names a class you generated). The class is always named by you and never guessed from the document.
The second argument is told apart by its content, not its extension: a zip that holds a manifest is a saved build and is loaded;
anything else is a document and is built, after one line on stderr that says so. Save first for a large document, because a
client may give up on a server that takes minutes to start. Two documents are two server entries in the client's
configuration.

The server offers a `retrieve` tool, which takes a query and nothing else and returns the Context's text, and the preset's seven
tools (the four measured tools, and search, aggregate and list_values); `--schema-tools` adds get, expand and
search_options and `--budget` sets the budget of every Context. Its instructions say first that
`retrieve` is to be called first, then give the document card. A tool call that fails comes back with the retriever's own error
text and the protocol's error flag set. If the load, the build or the class name is refused, the server does not start and the
error it ends with is the refusal's.

For a client that reads a JSON configuration:

```json
{
  "mcpServers": {
    "stripe": {
      "command": "python",
      "args": ["-m", "jsonrag.integrations.mcp", "OpenAPI30Retriever", "stripe.build.zip"]
    }
  }
}
```

In Claude Code the same entry is `claude mcp add stripe -- python -m jsonrag.integrations.mcp OpenAPI30Retriever stripe.build.zip`.

## Demo scripts

Two scripts in `scripts/` run an agent end to end on a model string of your choice, with the provider's package and key
yours. Both print their usage text with `--help`, and both need `python -m jsonrag.download_metaschemas` run first; neither runs
it for you.

- `scripts/demo_stripe_plan.py` fetches Stripe's public OpenAPI description from a pinned commit, builds a retriever, asks for a
  request plan with the reply key `requests` and prints the plan and how it was read. `--schema` adds the schema set.
- `scripts/demo_sbom_question.py` does the same with `CycloneDX15Retriever` on a public SBOM, asks one plain question and prints
  the answer.

The integration is the same in both.

## Running the tests

```
uv run pytest -n auto
```

This runs the whole suite, in at most two worker processes (the root pytest config caps them, because a worker can take
about 4.5 GB). Plain `uv run pytest` runs it in one process, and `uv run pytest tests/docs` runs one folder. The suite
needs no network and does not read the evaluation corpus or download the embedding model. The tests that do are marked
`realdata` and are opt-in: they are left out of every run unless it passes `--realdata`, for example
`uv run pytest --realdata -m realdata`. That tier needs the corpus fetched into `eval/corpus/data` and the model above in the cache.
