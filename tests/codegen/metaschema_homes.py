"""What the tests of the metaschema download and of a missing metaschema share: a stand-in for the internet at
`urllib.request.urlopen`, the third-party boundary, and home directories of a test's own (generalization spec, Addendum 2).

The directory of this machine is filled, as the command leaves it, and is only ever read: a test that needs it empty,
partly filled or changed works on a copy. A file the product does not edit is, in that directory, the published file, so
its bytes there are what its address serves.
"""

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import urllib.error
from email.message import Message
from pathlib import Path
from urllib.response import addinfourl

from jsonrag.metaschema_files import FILES, metaschema_directory

COMMAND_MODULE = "jsonrag.download_metaschemas"

OAS_3_1_BASE = "https://spec.openapis.org/oas/3.1/schema-base/2025-11-23"
# The whole file at OAS_3_1_BASE, as the OpenAPI Initiative published it (copied on 2026-12-02), and its sha256.
PUBLISHED_SCHEMA_BASE = {
    "$id": "https://spec.openapis.org/oas/3.1/schema-base/2025-11-23",
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "description": "The description of OpenAPI v3.1.x Documents using the OpenAPI JSON Schema dialect",
    "$ref": "https://spec.openapis.org/oas/3.1/schema/2025-11-23",
    "properties": {"jsonSchemaDialect": {"$ref": "#/$defs/dialect"}},
    "$defs": {
        "dialect": {"const": "https://spec.openapis.org/oas/3.1/dialect/2024-11-10"},
        "schema": {
            "$dynamicAnchor": "meta",
            "$ref": "https://spec.openapis.org/oas/3.1/dialect/2024-11-10",
            "properties": {"$schema": {"$ref": "#/$defs/dialect"}},
        },
    },
}
PUBLISHED_SCHEMA_BASE_SHA256 = "ab0bde84a429f43f280624f645a19d05c90b626e63862d7278074a465a20ff54"


def write_published_schema_base():
    """The bytes the address of the schema-base serves, checked against the published file's sha256."""
    content = (json.dumps(PUBLISHED_SCHEMA_BASE, indent=2) + "\n").encode()
    assert hashlib.sha256(content).hexdigest() == PUBLISHED_SCHEMA_BASE_SHA256
    return content


def find_entry(identifier):
    """The one downloadable file with this $id (id in draft 4)."""
    (entry,) = [entry for entry in FILES if entry.id == identifier]
    return entry


def list_unedited():
    """The files the product keeps as published."""
    return [entry for entry in FILES if entry.edit is None]


def read_published(entry):
    """What the address of an unedited file serves."""
    return (metaschema_directory() / entry.name).read_bytes()


class StandInInternet:
    """Stands in for urlopen. `answers` gives each address its body or the error it raises; any other address does not
    answer. Every address asked for is kept."""

    def __init__(self, answers):
        self.answers = answers
        self.requested = []

    def __call__(self, request, *arguments, **options):
        address = request if isinstance(request, str) else request.full_url
        self.requested.append(address)
        answer = self.answers.get(address, urllib.error.URLError("no answer is scripted"))
        if isinstance(answer, Exception):
            raise answer
        headers = Message()
        headers["Content-Length"] = str(len(answer))
        return addinfourl(io.BytesIO(answer), headers, address, 200)


def locate_directory(home):
    """Where the metaschema directory is for a user with this home directory."""
    return home / metaschema_directory().relative_to(Path.home())


def make_home(home, *missing):
    """Make a home directory whose metaschema directory holds every file but those named, and return that directory."""
    directory = locate_directory(home)
    shutil.copytree(metaschema_directory(), directory)
    for name in missing:
        (directory / name).unlink()
    return directory


def run_python(home, *arguments, cwd=None):
    """Run Python in a child process whose user has this home directory."""
    return subprocess.run(
        [sys.executable, *[str(argument) for argument in arguments]],
        capture_output=True,
        text=True,
        check=False,
        cwd=cwd,
        env={**os.environ, "HOME": str(home)},
    )
