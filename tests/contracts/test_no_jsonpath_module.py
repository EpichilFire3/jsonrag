"""jsonrag names no top-level module `jsonpath`, so `import jsonrag` works beside langchain-openrouter.

The OpenRouter SDK that langchain-openrouter brings installs jsonpath-python, whose top-level module `jsonpath`
overwrites the module of the same name of another distribution. jsonrag uses jsonpath-rfc9535, import name
`jsonpath_rfc9535`, a different module. The files are read by path and parsed; nothing is imported.
"""

import ast
from pathlib import Path

REPOSITORY = Path(__file__).parents[2]
SOURCES = REPOSITORY / "src" / "jsonrag"
TESTS = REPOSITORY / "tests"
FORBIDDEN = "jsonpath"


def name_forbidden_imports(path):
    """Each import in the file at path of the top-level module `jsonpath` or a module under it, as `file:line`."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    lines = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module]
        else:
            continue
        if any(name.split(".")[0] == FORBIDDEN for name in names):
            lines.append(f"{path.relative_to(REPOSITORY)}:{node.lineno}")
    return lines


def test_no_file_of_the_sources_or_the_tests_imports_a_top_level_module_named_jsonpath():
    sources = sorted(SOURCES.rglob("*.py"))
    files = [*sources, *sorted(TESTS.rglob("*.py"))]
    found = [line for path in files for line in name_forbidden_imports(path)]
    assert (len(sources) > 0, found) == (True, []), found
