"""The spec card: what an agent is told about a specification before it asks anything (the P3-agent spec,
requirement 7)."""

from collections import Counter

from jsonrag.contracts import UnitGraph
from p1_retrieval.chunkers import count_o200k_tokens

MAX_TOKENS = 800


def _servers(document: dict[str, object]) -> list[str]:
    servers = document.get("servers")
    if isinstance(servers, list):
        return [str(s["url"]) for s in servers if isinstance(s, dict) and "url" in s]
    host = document.get("host")  # Swagger 2
    return [f"{host}{document.get('basePath', '')}"] if isinstance(host, str) else []


def _auth(document: dict[str, object]) -> list[str]:
    components = document.get("components")
    schemes = components.get("securitySchemes") if isinstance(components, dict) else document.get("securityDefinitions")
    if not isinstance(schemes, dict):
        return []
    return [f"{name} ({s.get('type')})" if isinstance(s, dict) else str(name) for name, s in schemes.items()]


def _tag_counts(graph: UnitGraph) -> Counter[str]:
    counts: Counter[str] = Counter()
    for unit in graph.units:
        node = graph.resolve(unit.id.partition("#")[2]) if unit.type == "operation" else None
        tags = node.get("tags") if isinstance(node, dict) else None
        if isinstance(tags, list):
            counts.update(tag for tag in tags if isinstance(tag, str))
    return counts


TRUNCATION_MARKER = "[truncated]"


def _truncate(text: str) -> str:
    """The text cut to MAX_TOKENS o200k_base tokens counting the marker, by dropping trailing characters."""
    cut = len(text)
    while cut > 0 and count_o200k_tokens(text[:cut] + TRUNCATION_MARKER) > MAX_TOKENS:
        cut = min(cut - 1, cut * MAX_TOKENS // max(count_o200k_tokens(text[:cut]), 1))
    return text[:cut] + TRUNCATION_MARKER


def is_cut_past_tags(graph: UnitGraph) -> bool:
    """Whether the card needs a cut beyond its tags (more than MAX_TOKENS with every tag removed)."""
    return count_o200k_tokens(_render(graph, [], None)) > MAX_TOKENS


def _render(graph: UnitGraph, tags: list[tuple[str, int]], server_limit: int | None) -> str:
    document = graph.resolve("")
    assert isinstance(document, dict)
    info = document.get("info")
    info = info if isinstance(info, dict) else {}
    operations = sum(unit.type == "operation" for unit in graph.units)
    servers = _servers(document)[:server_limit]
    head = [
        f"Title: {info.get('title', '')}",
        f"Version: {info.get('version', '')}",
        f"Servers: {', '.join(servers)}",
        f"Auth: {', '.join(_auth(document))}",
        f"Operations: {operations}",
    ]
    return "\n".join([*head, "Tags:", *(f"- {name}: {count}" for name, count in tags)])


def build_spec_card(graph: UnitGraph) -> str:
    """Title, version, servers, auth schemes, operation count and tags with their operation counts, at most MAX_TOKENS
    o200k_base tokens. Over it, the tag with the fewest operations goes first (ties: the name last in order); with
    every tag gone, the servers beyond the first are cut; and if the card is still over, it is truncated with a marker."""
    tags = sorted(_tag_counts(graph).items(), key=lambda item: (-item[1], item[0]))
    while tags and count_o200k_tokens(_render(graph, tags, None)) > MAX_TOKENS:
        tags.pop()
    text = _render(graph, tags, None)
    if count_o200k_tokens(text) <= MAX_TOKENS:
        return text
    text = _render(graph, [], 1)
    return text if count_o200k_tokens(text) <= MAX_TOKENS else _truncate(text)
