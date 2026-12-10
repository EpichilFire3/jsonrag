"""The query-aware card: counts and value lists for the keys and values a query names, written through the document's own
filters and list_values, in a block of at most MAX_TOKENS tokens that sits after the document card."""

import re
from collections.abc import Callable, Mapping

from jsonrag.matching import split_words
from jsonrag.tokens import count_tokens

MAX_TOKENS = 300
CLOSED_MAX = 20  # distinct values up to which a key is a closed vocabulary: the most list_values lists
_WORDS = re.compile(r"\w+").findall


def _read_words(text: str) -> set[str]:
    """The words of a key, a value or a query as they are compared: identifier-split and plain word runs, lower case,
    a trailing plural s dropped, so that `licenses` meets `license`."""
    return {
        word.removesuffix("s") if len(word) > 3 else word for word in (*split_words(text), *_WORDS(text.casefold()))
    }


def write_query_card(
    query: str,
    closed: Mapping[str, tuple[str, ...]],
    count_units: Callable[[str, str], int],
    noun: str,
) -> str:
    """The lines the query earns, or an empty text when it names no key and no value of `closed`, the values of each
    closed-vocabulary key. A value the query names is counted over the units that hold it (`<noun>s with <key> <value>:
    <n>`); a key the query names alone has its values listed (`distinct <key>: ...`). A line that would take the block
    past MAX_TOKENS is left out, with the lines after it."""
    wanted = _read_words(query)
    counts: list[str] = []
    lists: list[str] = []
    for key, values in closed.items():
        is_named = bool(words := _read_words(key)) and words <= wanted
        mentioned = [
            value
            for value in values
            if (found := _read_words(value)) and found <= wanted and (is_named or not value.isdigit())
        ]
        counts += [f"{noun}s with {key} {value}: {count_units(key, value)}" for value in mentioned]
        if is_named and not mentioned:
            lists.append(f"distinct {key}: {', '.join(values)}")
    lines: list[str] = []
    for line in dict.fromkeys([*counts, *lists]):
        if count_tokens("\n".join([*lines, line])) > MAX_TOKENS:
            break
        lines.append(line)
    return "\n".join(lines)
