"""What a user of docs/USAGE.md runs: the LangChain example as it stands in the guide, one plain command for the test
suite, and the first run that downloads the embedding model.

The LangChain example is every Python block of the guide that names langchain, in order, as one file. It is parsed and
never run: a name it reads must be imported, assigned or defined in it, or be a Python builtin.
"""

import ast
import builtins
import re
from textwrap import dedent

from documentation_files import README, USAGE
from page_text import find_paragraphs, read_code_blocks


def read_langchain_example():
    blocks = read_code_blocks(USAGE.read_text(encoding="utf-8"))
    return "\n".join(
        dedent(code) for language, code in blocks if language in ("python", "py") and "langchain" in code.lower()
    )


def find_unbound_names(source):
    """The names the source reads and never imports, assigns or defines, without the builtins."""
    nodes = list(ast.walk(ast.parse(source)))
    names = [node for node in nodes if isinstance(node, ast.Name)]
    bound = set(dir(builtins))
    bound |= {node.id for node in names if not isinstance(node.ctx, ast.Load)}
    bound |= {(node.asname or node.name).split(".")[0] for node in nodes if isinstance(node, ast.alias)}
    bound |= {node.arg for node in nodes if isinstance(node, ast.arg)}
    bound |= {
        node.name
        for node in nodes
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.ExceptHandler)
    }
    return sorted({node.id for node in names if isinstance(node.ctx, ast.Load)} - bound)


def read_commands():
    """Each line of the code blocks of the README and the guide."""
    blocks = [block for path in (README, USAGE) for block in read_code_blocks(path.read_text(encoding="utf-8"))]
    return [line.strip() for _, code in blocks for line in code.splitlines()]


def test_langchain_example_imports_every_name_it_uses():
    example = read_langchain_example()
    assert example != "", "no Python block of the guide names langchain"
    assert find_unbound_names(example) == []


def test_documentation_gives_a_test_command_without_the_slot_wrapper():
    runs = [line for line in read_commands() if re.search(r"\bpytest\b", line)]
    assert [line for line in runs if "epf3-slot" not in line] != []


def test_documentation_names_the_option_that_adds_the_real_data_tier():
    assert [path.name for path in (README, USAGE) if "--realdata" in path.read_text(encoding="utf-8")] != []


def test_usage_gives_the_size_and_the_licence_beside_the_embedding_model():
    markers = (r"\bbge-base\b", r"\bdownload", r"\b\d[\d.,]*\s*(?:MB|MiB|GB|GiB)\b", r"\blicen[cs]e|\bMIT\b")
    assert find_paragraphs(USAGE.read_text(encoding="utf-8"), *markers) != []
