"""The client factory is the only constructor of remote clients in a run: experiment code that
instantiated an HTTP embedder or an LLM client directly, or reached a provider through a generic
HTTP client or a provider SDK, would bypass the routing guard (.spec/p1-harness-core.md,
requirement 31 and Technical constraints; ticket criterion 7).

Scope: the experiment code under experiments/ and the evaluation package under eval/src/. One
exemption, named here: experiments/phase_0 is the frozen record of phase 0 and is not read. The
product's remote module sits outside the scope. Test code is not experiment code and is not read.

The check reads each source as text and finds two kinds of reach: a call constructing a remote
client, by the client's class name, by a name an import bound to it, or as an attribute of a
module; and an import of a generic HTTP client or a provider SDK. Only the client factory may hold
either. The factory's own constructions are found through the same walk, so a scan that read
nothing fails too.
"""

import ast
import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCANNED = (REPO / "experiments", REPO / "eval" / "src")
FROZEN_RECORD = REPO / "experiments" / "phase_0"
NOT_EXPERIMENT_CODE = frozenset({"tests", "test", "__pycache__", "node_modules"})
CLIENT_FACTORY = "eval/src/jsonrag_eval/clients.py"
REMOTE_CLIENTS = frozenset({"HttpEmbedder", "ChatClient"})
HTTP_CLIENT_MODULES = ("httpx", "requests", "urllib.request", "urllib3", "aiohttp", "http.client")
PROVIDER_SDKS = ("openai", "groq", "anthropic", "cohere", "mistralai", "together", "voyageai", "litellm")
REACHING_MODULES = HTTP_CLIENT_MODULES + PROVIDER_SDKS


def is_scanned_directory(directory: Path) -> bool:
    return not (
        directory.name.startswith(".") or directory.name in NOT_EXPERIMENT_CODE or directory == FROZEN_RECORD
    )


def is_scanned_file(name: str) -> bool:
    return name.endswith(".py") and not name.startswith("test_") and name != "conftest.py"


def scoped_sources():
    """Every Python source file in scope: test code and the frozen phase 0 record excluded."""
    for top in SCANNED:
        for directory, subdirectories, files in os.walk(top):
            subdirectories[:] = [name for name in subdirectories if is_scanned_directory(Path(directory) / name)]
            yield from (Path(directory) / name for name in files if is_scanned_file(name))


def constructed_clients(tree: ast.AST) -> set[str]:
    """The remote client classes a module constructs by calling them."""
    bound = {name: name for name in REMOTE_CLIENTS}
    bound.update(
        {
            alias.asname: alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
            for alias in node.names
            if alias.name in REMOTE_CLIENTS and alias.asname
        }
    )
    called = [node.func for node in ast.walk(tree) if isinstance(node, ast.Call)]
    by_name = {bound[func.id] for func in called if isinstance(func, ast.Name) and func.id in bound}
    by_attribute = {func.attr for func in called if isinstance(func, ast.Attribute) and func.attr in REMOTE_CLIENTS}
    return by_name | by_attribute


def imported_modules(tree: ast.AST) -> set[str]:
    """Every absolute module name a module imports, a name imported from a package included as a
    submodule, so `from urllib import request` yields urllib.request."""
    plain = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    absolute = [node for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.level == 0]
    packages = {node.module for node in absolute}
    submodules = {f"{node.module}.{alias.name}" for node in absolute for alias in node.names}
    return plain | packages | submodules


def reaching_imports(tree: ast.AST) -> set[str]:
    """The generic HTTP clients and provider SDKs a module imports."""
    return {
        name
        for module in imported_modules(tree)
        for name in REACHING_MODULES
        if module == name or module.startswith(f"{name}.")
    }


def reach_sites() -> set[tuple[str, str]]:
    """Each (source path relative to the repository, client class or reaching module) in scope."""
    sites = set()
    for path in scoped_sources():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        relative = path.relative_to(REPO).as_posix()
        sites |= {(relative, reach) for reach in constructed_clients(tree) | reaching_imports(tree)}
    return sites


def bypassing_sites() -> set[tuple[str, str]]:
    """The reach sites outside the client factory."""
    return {site for site in reach_sites() if site[0] != CLIENT_FACTORY}


def clients_constructed_at(relative: str) -> set[str]:
    """The remote client classes the walk found constructed in one source."""
    return {reach for path, reach in reach_sites() if path == relative and reach in REMOTE_CLIENTS}


def test_no_experiment_or_evaluation_code_reaches_a_provider_outside_the_client_factory():
    assert bypassing_sites() == set()


def test_client_factory_is_where_both_remote_clients_are_constructed():
    assert clients_constructed_at(CLIENT_FACTORY) == {"ChatClient", "HttpEmbedder"}
