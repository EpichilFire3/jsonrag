"""The card's two schema-blind baseline chunkers. Both cut chunks from the document's own text, never read a
unit graph, and emit hits directly, each with the minimal set of pointers its chunk covers."""

import json
from collections.abc import Iterable, Sequence
from typing import Any, NamedTuple, cast

import tiktoken
from jsonrag_eval.locators import MinifiedText, locate_chunk
from langchain_text_splitters import RecursiveJsonSplitter
from pydantic import JsonValue, TypeAdapter

from jsonrag.contracts import Hit, InputMode
from jsonrag.protocols import Embedder

O200K = tiktoken.get_encoding("o200k_base")
WINDOW_STEP = 32
MAX_EXCEEDING_SHARE = 0.05


class WindowCalibration(NamedTuple):
    size: int
    exceeding_share: float  # of the windows cut at size, those over the embedder's input limit


def count_o200k_tokens(text: str) -> int:
    return len(O200K.encode(text, disallowed_special=()))


def _cut(text: str, size: int) -> list[tuple[int, int]]:
    """Character spans of consecutive windows of size o200k_base tokens, the last one shorter."""
    tokens = O200K.encode(text, disallowed_special=())
    starts = O200K.decode_with_offsets(tokens)[1][::size]
    return [(start, end) for start, end in zip(starts, [*starts[1:], len(text)], strict=True) if start < end]


# A tokenizer batch keeps every encoding alive at once: the 224,017 W-GURU leaf texts counted in one call ran this
# 7 GB machine out of memory, and calibrating W this way held 1.6 GB.
_COUNT_CHUNK = 1024


def count_tokens(embedder: Embedder, texts: Sequence[str], mode: InputMode) -> list[int]:
    """The embedder's own token counts, asked for a chunk at a time."""
    return [
        count
        for start in range(0, len(texts), _COUNT_CHUNK)
        for count in embedder.count_tokens(texts[start : start + _COUNT_CHUNK], mode)
    ]


def calibrate_window(documents: Iterable[JsonValue], embedder: Embedder) -> WindowCalibration:
    """The largest size, searched from the embedder's input limit down in steps of WINDOW_STEP, for which at
    most MAX_EXCEEDING_SHARE of the documents' windows exceed that limit in the embedder's own tokens, as it
    counts a document-side input."""
    texts = [MinifiedText(document).text for document in documents]
    if not texts:
        raise ValueError("no documents to calibrate the window size on")
    for size in range(embedder.input_limit, 0, -WINDOW_STEP):
        windows = [text[start:end] for text in texts for start, end in _cut(text, size)]
        exceeding = sum(count > embedder.input_limit for count in count_tokens(embedder, windows, "document"))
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


def _render(chunk: JsonValue) -> str:
    """A chunk's text, which is also what its size is measured on."""
    return json.dumps(chunk, ensure_ascii=False)


_CHUNKS = TypeAdapter(list[dict[str, JsonValue]])


class _TokenSplitter(RecursiveJsonSplitter):
    """LangChain's splitter measuring o200k_base tokens, where it counts the characters of ASCII-escaped JSON."""

    @staticmethod
    def _json_size(data: dict[str, Any]) -> int:
        return count_o200k_tokens(_render(data))


def split_recursive_json(name: str, document: JsonValue, size: int) -> list[Hit]:
    """The stock splitter's chunks, each covering its key paths: a JSON object, or a top-level list, split as
    LangChain does with convert_lists on, a list becoming an object keyed by index. A chunk can exceed size: the
    splitter does not count the ancestor keys it nests a value in, and an oversized value joins the open chunk.
    Those are counted, not cut. A scalar or null document has no keys to split at and raises ValueError."""
    if not isinstance(document, dict | list):
        raise ValueError(f"{name} is not a JSON object or array, so recursive-json has no keys to split at")
    # split_json annotates a dict but converts a top-level list to one first when convert_lists is on.
    splitter_input = cast(dict[str, JsonValue], document)
    chunks = _CHUNKS.validate_python(_TokenSplitter(max_chunk_size=size).split_json(splitter_input, convert_lists=True))
    return [
        Hit(document=name, pointers=locate_chunk(chunk, document), text=_render(chunk))
        for chunk in chunks
    ]


def count_oversized(hits: Sequence[Hit], size: int) -> int:
    """How many hits exceed size in o200k_base tokens, whatever the cause, for the runner to record."""
    return sum(count_o200k_tokens(hit.text) > size for hit in hits)
