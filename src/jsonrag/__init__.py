"""Schema-aware retrieval over JSON and YAML documents: the names a caller starts with.

They load when first used. The experiments import single modules of this package, and codegen must run while a file it
wrote is broken, so importing the package loads no retriever.
"""

from importlib import import_module
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from jsonrag.context import Context, Match
    from jsonrag.failures import Fix, FixRefused
    from jsonrag.loader import LoadError
    from jsonrag.openapi_retrievers import OpenAPI30Retriever, OpenAPI31Retriever, Swagger20Retriever
    from jsonrag.protocols import Embedder
    from jsonrag.render import Result
    from jsonrag.retriever import Retriever
    from jsonrag.search import SearchHit
    from jsonrag.search_arguments import SearchRefused
    from jsonrag.validation import DocumentRefused

__all__ = [
    "Context",
    "DocumentRefused",
    "Embedder",
    "Fix",
    "FixRefused",
    "LoadError",
    "Match",
    "OpenAPI30Retriever",
    "OpenAPI31Retriever",
    "Result",
    "Retriever",
    "SearchHit",
    "SearchRefused",
    "Swagger20Retriever",
]

_MODULES = {
    "Context": "context",
    "DocumentRefused": "validation",
    "Embedder": "protocols",
    "Fix": "failures",
    "FixRefused": "failures",
    "LoadError": "loader",
    "Match": "context",
    "OpenAPI30Retriever": "openapi_retrievers",
    "OpenAPI31Retriever": "openapi_retrievers",
    "Result": "render",
    "Retriever": "retriever",
    "SearchHit": "search",
    "SearchRefused": "search_arguments",
    "Swagger20Retriever": "openapi_retrievers",
}


def __getattr__(name: str) -> object:
    if name not in _MODULES:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return getattr(import_module(f"{__name__}.{_MODULES[name]}"), name)


def __dir__() -> list[str]:
    return sorted({*globals(), *__all__})
