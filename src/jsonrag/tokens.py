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
