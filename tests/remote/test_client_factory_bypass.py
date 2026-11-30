"""The client factory is the only constructor of remote clients in a run: code that instantiated an
HTTP embedder or an LLM client directly, took the repository's own raw sender, read the credit
balance around the factory, or reached a provider through a generic HTTP client or a provider SDK,
would bypass the routing guard (.spec/p1-harness-core.md, requirement 31 and Technical constraints;
ticket criterion 7).

Scope: the experiment code under experiments/ and the evaluation package under eval/src/, read for
every kind of reach below; and the product package under src/, read for reach through the product's
own remote module. Two exemptions from the scope, named here: experiments/phase_0 and
experiments/phase_1/P1-embed-followup are frozen records, pinned by sha256 in their PROVENANCE.md, and
are not read. Test code is not experiment code and is not read. Two modules
may hold a reach, and no other: the client factory, and the product's remote module where the
clients and the raw sender live.

The check reads each source as text and finds these kinds of reach: a call constructing a remote
client, by the client's class name, by a name an import bound to it, or as an attribute of a
module; the raw sender, under its private name or its former public one, imported or referenced as
an attribute, called or not; a call of a network function of the remote module (the raw sender, or
the credit read) by name, by an import alias, or as an attribute; and, outside the product package,
an import of a generic HTTP client or a provider SDK. The factory's own constructions are found
through the same walk, so a scan that read nothing fails too.
"""

import ast
import os
from functools import cache
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
EXPERIMENT_AND_EVALUATION_CODE = (REPO / "experiments", REPO / "eval" / "src")
PRODUCT_PACKAGE = (REPO / "src",)
FROZEN_RECORDS = frozenset({REPO / "experiments" / "phase_0", REPO / "experiments" / "phase_1" / "P1-embed-followup"})
NOT_EXPERIMENT_CODE = frozenset({"tests", "test", "__pycache__", "node_modules"})
CLIENT_FACTORY = "eval/src/jsonrag_eval/clients.py"
REMOTE_MODULE = "src/jsonrag/remote.py"
MAY_REACH = frozenset({CLIENT_FACTORY, REMOTE_MODULE})
REMOTE_CLIENTS = frozenset({"HttpEmbedder", "ChatClient"})
RAW_SENDERS = frozenset({"_send_json", "send_json"})
NETWORK_FUNCTIONS = RAW_SENDERS | {"read_credit"}
HTTP_CLIENT_MODULES = ("httpx", "requests", "urllib.request", "urllib3", "aiohttp", "http.client")
PROVIDER_SDKS = ("openai", "groq", "anthropic", "cohere", "mistralai", "together", "voyageai", "litellm")
REACHING_MODULES = HTTP_CLIENT_MODULES + PROVIDER_SDKS


def is_scanned_directory(directory: Path) -> bool:
    return not (directory.name.startswith(".") or directory.name in NOT_EXPERIMENT_CODE or directory in FROZEN_RECORDS)


def is_scanned_file(name: str) -> bool:
    return name.endswith(".py") and not name.startswith("test_") and name != "conftest.py"


def sources_under(tops):
    """Every Python source file under tops: test code and the frozen records excluded."""
    for top in tops:
        for directory, subdirectories, files in os.walk(top):
            subdirectories[:] = [name for name in subdirectories if is_scanned_directory(Path(directory) / name)]
            yield from (Path(directory) / name for name in files if is_scanned_file(name))


def called_names(tree: ast.AST, names: frozenset[str]) -> set[str]:
    """Which of names a module calls: by the name itself, by a name an import bound to it, or as an
    attribute of a module."""
    bound = {name: name for name in names}
    bound.update(
        {
            alias.asname: alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
            for alias in node.names
            if alias.name in names and alias.asname
        }
    )
    called = [node.func for node in ast.walk(tree) if isinstance(node, ast.Call)]
    by_name = {bound[func.id] for func in called if isinstance(func, ast.Name) and func.id in bound}
    by_attribute = {func.attr for func in called if isinstance(func, ast.Attribute) and func.attr in names}
    return by_name | by_attribute


def constructed_clients(tree: ast.AST) -> set[str]:
    """The remote client classes a module constructs by calling them."""
    return called_names(tree, REMOTE_CLIENTS)


def raw_sender_references(tree: ast.AST) -> set[str]:
    """The raw sender, under its private name or its former public one, imported by name or
    referenced as an attribute anywhere in a module, whether or not it is called there."""
    imported = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
        if alias.name in RAW_SENDERS
    }
    referenced = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute) and node.attr in RAW_SENDERS}
    return imported | referenced


def remote_module_reach(tree: ast.AST) -> set[str]:
    """Reach through the product's remote module: a client constructed, the raw sender taken, or a
    network function of the module called."""
    return constructed_clients(tree) | raw_sender_references(tree) | called_names(tree, NETWORK_FUNCTIONS)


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


def every_reach(tree: ast.AST) -> set[str]:
    """Reach through the remote module, and through a generic HTTP client or a provider SDK."""
    return remote_module_reach(tree) | reaching_imports(tree)


def sites_in(paths, reach) -> set[tuple[str, str]]:
    """Each (source path relative to the repository, what reach found there) over paths."""
    sites = set()
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        relative = path.relative_to(REPO).as_posix()
        sites |= {(relative, found) for found in reach(tree)}
    return sites


@cache
def reach_sites() -> frozenset[tuple[str, str]]:
    """Each reach site in scope: every kind in experiment and evaluation code, reach through the
    remote module in the product package. The walk reads every source once per process, and both tests
    below share it."""
    return frozenset(
        sites_in(sources_under(EXPERIMENT_AND_EVALUATION_CODE), every_reach)
        | sites_in(sources_under(PRODUCT_PACKAGE), remote_module_reach)
    )


def bypassing_sites() -> set[tuple[str, str]]:
    """The reach sites outside the client factory and the product's remote module."""
    return {site for site in reach_sites() if site[0] not in MAY_REACH}


def clients_constructed_at(relative: str) -> set[str]:
    """The remote client classes the walk found constructed in one source."""
    return {reach for path, reach in reach_sites() if path == relative and reach in REMOTE_CLIENTS}


def test_no_code_outside_the_client_factory_and_the_remote_module_reaches_a_provider():
    assert bypassing_sites() == set()


def test_client_factory_is_where_both_remote_clients_are_constructed():
    assert clients_constructed_at(CLIENT_FACTORY) == {"ChatClient", "HttpEmbedder"}
