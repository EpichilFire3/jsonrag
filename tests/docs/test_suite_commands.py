"""The suite commands and markers the repository documents describe the test tree as it is, with none left that selects only
the archived experiment tests (.epf3/spec/mvp.md, Behaviour 34; ticket criterion 3).

A command is a code span or a code block that runs pytest, in any of the three documents that name suite commands. `p1` was
the marker of the phase 1 experiment's tests, and no other test had it."""

import re
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[2]
DOCUMENTS = ("CLAUDE.md", "docs/ARCHITECTURE.md", "docs/MISTAKES.md")
CODE = re.compile(r"`+([^`]+)`+")
MARKER_EXPRESSION = re.compile(r"""\s-m\s+(?:"([^"]+)"|'([^']+)'|(\w+))""")
OPERATORS = {"and", "or", "not"}


def read_code(document):
    """The text of every code span and code block of the document."""
    return CODE.findall((REPOSITORY / document).read_text(encoding="utf-8"))


def read_pytest_arguments():
    """What follows `pytest` in every documented command that runs it."""
    return [code.partition("pytest")[2] for document in DOCUMENTS for code in read_code(document) if "pytest" in code]


def read_documented_markers():
    """Every marker a documented command selects by."""
    expressions = [
        "".join(groups) for arguments in read_pytest_arguments() for groups in MARKER_EXPRESSION.findall(arguments)
    ]
    return {name for expression in expressions for name in re.findall(r"\w+", expression)} - OPERATORS


def read_registered_markers(config):
    return {re.match(r"\w+", line).group() for line in config.getini("markers")}


def test_every_marker_a_documented_command_selects_by_is_registered(request):
    documented = read_documented_markers()
    assert ("realdata" in documented, documented - read_registered_markers(request.config)) == (True, set())


def test_every_test_path_a_documented_command_names_exists():
    named = {
        path.rstrip(".") for arguments in read_pytest_arguments() for path in re.findall(r"\btests/[\w./-]*", arguments)
    }
    assert [path for path in sorted(named) if not (REPOSITORY / path).exists()] == []


def test_marker_of_the_archived_tests_is_not_registered(request):
    assert "p1" not in read_registered_markers(request.config)


def test_no_document_names_the_marker_of_the_archived_tests():
    assert [document for document in DOCUMENTS if "p1" in read_code(document)] == []
