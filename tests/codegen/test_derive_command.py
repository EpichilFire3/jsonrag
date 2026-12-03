"""The derive command as a caller meets it: it writes a mapping file, the same bytes for the same input, never over a
file, and it stops, writes nothing and names the cause for each failure the spec lists; codegen refuses `generate` and
names the command (generalization spec, Behaviour 1, Failure 34; ticket criteria 3, 6 and 7).

The spec fixes what a refusal names and not its wording, so a message is searched for the failing part: the dialect,
the failing keyword's value, the reference, the sample's file name, or the advice to write the mapping by hand with the
adapter guide. The command is `python -m jsonrag.derive <metaschema> <mapping file> <sample>...`; "names this command"
is read as naming `jsonrag.derive` (ledger ruling). Every derive in this process runs with every network connection
refused; the command runs in a child process.
"""

import re
import subprocess
import sys

import pytest
from derive_cases import (
    AUTUMN,
    CATALOG,
    CATALOG_METASCHEMA,
    DRAFT_03,
    OUTPUT,
    PART_RECORD,
    SPRING,
    Case,
    write_case,
)

from jsonrag.codegen import CodegenError, write_retrievers
from jsonrag.derive import write_mapping
from jsonrag.derive_units import DeriveError
from jsonrag.mapping import load_mapping

NAMES_DRAFT_3 = r"[Dd]raft[ -]?0?3\b"
SAYS_BY_HAND_NAMING_THE_GUIDE = r"(?is)(?=.*\bhand\b)(?=.*(ADAPTERS\.md|adapter guide))"
OUTSIDE = "https://elsewhere.example/part.json"
TAKEN = "taken.mapping.json"


def holding_parts(items):
    """The catalog metaschema with its parts' items replaced."""
    return {
        **CATALOG_METASCHEMA,
        "properties": {**CATALOG_METASCHEMA["properties"], "parts": {"type": "array", "items": items}},
    }


def with_code(document, code):
    """The document with its first part's code replaced."""
    return {**document, "parts": [{**document["parts"][0], "code": code}, *document["parts"][1:]]}


INVALID_METASCHEMA = {
    **CATALOG_METASCHEMA,
    "$defs": {"partRecord": {**PART_RECORD, "properties": {**PART_RECORD["properties"], "code": {"type": "text"}}}},
}

# One part in each sample: two in the set, never two within one sample.
NO_CANDIDATE = Case(
    {"catalog.schema.json": CATALOG_METASCHEMA},
    "catalog.schema.json",
    {"one.json": {**SPRING, "parts": SPRING["parts"][:1]}, "other.json": {**AUTUMN, "parts": AUTUMN["parts"][:1]}},
)


def run_derive(*arguments):
    return subprocess.run(
        [sys.executable, "-m", "jsonrag.derive", *[str(argument) for argument in arguments]],
        capture_output=True,
        text=True,
        check=False,
    )


def test_same_input_gives_the_same_bytes(project, no_hosted_endpoint):
    metaschema, samples = write_case(project, CATALOG)
    first = write_mapping(str(metaschema), samples, project.root / "first.mapping.json")
    second = write_mapping(str(metaschema), samples, project.root / "second.mapping.json")
    assert first.read_bytes() == second.read_bytes()


def test_existing_file_is_refused_named_and_left_unchanged(project, no_hosted_endpoint):
    metaschema, samples = write_case(project, CATALOG)
    taken = project.write_text(TAKEN, "written by hand\n")
    before = project.read_files()
    with pytest.raises(DeriveError, match=re.escape(TAKEN)):
        write_mapping(str(metaschema), samples, taken)
    assert project.read_files() == before


def test_derive_command_writes_the_mapping(project):
    metaschema, samples = write_case(project, CATALOG)
    output = project.root / OUTPUT
    completed = run_derive(metaschema, output, *samples)
    assert completed.returncode == 0, completed.stderr
    assert load_mapping(output).primary_unit_types == ("part_record",)


def test_derive_command_refuses_an_existing_file_leaving_it_unchanged(project):
    metaschema, samples = write_case(project, CATALOG)
    taken = project.write_text(TAKEN, "written by hand\n")
    before = project.read_files()
    completed = run_derive(metaschema, taken, *samples)
    assert (completed.returncode != 0, TAKEN in completed.stderr) == (True, True), completed.stderr
    assert project.read_files() == before


@pytest.mark.parametrize(
    ("case", "cause"),
    [
        pytest.param(
            Case(
                {
                    "old.schema.json": {
                        "$schema": DRAFT_03,
                        "type": "object",
                        "properties": {"parts": {"type": "array", "items": {"type": "object"}}},
                    }
                },
                "old.schema.json",
                {"spring.json": SPRING},
            ),
            NAMES_DRAFT_3,
            id="draft-3-metaschema",
        ),
        pytest.param(
            Case({"catalog.schema.json": INVALID_METASCHEMA}, "catalog.schema.json", {"spring.json": SPRING}),
            r"\btext\b",
            id="invalid-metaschema",
        ),
        pytest.param(
            Case(
                {"catalog.schema.json": holding_parts({"$ref": OUTSIDE})},
                "catalog.schema.json",
                {"spring.json": SPRING},
            ),
            re.escape(OUTSIDE),
            id="outside-reference",
        ),
        pytest.param(
            Case(
                {"catalog.schema.json": holding_parts({"$ref": "absent.schema.json"})},
                "catalog.schema.json",
                {"spring.json": SPRING},
            ),
            r"absent\.schema\.json",
            id="absent-local-file",
        ),
        pytest.param(
            Case(
                {"catalog.schema.json": CATALOG_METASCHEMA},
                "catalog.schema.json",
                {"spring.json": SPRING, "broken.json": with_code(AUTUMN, {"nested": 1})},
            ),
            r"broken\.json",
            id="sample-that-does-not-validate",
        ),
        pytest.param(NO_CANDIDATE, SAYS_BY_HAND_NAMING_THE_GUIDE, id="no-candidate-twice-in-one-sample"),
    ],
)
def test_derive_stops_writing_nothing_and_names_the_cause(project, no_hosted_endpoint, case, cause):
    metaschema, samples = write_case(project, case)
    before = project.read_files()
    with pytest.raises(DeriveError) as refusal:
        write_mapping(str(metaschema), samples, project.root / OUTPUT)
    assert re.search(cause, str(refusal.value)), str(refusal.value)
    assert project.read_files() == before


def test_derive_command_stop_exits_non_zero_writing_nothing(project):
    metaschema, samples = write_case(project, NO_CANDIDATE)
    before = project.read_files()
    completed = run_derive(metaschema, project.root / OUTPUT, *samples)
    assert (completed.returncode != 0, bool(re.search(SAYS_BY_HAND_NAMING_THE_GUIDE, completed.stderr))) == (
        True,
        True,
    ), completed.stderr
    assert project.read_files() == before


def test_generate_entry_is_refused_naming_the_derive_command(project):
    manifest = project.list_entries({}, {"class": "BrokenRetriever", "mapping": "generate"})
    before = project.read_files()
    with pytest.raises(CodegenError) as refusal:
        write_retrievers(manifest)
    assert "jsonrag.derive" in str(refusal.value)
    assert project.read_files() == before
