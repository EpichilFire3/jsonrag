"""The card's two schema-blind baseline chunkers. Both cut chunks from the document's own text, never read a
unit graph, and emit hits directly, each with the minimal set of pointers its chunk covers."""

import json
from collections.abc import Iterable, Sequence
from typing import Any, NamedTuple

import tiktoken
from jsonrag.contracts import Hit
from jsonrag_eval.locators import MinifiedText, locate_chunk
from langchain_text_splitters import RecursiveJsonSplitter
from pydantic import JsonValue
from tokenizers import Tokenizer

O200K = tiktoken.get_encoding("o200k_base")
WINDOW_STEP = 32
MODEL_LIMIT = 512
MAX_EXCEEDING_SHARE = 0.05


class WindowCalibration(NamedTuple):
    size: int
    exceeding_share: float  # of the windows cut at size, those over the model's limit in bge tokens


def count_o200k_tokens(text: str) -> int:
    return len(O200K.encode(text, disallowed_special=()))


def _cut(text: str, size: int) -> list[tuple[int, int]]:
    """Character spans of consecutive windows of size o200k_base tokens, the last one shorter."""
    tokens = O200K.encode(text, disallowed_special=())
    starts = O200K.decode_with_offsets(tokens)[1][::size]
    return [(start, end) for start, end in zip(starts, [*starts[1:], len(text)], strict=True) if start < end]


def calibrate_window(documents: Iterable[JsonValue], bge: Tokenizer) -> WindowCalibration:
    """The largest size, in steps of 32 below the model limit, for which at most 5 percent of the documents'
    windows exceed the limit in bge tokens, special tokens included, as the model receives them."""
    texts = [MinifiedText(document).text for document in documents]
    bge.no_truncation()
    for size in range(MODEL_LIMIT, 0, -WINDOW_STEP):
        windows = [text[start:end] for text in texts for start, end in _cut(text, size)]
        exceeding = sum(len(encoding.ids) > MODEL_LIMIT for encoding in bge.encode_batch(windows))
        if exceeding <= MAX_EXCEEDING_SHARE * len(windows):
            return WindowCalibration(size, exceeding / len(windows))
    raise ValueError(f"no window size of at least {WINDOW_STEP} tokens keeps the exceeding share within bounds")


def cut_windows(name: str, document: JsonValue, size: int) -> list[Hit]:
    """Consecutive windows of the minified document, each covering the pointers of the leaves it touches."""
    minified = MinifiedText(document)
    return [
        Hit(document=name, pointers=minified.locate(start, end), text=minified.text[start:end])
        for start, end in _cut(minified.text, size)
    ]


class _TokenSplitter(RecursiveJsonSplitter):
    """LangChain's splitter measuring o200k_base tokens, where it counts the characters of ASCII-escaped JSON."""

    @staticmethod
    def _json_size(data: dict[str, Any]) -> int:
        return count_o200k_tokens(json.dumps(data, ensure_ascii=False))


def _count_leaves(node: JsonValue) -> int:
    return sum(_count_leaves(child) for child in node.values()) if isinstance(node, dict) and node else 1


def _divide(chunk: dict[str, Any], size: int) -> list[dict[str, Any]]:
    """A chunk over size cut at its keys until each piece fits or holds one value. The splitter does not count
    the ancestor keys it nests a value in, nor stops an oversized value joining the open chunk."""
    if _count_leaves(chunk) == 1 or count_o200k_tokens(json.dumps(chunk, ensure_ascii=False)) <= size:
        return [chunk]
    path, node = [], chunk
    while len(node) == 1:
        ((key, node),) = node.items()
        path.append(key)
    pieces = []
    for key, value in node.items():
        piece = {key: value}
        for ancestor in reversed(path):
            piece = {ancestor: piece}
        pieces += _divide(piece, size)
    return pieces


def split_recursive_json(name: str, document: JsonValue, size: int) -> list[Hit]:
    """The splitter's chunks with lists converted to index-keyed objects, each cut to size where it holds more
    than one value, each covering its key paths."""
    chunks = _TokenSplitter(max_chunk_size=size).split_json(document, convert_lists=True)
    return [
        Hit(document=name, pointers=locate_chunk(piece, document), text=json.dumps(piece, ensure_ascii=False))
        for chunk in chunks
        for piece in _divide(chunk, size)
    ]


def count_indivisible(hits: Sequence[Hit], size: int) -> int:
    """The recursive-json hits still over size, each one value the splitter cannot divide, for the runner to report."""
    return sum(count_o200k_tokens(hit.text) > size for hit in hits)
