"""The documents of the render-time check (the P2-assembly spec, Addendum 9, the technical constraint on render time):
per W-BIG document, the operation with the most inline-stub minified o200k_base tokens in stage 2a's estimator sample,
pinned by id, and a reduced copy of the document holding that operation and only the components it reaches, so the
check renders it without the full corpus. Rewrites the copies from the corpus:

    python -m p2_assembly.render_time <corpus directory>

The copies are derived from third-party documents, so they are never committed: they live under the gitignored
corpus directory, in render_time/, and are built from the corpus when it is present (`ensure_copies`).
"""

import gzip
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import cast, get_args
from urllib.parse import unquote

from pydantic import JsonValue

from jsonrag.contracts import UnitGraph
from jsonrag.loader import load
from jsonrag.openapi import OpenApiAdapter
from jsonrag.pointers import resolve, unescape
from p2_assembly.ceiling import draw_sample
from p2_assembly.operation import JsonObject, Policy, render_operation



def find_corpus_directory() -> Path:
    """eval/corpus/data under the main checkout, the parent of git's common directory, so a worktree reads the corpus
    its main checkout holds; under this checkout when git cannot say where that is."""
    checkout = Path(__file__).parents[5]
    try:
        common = subprocess.run(
            ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
            cwd=checkout,
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return checkout / "eval" / "corpus" / "data"
    return Path(common).parent / "eval" / "corpus" / "data"


CORPUS = find_corpus_directory()
COPIES = CORPUS / "render_time"
BUILD_COMMAND = "uv run python -m p2_assembly.render_time eval/corpus/data"
# Chosen by find_heaviest_sampled on the corpus eval/corpus/sources.lock.json pins (inline-stub minified: 19,385,
# 43,223 and 255,797 tokens); main refuses a corpus whose heaviest sampled operation is another.
PINNED = {
    "github_api.github.com.json": "github_api.github.com.json#/paths/~1orgs~1{org}~1repos/post",
    "kubernetes_swagger.json": (
        "kubernetes_swagger.json#/paths/~1api~1v1~1namespaces~1{namespace}~1pods~1{name}~1ephemeralcontainers/patch"
    ),
    "stripe_spec3.json": "stripe_spec3.json#/paths/~1v1~1customers~1{customer}~1balance_transactions~1{transaction}/get",
}


def find_heaviest_sampled(graph: UnitGraph) -> str:
    """The operation of the estimator's sample (draw_sample over every operation) whose inline-stub minified render
    has the most o200k_base tokens; an over-cap render, with no count, is never the heaviest."""
    tokens = {
        operation: render_operation(graph, operation, "inline-stub")["minified"].tokens or 0
        for operation in draw_sample([unit.id for unit in graph.units if unit.type == "operation"])
    }
    return max(tokens, key=lambda operation: tokens[operation])


def _add_reached(document: JsonObject, node: JsonValue, kept: set[str]) -> None:
    """Add the pointer of the component every local reference in node names, then of those it reaches in turn. A
    component is three tokens under components (OpenAPI 3) and two elsewhere (Swagger 2.0's definitions, parameters
    and responses). A dangling reference adds nothing, so it dangles in the copy as it does in the document."""
    if isinstance(node, list):
        for item in node:
            _add_reached(document, item, kept)
        return
    if not isinstance(node, dict):
        return
    for key, value in node.items():
        if not (key == "$ref" and isinstance(value, str) and value.startswith("#/")):
            _add_reached(document, value, kept)
            continue
        tokens = unquote(value[1:]).split("/")
        component = "/".join(tokens[: 4 if tokens[1] == "components" else 3])
        if component in kept:
            continue
        try:
            target = resolve(document, component)
        except LookupError:
            continue
        kept.add(component)
        _add_reached(document, target, kept)


def reduce_document(document: JsonObject, operation: str) -> JsonObject:
    """The document's version and info, the operation under its path with the path-level parameters, and every
    component the two reach. The operation keeps its id, since the copy is read under the document's own name."""
    pointer = operation.partition("#")[2]
    item = cast(JsonObject, resolve(document, pointer.rpartition("/")[0]))
    kept_keys = (pointer.rpartition("/")[2], "parameters")
    reduced: JsonObject = {key: document[key] for key in ("openapi", "swagger", "info") if key in document}
    reduced["paths"] = {unescape(pointer.split("/")[2]): {key: item[key] for key in kept_keys if key in item}}
    kept: set[str] = set()
    _add_reached(document, reduced["paths"], kept)
    for component in sorted(kept):
        *parents, name = (unescape(token) for token in component.split("/")[1:])
        target = reduced
        for part in parents:
            target = cast(JsonObject, target.setdefault(part, {}))
        target[name] = resolve(document, component)
    return reduced


def load_copy(name: str) -> UnitGraph:
    """The unit graph of a document's reduced copy, with the document's own name as its uri, so the pinned id names
    the operation in it. Reads nothing from the corpus."""
    raw = gzip.decompress((COPIES / f"{name}.gz").read_bytes())
    return OpenApiAdapter().build(json.loads(raw), name, hashlib.sha256(raw).hexdigest())


def ensure_copies() -> bool:
    """Whether every pinned document's copy is present, a missing one built from the corpus when the corpus is
    present. False when a copy is missing and the corpus is not there to build it from: the caller skips, naming
    BUILD_COMMAND."""
    if all((COPIES / f"{name}.gz").exists() for name in PINNED):
        return True
    if not (CORPUS / "w-big").is_dir():
        return False
    main(CORPUS)
    return True


def main(corpus: Path) -> None:
    """Write each pinned document's reduced copy, after checking the pin is still its heaviest sampled operation. The
    copy is then read back and must render the operation as the document does under every policy: a component the
    reduction missed would leave the check timing a smaller render than the run makes."""
    workload = corpus / "w-big"
    for name, pinned in PINNED.items():
        source = load(workload, name)
        graph = OpenApiAdapter(workload).build(source.document, source.uri, source.sha256)
        heaviest = find_heaviest_sampled(graph)
        if heaviest != pinned:
            raise SystemExit(f"{name}: the heaviest sampled operation is {heaviest}, not the pinned {pinned}")
        text = json.dumps(reduce_document(cast(JsonObject, source.document), pinned), separators=(",", ":"))
        COPIES.mkdir(parents=True, exist_ok=True)
        # mtime 0, so a rewrite from an unchanged corpus leaves the bytes as they are.
        (COPIES / f"{name}.gz").write_bytes(gzip.compress(text.encode(), mtime=0))
        copy = load_copy(name)
        for policy in get_args(Policy):
            if (
                render_operation(copy, pinned, policy)["minified"]
                != render_operation(graph, pinned, policy)["minified"]
            ):
                raise SystemExit(f"{name}: the copy written renders {policy} unlike the document")
        print(f"{name}\t{pinned}\t{len(text):,} bytes")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
