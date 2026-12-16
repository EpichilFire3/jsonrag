"""The holders of a mapping's links, found in one walk of the document for the links that can share it.

A link whose path is `$..[?match(@.k, 'R')]` (or `search`) walks the whole document. A mapping with a link for each of
FHIR's 146 resource types did that 146 times, and the filter evaluations were most of a build. Such a link can hold only
an object that has a string at `k`, and a `match` whose regex starts with literal characters only a string that starts
with them. The walk collects those objects once, narrows them for each link by that, and the library's own filter
decides on what is left, so the regex semantics are never written again here.
"""

from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import dataclass

from jsonpath_rfc9535 import JSONPathNode, JSONPathQuery, _ast
from pydantic import JsonValue

from jsonrag.mapping import JSONPATH

# Characters that end the literal start of a regex. A quantifier that allows none of the character before it takes that one too.
_SPECIAL = frozenset(".^$*+?{}[]\\|()")
_OPTIONAL = frozenset("*?{")


@dataclass(frozen=True)
class _Probe:
    key: str
    prefix: str  # every string the regex matches starts with it; empty when that is not known
    test: JSONPathQuery  # the link's filter, applied to the children of a node


def _read_literal_start(regex: str, *, is_match: bool) -> str:
    """The characters every string that `match` accepts starts with. A `search` regex may match anywhere."""
    if not is_match or "|" in regex:
        return ""
    literal = []
    for char in regex:
        if char in _SPECIAL:
            if char in _OPTIONAL and literal:
                literal.pop()
            break
        literal.append(char)
    return "".join(literal)


def _read_probe(path: str) -> _Probe | None:
    """The probe of a path of the form `$..[?match(@.k, 'R')]` or `$..[?search(@.k, 'R')]`, None for any other."""
    match JSONPATH.compile(path).segments:
        case (
            (
                _ast.DESCENDANT_SEGMENT,
                token,
                (
                    (
                        _ast.FILTER_SELECTOR,
                        _,
                        (
                            _ast.FUNCTION_EXPR,
                            _,
                            ("match" | "search") as name,
                            (
                                (
                                    _ast.RELATIVE_QUERY_EXPR,
                                    _,
                                    ((_ast.CHILD_SEGMENT, _, ((_ast.NAME_SELECTOR, _, key),)),),
                                ),
                                (_ast.STRING_EXPR, _, regex),
                            ),
                        ),
                    ) as selector,
                ),
            ),
        ):
            test = JSONPathQuery(JSONPATH, ((_ast.CHILD_SEGMENT, token, (selector,)),))
            return _Probe(key, _read_literal_start(regex, is_match=name == "match"), test)
    return None


def find_holders(paths: Sequence[str], document: JsonValue) -> list[list[JSONPathNode]]:
    """The nodes each path selects, in the order its own walk gives them: the descendants of the document in the
    library's order, which a filter only thins out."""
    probes = [_read_probe(path) for path in paths]
    keys = {probe.key for probe in probes if probe}
    found: dict[str, list[tuple[str, int, JSONPathNode]]] = {key: [] for key in keys}
    if keys:
        for position, node in enumerate(JSONPATH.finditer("$..[*]", document)):
            if isinstance(node.value, dict):
                for key in keys:
                    if isinstance(text := node.value.get(key), str):
                        found[key].append((text, position, node))
    by_text = {key: sorted(rows, key=lambda row: row[:2]) for key, rows in found.items()}
    texts = {key: [text for text, _, _ in rows] for key, rows in by_text.items()}
    holders = []
    for path, probe in zip(paths, probes, strict=True):
        if probe is None:
            holders.append(list(JSONPATH.finditer(path, document)))
            continue
        rows = by_text[probe.key]
        candidates = []
        for index in range(bisect_left(texts[probe.key], probe.prefix), len(rows)):
            if not rows[index][0].startswith(probe.prefix):
                break
            candidates.append(rows[index])
        candidates.sort(key=lambda row: row[1])
        holders.append([node for _, _, node in candidates if any(probe.test.finditer([node.value]))])
    return holders
