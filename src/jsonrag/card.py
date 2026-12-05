"""The document card: a short, fixed summary of one document, written once from the mapping's card fields."""

import json
from collections import Counter
from collections.abc import Sequence

from pydantic import JsonValue

from jsonrag import pointers
from jsonrag.contracts import UnitGraph
from jsonrag.mapping import (
    JSONPATH,
    CardField,
    ConcatenatedField,
    CountField,
    DocumentCard,
    EntriesField,
    TallyField,
    ValuesField,
)
from jsonrag.tokens import count_tokens

MAX_TOKENS = 800
TRUNCATION_MARKER = "[truncated]"


def format_text(value: object) -> str:
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def read_detail(field: EntriesField, entry: JsonValue, document: JsonValue) -> list[JsonValue]:
    """What the detail path finds in what the entry's chain of references ends at; nothing for a chain that leads back
    to itself, ends at a scalar (which the path library would read as JSON text) or ends at a reference that is not
    followed, whose sibling keys are not the target's."""
    chain = pointers.follow_references(document, entry)
    end = chain[1] if chain else None
    if isinstance(end, dict) and isinstance(end.get("$ref"), str):
        return []
    return JSONPATH.findall(field.detail, end) if isinstance(end, dict | list) else []


def list_items(field: CardField, graph: UnitGraph, document: JsonValue) -> list[str]:
    """What a field lists, in the order the trim drops them from the end."""
    if isinstance(field, ValuesField):
        return [format_text(value) for value in JSONPATH.findall(field.path, document)]
    if isinstance(field, ConcatenatedField):
        first = JSONPATH.findall(field.paths[0], document)
        rest = [JSONPATH.findall(path, document) for path in field.paths[1:]]
        return [format_text(first[0]) + "".join(format_text(found[0]) for found in rest if found)] if first else []
    if isinstance(field, EntriesField):
        found = JSONPATH.findall(field.path, document)
        entries = found[0] if found and isinstance(found[0], dict) else {}
        details = {name: read_detail(field, entry, document) for name, entry in entries.items()}
        return [f"{name} ({format_text(detail[0])})" if detail else name for name, detail in details.items()]
    if isinstance(field, TallyField):
        counts: Counter[str] = Counter()
        for unit in graph.units:
            if unit.type == field.unit_type:
                node = pointers.resolve(document, unit.id.partition("#")[2])
                counts.update({value for value in JSONPATH.findall(field.path, node) if isinstance(value, str)})
        return [f"- {name}: {count}" for name, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))]
    assert isinstance(field, CountField)
    return [str(sum(unit.type == field.unit_type for unit in graph.units))]


def _truncate(text: str) -> str:
    """The text cut to MAX_TOKENS tokens counting the marker, by dropping trailing characters."""
    cut = len(text)
    while cut > 0 and count_tokens(text[:cut] + TRUNCATION_MARKER) > MAX_TOKENS:
        cut = min(cut - 1, cut * MAX_TOKENS // count_tokens(text[:cut]))
    return text[:cut] + TRUNCATION_MARKER


def write_card(card: DocumentCard, graph: UnitGraph, document: JsonValue) -> str:
    """The fields one per line, a tally as its label and a line per value. Over MAX_TOKENS, the trim steps run in
    order: each drops a field's items from the last, one at a time or all beyond those it keeps, until the card
    fits; a card still over is cut, with a marker."""
    items = {field.label: list_items(field, graph, document) for field in card.fields}
    tallies = {field.label for field in card.fields if isinstance(field, TallyField)}

    def render() -> str:
        return "\n".join(
            line
            for label, listed in items.items()
            for line in ([f"{label}:", *listed] if label in tallies else [f"{label}: {', '.join(listed)}"])
        )

    for step in card.trim:
        if step.by == "all" and count_tokens(render()) > MAX_TOKENS:
            del items[step.label][step.keep :]
        while step.by == "item" and len(items[step.label]) > step.keep and count_tokens(render()) > MAX_TOKENS:
            items[step.label].pop()
    text = render()
    return text if count_tokens(text) <= MAX_TOKENS else _truncate(text)


def write_set_card(cards: Sequence[tuple[str, str]]) -> str:
    """The number of documents, then a line for each: its name and the first line of its own card. Over MAX_TOKENS the
    lines are dropped from the last, one at a time, then the text is cut, as in any card."""
    lines = [f"- {name}: {card.partition(chr(10))[0]}" for name, card in cards]

    def render() -> str:
        return "\n".join([f"documents: {len(cards)}", *lines])

    while lines and count_tokens(render()) > MAX_TOKENS:
        lines.pop()
    text = render()
    return text if count_tokens(text) <= MAX_TOKENS else _truncate(text)
