"""The client factory is the only constructor of remote clients in a run: experiment code that
instantiated an HTTP embedder or an LLM client directly would bypass the routing guard
(.spec/p1-harness-core.md, requirement 31 and Technical constraints; ticket criterion 7).

The check reads the Python sources under experiments/, eval/ and src/ as text and finds every call
that constructs a remote client, by the client's class name, by a name an import bound to it, or as
an attribute of a module. Test code is not experiment code and is not read, nor is the gitignored
corpus. The factory's own constructions are expected in the result, so a scan that read nothing
fails too.
"""

import ast
import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCANNED = ("experiments", "eval", "src")
CORPUS = REPO / "eval" / "corpus" / "data"
NOT_EXPERIMENT_CODE = frozenset({"tests", "test", "__pycache__", "node_modules"})
REMOTE_CLIENTS = frozenset({"HttpEmbedder", "ChatClient"})
CLIENT_FACTORY = "eval/src/jsonrag_eval/clients.py"


def is_scanned_directory(directory: Path) -> bool:
    return not (directory.name.startswith(".") or directory.name in NOT_EXPERIMENT_CODE or directory == CORPUS)


def is_scanned_file(name: str) -> bool:
    return name.endswith(".py") and not name.startswith("test_") and name != "conftest.py"


def experiment_sources():
    """Every Python source file under the scanned directories, test code and the corpus excluded."""
    for top in SCANNED:
        for directory, subdirectories, files in os.walk(REPO / top):
            subdirectories[:] = [name for name in subdirectories if is_scanned_directory(Path(directory) / name)]
            yield from (Path(directory) / name for name in files if is_scanned_file(name))


def constructed_clients(source: str) -> set[str]:
    """The remote client classes a source constructs by calling them."""
    tree = ast.parse(source)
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


def construction_sites() -> set[tuple[str, str]]:
    """Each (source path relative to the repository, remote client class) a construction sits at."""
    return {
        (path.relative_to(REPO).as_posix(), client)
        for path in experiment_sources()
        for client in constructed_clients(path.read_text(encoding="utf-8"))
    }


def test_remote_clients_are_constructed_only_inside_the_client_factory():
    assert construction_sites() == {(CLIENT_FACTORY, "ChatClient"), (CLIENT_FACTORY, "HttpEmbedder")}
