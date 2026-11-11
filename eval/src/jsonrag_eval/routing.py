"""The routing guard: restricted content goes only to a local model, Groq, or OpenRouter with
data_collection "deny". Spec requirements 22 and 39."""
from typing import Literal
from urllib.parse import urlparse

from jsonrag.remote import ProviderPreferences

DataClass = Literal["restricted", "open"]
Workload = Literal["w-rest", "w-pm", "w-guru", "w-soc", "w-big"]
# w-pm holds the Twitter collection, which may not go to a hosted service that trains on inputs.
DATA_CLASSES: dict[Workload, DataClass] = {
    "w-rest": "restricted",
    "w-pm": "restricted",
    "w-guru": "open",
    "w-soc": "open",
    "w-big": "open",
}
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
    data_class: DataClass, provider: Provider, base_url: str, routing: ProviderPreferences
) -> None:
    """A declared provider is not taken on trust for restricted content: a local model is a listener
    on a loopback address, and a hosted provider must sit at its own address."""
    if data_class == "open":
        return
    if provider == "local":
        if not is_loopback(base_url):
            raise RoutingError(f"a local model is not at {base_url}")
        return
    if provider == "openrouter" and routing.data_collection != "deny":
        raise RoutingError('restricted content to OpenRouter needs data_collection "deny"')
    if provider not in DEFAULT_URLS or base_url.rstrip("/") != DEFAULT_URLS[provider]:
        raise RoutingError(f"restricted content may not go to {provider} at {base_url}")
