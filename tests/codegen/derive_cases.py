"""Small metaschemas and sample documents for the derive command (generalization spec, Behaviour 1 to 10, Failure 34),
and how a test writes them into a codegen test project.

The catalog is a made-up parts list: its parts are the members of a list, each a `partRecord`. Its two samples hold
three parts each. Every code differs, so the code is the most distinct declared string of a part; each summary has four
words and each label three, so the summaries are prose and the labels are not; no part holds 20 words of prose, so the
catalog's parts get one short view. The long catalog is the same with 40-word summaries. Nothing here is a real format.

A metaschema is passed to the derive command as an absolute path (ledger ruling).
"""

import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

from jsonrag.codegen import write_retrievers
from jsonrag.derive import write_mapping

DRAFT_2020_12 = "https://json-schema.org/draft/2020-12/schema"
DRAFT_04 = "http://json-schema.org/draft-04/schema#"
DRAFT_03 = "http://json-schema.org/draft-03/schema#"
STRING = {"type": "string"}
OUTPUT = "derived.mapping.json"


def words(stem: str, count: int) -> str:
    """An input text of exactly `count` whitespace-separated words, each different."""
    return " ".join(f"{stem}{index}" for index in range(count))


class Case(NamedTuple):
    """The files of a metaschema by name, the main one's name, and the sample documents by file name."""

    files: dict
    metaschema: str
    samples: dict


def write_case(project, case: Case) -> tuple[Path, list[Path]]:
    """Write the case's metaschema files and samples into the project; the main metaschema's path and the samples'."""
    for name, content in case.files.items():
        project.write(name, content)
    samples = [project.write(name, document) for name, document in case.samples.items()]
    return project.root / case.metaschema, samples


def run_derive(*arguments) -> subprocess.CompletedProcess:
    """Run `python -m jsonrag.derive` with these arguments in a child process; its exit code, stdout and stderr."""
    return subprocess.run(
        [sys.executable, "-m", "jsonrag.derive", *[str(argument) for argument in arguments]],
        capture_output=True,
        text=True,
        check=False,
    )


def derive_case(project, case: Case, output: str = OUTPUT) -> Path:
    """Write the case and derive its mapping into the project's file `output`."""
    metaschema, samples = write_case(project, case)
    return write_mapping(str(metaschema), samples, project.root / output)


def bind_derived(project, import_file, case: Case, output: Path):
    """The class codegen writes for the case's metaschema and the derived mapping file, named as written."""
    manifest = project.list_entries({"metaschema": case.metaschema, "mapping": output.name})
    return import_file(write_retrievers(manifest)).KitchenRetriever


PART_RECORD = {
    "type": "object",
    "required": ["code"],
    "properties": {
        "code": STRING,
        "label": STRING,
        "summary": STRING,
        "kind": {"enum": ["bolt", "nut", "washer"]},
        "spare": {"type": "boolean"},
        "grade": {"const": "industrial"},
        "finish": {"enum": ["zinc", "black"]},
        "size": {"enum": [f"m{number}" for number in range(1, 22)]},
        "attributes": {"type": "object", "additionalProperties": STRING},
        "dimensions": {"type": "object", "properties": {"width": {"type": "number"}, "height": {"type": "number"}}},
    },
}

CATALOG_METASCHEMA = {
    "$schema": DRAFT_2020_12,
    "$id": "https://parts.example/catalog/1",
    "type": "object",
    "required": ["format", "parts"],
    "properties": {
        "format": {"const": "parts-catalog"},
        "title": STRING,
        "publisher": {
            "type": "object",
            "properties": {"name": STRING, "address": {"type": "object", "properties": {"city": STRING}}},
        },
        "parts": {"type": "array", "items": {"$ref": "#/$defs/partRecord"}},
    },
    "$defs": {"partRecord": PART_RECORD},
}

SUMMARIES = ("Holds the frame together", "Locks the bolt tight", "Spreads the load evenly")
LONG_SUMMARIES = (words("frame", 40), words("lock", 40), words("load", 40))
PUBLISHER = {"name": "Northwind Supply", "address": {"city": "Leeds"}}


def part(code, label, summary, kind, spare, size):
    return {
        "code": code,
        "label": label,
        "summary": summary,
        "kind": kind,
        "spare": spare,
        "grade": "industrial",
        "size": size,
        "attributes": {"thread": "coarse"},
        "dimensions": {"width": 8, "height": 40},
    }


def catalog(title, codes, summaries, sizes):
    labels = ("Steel hex bolt", "Brass lock nut", "Steel flat washer")
    kinds = ("bolt", "nut", "washer")
    spares = (True, False, True)
    parts = [
        part(code, label, summary, kind, spare, size)
        for code, label, summary, kind, spare, size in zip(codes, labels, summaries, kinds, spares, sizes, strict=True)
    ]
    return {"format": "parts-catalog", "title": title, "publisher": PUBLISHER, "parts": parts}


SPRING = catalog("Spring catalog", ("BX-1", "NT-2", "WS-3"), SUMMARIES, ("m8", "m8", "m10"))
AUTUMN = catalog("Autumn catalog", ("BX-4", "NT-5", "WS-6"), SUMMARIES, ("m8", "m10", "m10"))
LONG_SPRING = catalog("Spring catalog", ("BX-1", "NT-2", "WS-3"), LONG_SUMMARIES, ("m8", "m8", "m10"))
LONG_AUTUMN = catalog("Autumn catalog", ("BX-4", "NT-5", "WS-6"), LONG_SUMMARIES, ("m8", "m10", "m10"))

CATALOG = Case(
    {"catalog.schema.json": CATALOG_METASCHEMA},
    "catalog.schema.json",
    {"spring.json": SPRING, "autumn.json": AUTUMN},
)
LONG_CATALOG = Case(
    {"catalog.schema.json": CATALOG_METASCHEMA},
    "catalog.schema.json",
    {"spring.json": LONG_SPRING, "autumn.json": LONG_AUTUMN},
)
