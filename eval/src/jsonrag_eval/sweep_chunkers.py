"""The standard pipeline's four chunkers, and the piece every rung hands to a ranker and a context.

A piece is what a context is assembled from: a chunk a schema-blind chunker cut, a unit a jsonrag segment holds whole, or
the stub of a unit that did not fit. It carries the pointers it covers, which the scorer reads, and its o200k_base
tokens, which the budget counts.

The fixed-window and recursive-JSON chunkers are copies of the experiment record's (p1_retrieval.chunkers), which this
package cannot import: that package depends on this one.
"""

import json
from collections.abc import Callable
from typing import Any, Literal, cast

from langchain_text_splitters import RecursiveCharacterTextSplitter, RecursiveJsonSplitter
from llama_index.core.node_parser import JSONNodeParser
from pydantic import JsonValue, TypeAdapter

from jsonrag.contracts import Frozen
from jsonrag.pointers import escape
from jsonrag.serialise import write
from jsonrag.tokens import count_tokens, load_encoding
from jsonrag_eval.locators import MinifiedText, StoredText, locate_chunk

Chunker = Literal["window", "recursive-json", "path-lines", "llamaindex-json", "recursive-text"]
CHUNKERS: tuple[Chunker, ...] = ("window", "recursive-json", "path-lines", "llamaindex-json")
CHUNK_SIZES = (256, 512)  # bge-base reads 512 tokens, so a larger chunk would be half unseen
# Run 1's standard default: LangChain's RAG tutorial splitter over the file as stored, sized in characters. It is no
# tuning candidate, so it stays out of CHUNKERS.
STORED_TEXT: Chunker = "recursive-text"
STORED_CHARS = 1_000
STORED_OVERLAP = 200


class Piece(Frozen):
    """`kind` decides what covering a pointer means: a `chunk` covers the pointers it names; a `unit` is a whole subtree,
    so it covers everything under its pointer too; a `stub` names its unit and holds no value."""

    document: str
    pointers: tuple[str, ...]
    text: str
    tokens: int
    kind: Literal["chunk", "unit", "stub"] = "chunk"


def _piece(document: str, pointers: tuple[str, ...], text: str) -> Piece:
    return Piece(document=document, pointers=pointers, text=text, tokens=count_tokens(text))


def cut_windows(name: str, document: JsonValue, size: int) -> list[Piece]:
    """Consecutive windows of size o200k_base tokens of the minified document, each covering the leaves it touches."""
    minified = MinifiedText(document)
    encoding = load_encoding()
    tokens = encoding.encode_ordinary(minified.text)
    starts = encoding.decode_with_offsets(tokens)[1][::size]
    spans = zip(starts, [*starts[1:], len(minified.text)], strict=True)
    return [_piece(name, minified.locate(start, end), minified.text[start:end]) for start, end in spans if start < end]


_CHUNKS = TypeAdapter(list[dict[str, JsonValue]])


class _TokenSplitter(RecursiveJsonSplitter):
    """LangChain's splitter measuring o200k_base tokens, where it counts the characters of ASCII-escaped JSON."""

    @staticmethod
    def _json_size(data: dict[str, Any]) -> int:
        return count_tokens(json.dumps(data, ensure_ascii=False))


def split_recursive_json(name: str, document: JsonValue, size: int) -> list[Piece]:
    """The stock splitter's chunks (a top-level list is split as LangChain does with convert_lists on), each covering its
    key paths. A chunk can exceed size: the splitter does not count the ancestor keys it nests a value in. A scalar
    document has no keys to split at, and the splitter refuses it."""
    if not isinstance(document, dict | list):
        raise ValueError(  # noqa: TRY004  the contract names ValueError, not TypeError
            f"{name} is not a JSON object or array, so recursive-json has no keys to split at"
        )
    # split_json annotates a dict but converts a top-level list to one first when convert_lists is on.
    splitter_input = cast(dict[str, JsonValue], document)
    chunks = _CHUNKS.validate_python(_TokenSplitter(max_chunk_size=size).split_json(splitter_input, convert_lists=True))
    return [_piece(name, locate_chunk(chunk, document), json.dumps(chunk, ensure_ascii=False)) for chunk in chunks]


def _scalar_leaves(node: JsonValue, pointer: str = "") -> list[tuple[str, JsonValue]]:
    if isinstance(node, dict):
        return [leaf for key, value in node.items() for leaf in _scalar_leaves(value, f"{pointer}/{escape(key)}")]
    if isinstance(node, list):
        return [leaf for index, value in enumerate(node) for leaf in _scalar_leaves(value, f"{pointer}/{index}")]
    return [(pointer, node)]


def _flat_leaves(node: JsonValue, pointer: str = "") -> list[tuple[str, JsonValue]]:
    """The leaves as the product's flat-paths writer walks them: an empty object or array is a leaf, the root's pointer is
    empty."""
    if isinstance(node, dict) and node:
        return [leaf for key, value in node.items() for leaf in _flat_leaves(value, f"{pointer}/{escape(key)}")]
    if isinstance(node, list) and node:
        return [leaf for index, value in enumerate(node) for leaf in _flat_leaves(value, f"{pointer}/{index}")]
    return [(pointer, node)]


def _pack(name: str, lines: list[tuple[str, str]], size: int) -> list[Piece]:
    """Consecutive (pointer, line) pairs packed into chunks of at most size tokens; a line over size is a chunk alone."""
    chunks: list[list[tuple[str, str]]] = []
    used = 0
    for pointer, line in lines:
        tokens = count_tokens(line) + 1  # the newline
        if not chunks or used + tokens > size:
            chunks.append([])
            used = 0
        chunks[-1].append((pointer, line))
        used += tokens
    return [_piece(name, tuple(p for p, _ in chunk), "\n".join(line for _, line in chunk)) for chunk in chunks]


def flatten_path_lines(name: str, document: JsonValue, size: int) -> list[Piece]:
    """One `path: value` line per leaf as the product's flat-paths writes it (the path a JSON Pointer, the value as JSON
    so a string holding a newline stays on its line, an empty container a leaf), packed in document order."""
    return _pack(name, [(p, f"{p}: {write(v, 'minified')}") for p, v in _flat_leaves(document)], size)


def split_llamaindex_json(name: str, document: JsonValue, size: int) -> list[Piece]:
    """LlamaIndex's JSON node parser flattens a document to one line per scalar leaf (the keys down to it, then the
    value, joined by spaces, list positions dropped); the lines are packed in document order like path-lines. The parser
    gives no pointer, so each line takes the pointer of the leaf the same depth-first walk reaches."""
    # The parser's public method joins the lines with newlines, which a string value may hold.
    lines = list(JSONNodeParser()._depth_first_yield(document, 0, []))
    leaves = _scalar_leaves(document)
    return _pack(name, [(pointer, line) for (pointer, _), line in zip(leaves, lines, strict=True)], size)


def split_stored_text(name: str, text: str) -> list[Piece]:
    """RecursiveCharacterTextSplitter's chunks of the document's text as stored on disk (1,000 characters, overlap 200),
    each covering the leaves it touches."""
    located = StoredText(text, is_yaml=name.endswith((".yaml", ".yml")))
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=STORED_CHARS, chunk_overlap=STORED_OVERLAP, add_start_index=True
    )
    return [
        _piece(name, located.locate(start, start + len(chunk.page_content)), chunk.page_content)
        for chunk in splitter.create_documents([text])
        for start in [chunk.metadata["start_index"]]
    ]


CHUNKER_FUNCTIONS: dict[Chunker, Callable[[str, JsonValue, int], list[Piece]]] = {
    "window": cut_windows,
    "recursive-json": split_recursive_json,
    "path-lines": flatten_path_lines,
    "llamaindex-json": split_llamaindex_json,
}
