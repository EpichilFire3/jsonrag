"""What a query returns: the document card and the ranked primary units assembled under a budget into one prompt text.

The list builder is a copy of the experiment record's (p3_agent.lists.build_list) over the renderer's results, with
the stubs and the budget rules added; the product never
imports an experiment.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import JsonValue

from jsonrag.provisional import Ranked
from jsonrag.render import CAP, Result, Stub
from jsonrag.tokens import count_tokens

ResultCap = Literal[10, 20, 40, "until_full"]
Division = Literal["rank-greedy", "equal-split"]
SMALL_MAX_UNITS = 100  # primary units up to which the list is rank-greedy, above it equal-split
LIST_BUDGET = 8_000  # o200k_base tokens of the list when the caller gives no budget; the card sits outside it
CARD_SEPARATOR = "\n\n"
ENTRY_SEPARATOR = "\n"


class Renderer(Protocol):
    """What a Context asks of the renders: those of one document, or of a set under its `<document>#<pointer>` ids."""

    def display_name(self, pointer: str) -> str: ...
    def stub(self, pointer: str) -> Stub: ...
    def get(self, pointer: str) -> Result: ...
    def share(self, pointer: str, tokens: int) -> Result | None: ...
    def listed(self, pointer: str) -> Result: ...
    def share_listed(self, pointer: str, tokens: int) -> Result | None: ...


@dataclass(frozen=True)
class Match:
    """One ranked primary unit in a Context. A stub holds the unit's one-line stub as its text, no value and no
    closed references; `is_pruned` marks a tree cut to the cap."""

    pointers: tuple[str, ...]
    display_name: str
    score: float
    text: str
    tokens: int
    value: JsonValue
    closed_references: tuple[str, ...]
    is_pruned: bool
    is_stub: bool


@dataclass(frozen=True)
class Context:
    """`text` is the card, a blank line and the list, one result per line group; `tokens` is its o200k_base count."""

    text: str
    tokens: int
    results: tuple[Match, ...]


def find_minimum(renderer: Renderer, card_tokens: int, ranked: Sequence[Ranked], ids: Sequence[str]) -> int:
    """The least budget a Context can keep: the card, then the separator and the stub of the first-ranked result.
    `ids` are the primary units' ids, which a segment's position indexes."""
    if not ranked:
        return card_tokens
    return card_tokens + count_tokens(CARD_SEPARATOR) + renderer.stub(ids[ranked[0].position]).tokens


def _list_separators(count: int) -> int:
    return count_tokens(CARD_SEPARATOR) + (count - 1) * count_tokens(ENTRY_SEPARATOR) if count else 0


def _assign_greedily(renderer: Renderer, pointers: Sequence[str], budget: int) -> list[Result | None]:
    """Results in rank order, each whole while it leaves room for the stubs of every result after it; that result and
    every later one is a stub (None). A pruned tree is used only with at least the cap left, as in P3."""
    stubs = [renderer.stub(pointer).tokens for pointer in pointers]
    renders: list[Result | None] = []
    left = budget
    for position, pointer in enumerate(pointers):
        result = renderer.listed(pointer)
        if result.tokens + sum(stubs[position + 1 :]) > left or (result.is_pruned and left < CAP):
            renders.extend([None] * (len(pointers) - position))
            break
        left -= result.tokens
        renders.append(result)
    return renders


def _assign_equally(renderer: Renderer, pointers: Sequence[str], budget: int, is_limited: bool) -> list[Result | None]:
    """Each result gets budget // count tokens; one whose unexpanded render is over its share is a stub (None). With
    a caller's budget (`is_limited`) a stub may be longer than its share, so renders become stubs from the
    lowest-ranked up until the list fits."""
    renders = [renderer.share_listed(pointer, budget // len(pointers)) for pointer in pointers]
    stubs = [renderer.stub(pointer).tokens for pointer in pointers]

    def cost() -> int:
        return sum(stubs[place] if result is None else result.tokens for place, result in enumerate(renders))

    while is_limited and cost() > budget:
        renders[max(place for place, result in enumerate(renders) if result is not None)] = None
    return renders


def _fill(renderer: Renderer, pointers: Sequence[str], list_budget: int) -> list[Result | None]:
    """Whole renders in rank order. A result whose render does not fit what is left (a pruned tree needs the cap left) is
    its stub (None) and the walk goes on down the ranking; it ends at the first stub that does not fit. Nothing is held
    back for the stubs of later results."""
    entries: list[Result | None] = []
    left = list_budget
    for pointer in pointers:
        separator = count_tokens(ENTRY_SEPARATOR if entries else CARD_SEPARATOR)
        result = renderer.listed(pointer)
        if result.tokens <= left - separator and not (result.is_pruned and left - separator < CAP):
            entries.append(result)
            left -= result.tokens + separator
            continue
        stub = renderer.stub(pointer).tokens
        if stub > left - separator:
            break
        entries.append(None)
        left -= stub + separator
    return entries


def assemble(
    renderer: Renderer,
    card: str,
    ranked: Sequence[Ranked],
    ids: Sequence[str],
    budget: int | None,
    *,
    size: int,
    cap: ResultCap = "until_full",
    division: Division | None = None,
) -> Context:
    """The Context of the results of `ranked`, in rank order, `ids` being the units' ids that a segment's position
    indexes and `size` how many primary units were ranked. Without a budget the list is 8,000 tokens with the card
    outside it; with one, it caps the whole text. With the cap at "until_full" the list is filled rank-greedy until the
    next stub does not fit (`_fill`) and `division` is not read. With a number, the top results of that many are kept,
    the lowest-ranked dropped until a stub of each of the rest fits, and the division rule runs on those: `division`,
    or by `size` above SMALL_MAX_UNITS equal-split, else rank-greedy."""
    top = [(ids[segment.position], segment.score) for segment in ranked[: None if cap == "until_full" else cap]]
    if cap == "until_full":
        list_budget = LIST_BUDGET if budget is None else budget - count_tokens(card)
        renders = _fill(renderer, [pointer for pointer, _ in top], list_budget)
        top = top[: len(renders)]
    else:
        list_budget = LIST_BUDGET
        if budget is not None:
            card_tokens = count_tokens(card)
            stubs = [renderer.stub(pointer).tokens for pointer, _ in top]
            while top and card_tokens + _list_separators(len(top)) + sum(stubs[: len(top)]) > budget:
                top.pop()
            list_budget = budget - card_tokens - _list_separators(len(top))
        pointers = [pointer for pointer, _ in top]
        rule = division or ("equal-split" if size > SMALL_MAX_UNITS else "rank-greedy")
        if not pointers:
            renders = []
        elif rule == "equal-split":
            renders = _assign_equally(renderer, pointers, list_budget, budget is not None)
        else:
            renders = _assign_greedily(renderer, pointers, list_budget)
    results = tuple(
        _write_match(renderer, pointer, score, result) for (pointer, score), result in zip(top, renders, strict=True)
    )
    text = CARD_SEPARATOR.join((card, ENTRY_SEPARATOR.join(match.text for match in results))) if results else card
    return Context(text, count_tokens(text), results)


def _write_match(renderer: Renderer, pointer: str, score: float, result: Result | None) -> Match:
    name = renderer.display_name(pointer)
    if result is None:
        stub = renderer.stub(pointer)
        return Match((pointer,), name, score, stub.text, stub.tokens, None, (), is_pruned=False, is_stub=True)
    return Match(
        (pointer,),
        name,
        score,
        result.text,
        result.tokens,
        result.value,
        result.closed_references,
        result.is_pruned,
        is_stub=False,
    )
