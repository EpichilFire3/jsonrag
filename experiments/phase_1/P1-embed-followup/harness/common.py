"""Shared harness code: P1's corpus, scopes, builds and cells, imported read-only from the main repo, and the three
embedding models' cache identities. Run every harness script with the main repo's interpreter:
    /home/sahil/projects/jsonrag/.venv/bin/python harness/<script>.py
"""

import hashlib
import json
import os
import sys
from pathlib import Path

MAIN = Path(os.environ.get("MAIN_REPO", "/home/sahil/projects/jsonrag"))
SUB = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
for extra in (MAIN / "src", MAIN / "eval/src", MAIN / "experiments/phase_1/P1-retrieval/src"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))
sys.path.insert(0, str(SUB / "harness"))
sys.path.insert(0, str(SUB / "arms" / "nomic"))

from jsonrag.embedding_cache import FileEmbeddingCache, make_cache_key  # noqa: E402
from jsonrag.loader import load  # noqa: E402
from jsonrag.openapi import OpenApiAdapter  # noqa: E402
from jsonrag_eval.queries import Query, load_queries  # noqa: E402
from jsonrag_eval.scoring import stratify  # noqa: E402
from p1_retrieval.contracts import Cell  # noqa: E402
from p1_retrieval.indexes import Build, Piece  # noqa: E402

CACHE_ROOT = Path("~/.cache/jsonrag/embeddings").expanduser()
CORPUS = MAIN / "eval/corpus/data"

BGE = ("BAAI/bge-small-en-v1.5", "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a", 512)
NOMIC = ("nomic-ai/nomic-embed-text-v1.5", "e9b6763023c676ca8431644204f50c2b100d9aab", 8192)
LARGE = ("openai/text-embedding-3-large", "openrouter-api", 8191)
MODELS = {"bge-small": BGE, "nomic": NOMIC, "3-large": LARGE}

WORKLOADS = ("w-guru", "w-soc", "w-big", "w-rest")
OPEN_WORKLOADS = ("w-guru", "w-soc", "w-big")


def cell(spec: str) -> Cell:
    """A cell from P1's notation unit.E.H.retriever.filter."""
    partition, text, crumb, retriever, filt = spec.split(".")
    return Cell(partition=partition, embedded_text=text, breadcrumb=crumb, retriever=retriever, filter=filt)


# The card's seven cells. Cell 2 is not a P1 Cell; it is composed from two members (see score.py).
CELLS = {
    1: "operation.terse.long.hybrid.off",
    2: "FALLBACK",
    3: "operation.terse.none.hybrid.off",
    4: "operation.descriptive.none.dense.off",
    5: "operation.full.none.dense.off",
    6: "operation.full.long.dense.off",
    7: "operation.multi-view.none.dense.off",
}
FALLBACK_DENSE = "operation.terse.none.hybrid.off"  # the dense member's build: terse text, H none
FALLBACK_BM25 = "operation.terse.long.hybrid.off"  # the BM25 member's build: terse text, H long
# bm25-default alone on terse.long texts (the naive arm).
NAIVE = "operation.terse.long.bm25-default.off"


def builds_for(cells: list[str]) -> list[Build]:
    return list(dict.fromkeys(Build.of(cell(c)) for c in cells))


# Builds whose texts a dense member embeds, over the seven cells.
DENSE_BUILDS = builds_for(
    [CELLS[1], CELLS[3], CELLS[4], CELLS[5], CELLS[6], CELLS[7]]
)  # cell 2's dense member is cell 3's build


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class Corpus:
    """One workload as P1's run reads it, restricted to the card's rows: for W-GURU the decision set (own-scope queries on
    documents with more than 10 operations), otherwise every query. Each query searches its own scope."""

    def __init__(self, workload: str):
        self.workload = workload
        root = CORPUS / workload
        queries = load_queries(workload, root.parent)
        graphs = {}
        for file in sorted({file for query in queries for file in query.scope}):
            source = load(root, file)
            graphs[file] = OpenApiAdapter(root).build(source.document, source.uri, source.sha256)
        counts = {file: sum(unit.type == "operation" for unit in graph.units) for file, graph in graphs.items()}
        operations = {q.doc: sum(counts[file] for file in q.scope) for q in queries}
        if workload == "w-guru":
            queries = [q for q in queries if operations[q.doc] > 10]
            used = {file for q in queries for file in q.scope}
            graphs = {file: graph for file, graph in graphs.items() if file in used}
        documents = {file: graph.resolve("") for file, graph in graphs.items()}
        self.queries: list[Query] = queries
        self.graphs = graphs
        self.operations = operations
        self.strata = {q.id: stratify(q, documents) for q in queries}
        self.n_operations = sum(counts[file] for file in graphs)

    def scopes(self) -> dict[tuple[str, ...], list[Query]]:
        grouped: dict[tuple[str, ...], list[Query]] = {}
        for query in self.queries:
            grouped.setdefault(query.scope, []).append(query)
        return grouped

    def pieces(self, build: Build) -> dict[str, Piece]:
        return {file: Piece(build, graph, 224) for file, graph in self.graphs.items()}

    def doc_texts(self, build: Build) -> list[str]:
        """Every text a dense member embeds for this build, in order (duplicates kept)."""
        return [t for piece in self.pieces(build).values() for entry in piece.texts for t in entry]


def cache() -> FileEmbeddingCache:
    return FileEmbeddingCache(CACHE_ROOT)


class _Key:
    """A cache identity as an object with model and revision, which make_cache_key reads."""

    def __init__(self, model: str, revision: str):
        self.model, self.revision = model, revision


def keys_for(model: str, texts, mode: str, clip=None):
    model_name, revision, _ = MODELS[model]
    ident = _Key(model_name, revision)
    return [make_cache_key(ident, mode, clip(t) if clip else t) for t in texts]


def read_key(name: str) -> str:
    for line in Path("~/.config/jsonrag/keys.env").expanduser().read_text().splitlines():
        key, _, value = line.partition("=")
        if key.strip() == name:
            return value.strip().strip("\"'")
    raise KeyError(name)


def write_jsonl(path: Path, rows) -> None:
    with open(path, "w") as out:
        for row in rows:
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
# Edit: `json-rag -> jsonrag for consistency`
