"""o200k_base token counts, the unit every size in the product is measured in."""

import tiktoken

ENCODING = tiktoken.get_encoding("o200k_base")


def count_tokens(text: str) -> int:
    return len(ENCODING.encode_ordinary(text))
