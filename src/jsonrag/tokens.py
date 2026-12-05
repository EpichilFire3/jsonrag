"""o200k_base token counts, the unit every size in the product is measured in."""

from functools import cache

import tiktoken


@cache
def load_encoding() -> tiktoken.Encoding:
    """Loaded on first use: the vocabulary is fetched over the network on a machine with an empty tiktoken cache, and
    codegen, which imports this module through the adapter, never fetches anything."""
    return tiktoken.get_encoding("o200k_base")


def count_tokens(text: str) -> int:
    return len(load_encoding().encode_ordinary(text))


def cut_tokens(text: str, limit: int) -> str:
    """The longest start of the text of at most `limit` tokens; a cut inside a character is dropped with it."""
    encoding = load_encoding()
    ids = encoding.encode_ordinary(text)
    if len(ids) <= limit:
        return text
    cut = encoding.decode(ids[:limit]).rstrip("\ufffd")
    while count_tokens(cut) > limit:
        cut = cut[:-1]
    return cut
