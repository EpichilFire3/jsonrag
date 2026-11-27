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


def build_spec_card(graph: UnitGraph) -> str:
    """Title, version, servers, auth schemes, operation count and tags with their operation counts. Over MAX_TOKENS
    o200k_base tokens, the tag with the fewest operations goes first (ties: the name last in order); the tag-free card
    is returned when even that is over, since only tags are cut."""
    document = graph.resolve("")
    assert isinstance(document, dict)
    info = document.get("info")
    info = info if isinstance(info, dict) else {}
    operations = sum(unit.type == "operation" for unit in graph.units)
    head = [
        f"Title: {info.get('title', '')}",
        f"Version: {info.get('version', '')}",
        f"Servers: {', '.join(_servers(document))}",
        f"Auth: {', '.join(_auth(document))}",
        f"Operations: {operations}",
    ]
    tags = sorted(_tag_counts(graph).items(), key=lambda item: (-item[1], item[0]))
    while True:
        text = "\n".join([*head, "Tags:", *(f"- {name}: {count}" for name, count in tags)])
        if not tags or count_o200k_tokens(text) <= MAX_TOKENS:
            return text
        tags.pop()
