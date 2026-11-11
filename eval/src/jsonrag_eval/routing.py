"""The routing guard: restricted content goes only to a local model, Groq, or OpenRouter with
data_collection "deny". Spec requirements 22 and 39."""
from collections.abc import Mapping
from typing import Literal
from urllib.parse import urlparse

from pydantic import JsonValue

DataClass = Literal["restricted", "open"]
# "other" is any hosted endpoint nobody reviewed: open content only.
Provider = Literal["local", "groq", "openrouter", "other"]

DEFAULT_URLS: dict[Provider, str] = {
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
}
LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


class RoutingError(Exception):
    """Raised before any byte is sent."""


def is_loopback(url: str) -> bool:
    return urlparse(url).hostname in LOOPBACK_HOSTS


def check_route(
    data_class: DataClass, provider: Provider, base_url: str, routing: Mapping[str, JsonValue]
) -> None:
    """A declared provider is not taken on trust for restricted content: a hosted one must sit at its
    own address, and a local one on a loopback address. A loopback address stands in for the hosted
    one, so a stub server can take its place in tests."""
    if data_class == "open":
        return
    if provider == "local":
        if not is_loopback(base_url):
            raise RoutingError(f"a local model is not at {base_url}")
        return
    if provider == "openrouter" and routing.get("data_collection") != "deny":
        raise RoutingError('restricted content to OpenRouter needs data_collection "deny"')
    if provider not in DEFAULT_URLS or not (is_loopback(base_url) or base_url.rstrip("/") == DEFAULT_URLS[provider]):
        raise RoutingError(f"restricted content may not go to {provider} at {base_url}")
