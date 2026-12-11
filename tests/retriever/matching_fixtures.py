"""What the default matching tests share: the fake embedders, the hand document whose lists are known, and the
experiment records' own list and user message for a document.

The embedder is the one external boundary. OrderEmbedder ranks operations in the order a test gives, so which results a
list holds, and which of them fit, is known by hand. RecordingEmbedder keeps the texts another embedder was asked for.

GROUNDS has 12 operations. Each text of n words of "hello" is n o200k_base tokens. In default renders, in tokens:

- dogwood: small. Its reference holds 5,000 and is left as a stub.
- cedar: 3,000 and a little, all but the little from its one reference.
- birch: 900 and a little; elm, fir and ginkgo: 1,400 and a little. None has a reference.
- reports: over the 4,000 cap before any reference is expanded, with 4,500 of its own.
- alder, hazel, ivy, juniper and maple: small.
"""

import hashlib
import re

import numpy as np
import tiktoken

from jsonrag.contracts import Segment
from jsonrag.embedding_cache import FileEmbeddingCache
from jsonrag.protocols import Embedder
from jsonrag_eval.pinned import Completion, Usage
from p1_retrieval.indexes import Embeddings
from p1_retrieval.texts import UnitText
from p3_agent.agent_task import run_agent_task, size_class_list
from p3_agent.spec_card import build_spec_card
from p3_agent.stage_3a import Choice
from p3_agent.tools import OperationIndex

O200K_BASE = tiktoken.get_encoding("o200k_base")
HEADING = re.compile(r"^[A-Z]+ (/\S+)$", re.MULTILINE)
QUERY = "Which call reports on the grounds"
# The lexical ranking as the slow-embed warning and the refusals name it, ranking="lexical", in either quote.
LEXICAL = re.compile(r"""ranking=["']lexical["']""")


def count(text):
    return len(O200K_BASE.encode_ordinary(text))


# Spec Behaviour 5: a list of two or more items carries `# N items` right after its opening, before its first item. The
# comment is read with whatever white space comes before it, and with the line break that ends it (a `#` comment runs
# to the end of its line), so the text left is the one written without the comment.
LIST_LENGTH = re.compile(r"(?<=\[)\s*# (\d+) items[ \t]*\n?")


def leave_out_list_lengths(text):
    """The text with every `# N items` comment that follows a list's opening left out."""
    return LIST_LENGTH.sub("", text)


def list_list_lengths(text):
    """The N of every `# N items` comment that follows a list's opening, in the order written."""
    return [int(length) for length in LIST_LENGTH.findall(text)]


def read_render(text, original_text, unit_id):
    """A product render or stub read against the experiment's text for it (spec Behaviour 1).

    The header line carries the unit's id, and where on the line is not fixed: the pair is whether the header begins
    with the experiment's header and holds the id, and the lines after the header with list lengths left out. For a
    one-line stub the header is the whole stub.
    """
    header, _, _body = original_text.partition("\n")
    first, _, rest = text.partition("\n")
    return (first.startswith(header) and unit_id in first, leave_out_list_lengths(rest))


def expect_render(original_text):
    """What read_render gives for a render that is the experiment's text with the id in its header."""
    return (True, original_text.partition("\n")[2])


def hello(words):
    return " ".join(["hello"] * words)


class OrderEmbedder(Embedder):
    """Every view of an operation has one vector, and the closer its path is to the front of the order, the closer that
    vector is to every query's. The path is read from the line "<METHOD> <path>" each view text holds; a text without
    one, or of a path outside the order, is last. The revision is the order's hash, so two orders never share a cached
    vector."""

    def __init__(self, paths):
        self._positions = {path: position for position, path in enumerate(paths, start=1)}
        self._revision = hashlib.sha1("\n".join(paths).encode()).hexdigest()

    @property
    def model(self):
        return "test/order-embedder"

    @property
    def revision(self):
        return self._revision

    @property
    def input_limit(self):
        return 512

    def count_tokens(self, texts, mode):
        return [len(text.split()) + 2 for text in texts]

    def embed(self, texts, mode):
        positions = [0 if mode == "query" else self._find_position(text) for text in texts]
        angles = 0.01 * np.array(positions, dtype=np.float64)
        return np.stack([np.cos(angles), np.sin(angles)], axis=1).astype(np.float32)

    def _find_position(self, text):
        heading = HEADING.search(text)
        last = len(self._positions) + 1
        return self._positions.get(heading.group(1), last) if heading else last


class RecordingEmbedder(Embedder):
    """Another embedder, with the (mode, texts) of every embed call kept in `calls`."""

    def __init__(self, embedder):
        self._embedder = embedder
        self.calls = []

    @property
    def model(self):
        return self._embedder.model

    @property
    def revision(self):
        return self._embedder.revision

    @property
    def input_limit(self):
        return self._embedder.input_limit

    def count_tokens(self, texts, mode):
        return self._embedder.count_tokens(texts, mode)

    def embed(self, texts, mode):
        self.calls.append((mode, list(texts)))
        return self._embedder.embed(texts, mode)

    def list_texts(self, mode):
        return [text for called, texts in self.calls if called == mode for text in texts]


def reference(name):
    return {"$ref": f"#/components/schemas/{name}"}


def read(operation_id, summary, *, words=0, schema=None):
    """A path item with one GET operation: its description n words of "hello", its 200 response the component named."""
    response = {"description": "Done"}
    if schema is not None:
        response["content"] = {"application/json": {"schema": reference(schema)}}
    operation = {"operationId": operation_id, "summary": summary, "responses": {"200": response}}
    if words:
        operation["description"] = hello(words)
    return {"get": operation}


GROUNDS = {
    "openapi": "3.0.3",
    "info": {"title": "Kennel Grounds", "version": "1.0.0"},
    "servers": [{"url": "https://grounds.example.test/v1"}],
    "paths": {
        "/alder": {
            "parameters": [{"$ref": "#/components/parameters/Region"}],
            **read("releaseDog", "Release a dog to its owner", schema="Dog"),
        },
        "/birch": read("listKennels", "List kennels with free places", words=900),
        "/cedar": read("readGroomingVisits", "Read the grooming visits of a dog", schema="Visit"),
        "/dogwood": read("fileIntake", "File an intake record", schema="Record"),
        "/elm": read("searchOwners", "Search the owners of a region", words=1400),
        "/fir": read("compareKennelPrices", "Compare kennel prices", words=1400),
        "/ginkgo": read("listVets", "List vets on call", words=1400),
        "/hazel": read("readDog", "Read one dog", schema="Dog"),
        "/ivy": read("countDogs", "Count the dogs in care"),
        "/juniper": read("bookGroomingVisit", "Book a grooming visit"),
        "/maple": read("readStatus", "Read the service status"),
        "/reports": read("readPlacementReport", "Read the yearly placement report", words=4500, schema="Dog"),
    },
    "components": {
        "parameters": {"Region": {"name": "region", "in": "query", "schema": {"type": "string"}}},
        "schemas": {
            "Dog": {"type": "object", "properties": {"name": {"type": "string"}, "owner": reference("Owner")}},
            "Owner": {"type": "object", "properties": {"email": {"type": "string"}}},
            "Visit": {"type": "string", "description": hello(3000)},
            "Record": {"type": "string", "description": hello(5000)},
        },
    },
}


def fill(document, operations):
    """The document with small operations added until it has the number given."""
    added = range(operations - len(document["paths"]))
    fillers = {f"/filler{number:03d}": read(f"readShelf{number:03d}", f"Read shelf {number:03d}") for number in added}
    return {**document, "paths": {**document["paths"], **fillers}}


# Ten results in rank order. The over-cap operation is in the last two.
WITHIN_THE_CAP = (
    "/dogwood",
    "/cedar",
    "/alder",
    "/birch",
    "/elm",
    "/fir",
    "/ginkgo",
    "/hazel",
    "/ivy",
    "/juniper",
)
OVER_CAP_AFTER_4500_TOKENS = (
    "/cedar",
    "/elm",
    "/reports",
    "/dogwood",
    "/alder",
    "/birch",
    "/fir",
    "/ginkgo",
    "/hazel",
    "/ivy",
)
OVER_CAP_THIRD = (
    "/alder",
    "/hazel",
    "/reports",
    "/elm",
    "/ivy",
    "/dogwood",
    "/cedar",
    "/birch",
    "/fir",
    "/juniper",
)


def find_pointer(path, method="get"):
    return f"/paths/{path.replace('~', '~0').replace('/', '~1')}/{method}"


def list_original_ids(paths):
    """The ids the experiment records give the GET operations of paths, in a graph of build_original_graph."""
    return [f"document#{find_pointer(path)}" for path in paths]


def write_original_views(graph):
    """The pointer of every operation of the graph and the three texts the retrieval experiment embedded for it."""
    builder = UnitText("multi-view", "none")
    return {
        unit.id.partition("#")[2]: builder.build(Segment(units=(unit.id,), leaf=None), graph)
        for unit in graph.units
        if unit.type == "operation"
    }


# The pairs the agent experiment ran with: 8,000 tokens either way.
CHOICES = (
    Choice(size_class="small", budget=8_000, rule="rank-greedy", is_fallback=False),
    Choice(size_class="large", budget=8_000, rule="equal-split", is_fallback=False),
)


def build_original_list(graph, paths):
    """The agent experiment's list for any query whose ranking is the GET operations of paths."""
    ranking = list_original_ids(paths)
    return size_class_list(graph, CHOICES, lambda _query: ranking)


class OneReplyModel:
    """The agent experiment's model boundary: keeps the messages it was sent and answers with an empty plan."""

    def __init__(self):
        self.messages = ()

    def call(self, messages, tag="", tools=()):
        self.messages = tuple(messages)
        return Completion(
            content='{"requests": []}',
            model="deepseek/deepseek-v4.1-flash",
            provider="DeepInfra",
            usage=Usage(prompt_tokens=12, output_tokens=3, reasoning_tokens=None, cost=0.25),
            tool_calls=(),
            finish_reason="stop",
            sent_at="2026-11-27T18:30:00+00:00",
            duration_seconds=0.5,
            attempts=1,
            from_cache=False,
        )


def write_original_message(graph, paths, cache_root):
    """The agent experiment's implicit user message for QUERY over the ranking given, without its final `Task:` line and
    the blank line before it."""
    model = OneReplyModel()
    index = OperationIndex(graph, Embeddings(OrderEmbedder(paths), FileEmbeddingCache(cache_root)))
    run_agent_task(
        model,
        "deepseek/deepseek-v4.1-flash",
        "implicit",
        "task-grounds-001",
        QUERY,
        index=index,
        card=build_spec_card(graph),
        build_list=build_original_list(graph, paths),
    )
    user = [message.content for message in model.messages if message.role == "user"]
    return user[-1].rpartition("\n\nTask:")[0]
