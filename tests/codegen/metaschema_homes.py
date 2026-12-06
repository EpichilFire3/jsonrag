"""What the tests of the metaschema download and of a missing metaschema share: a stand-in for the internet at
`urllib.request.urlopen`, the third-party boundary, and home directories of a test's own.

The directory of this machine is filled, as the command leaves it, and is only ever read: a test that needs it empty,
partly filled or changed works on a copy. A file the product does not edit is, in that directory, the published file, so
its bytes there are what its address serves.
"""

import hashlib
import http.client
import io
import json
import os
import shutil
import subprocess
import sys
import urllib.error
from email.message import Message
from pathlib import Path
from typing import NamedTuple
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


CUT_OFF_LENGTH = 100
CUT_OFF_READ = 1
# What a body cut off before its declared length says (http.client.IncompleteRead from read(), after 1 of 100 bytes:
# its second argument is the number of bytes still expected, 99), and what a malformed status line says
# (http.client.BadStatusLine from urlopen).
CUT_OFF_CAUSE = f"{CUT_OFF_LENGTH - CUT_OFF_READ} more expected"
BAD_STATUS_LINE = "ICY 200 OK"


class FailsOnRead(NamedTuple):
    """An answer whose status line is fine and whose body raises this error when it is read."""

    error: Exception


class FailingBody(io.BytesIO):
    """A body that raises its error at any read."""

    def __init__(self, error):
        super().__init__(b"")
        self.error = error

    def read(self, *arguments):
        raise self.error

    def read1(self, *arguments):
        raise self.error

    def readinto(self, *arguments):
        raise self.error


def cut_off_answer():
    """A body cut off before its declared length of 100 bytes: `read()` raises IncompleteRead after one byte, with the
    bytes still expected (99) as its second argument."""
    return FailsOnRead(http.client.IncompleteRead(b"{", CUT_OFF_LENGTH - CUT_OFF_READ))


def bad_status_answer():
    """A malformed status line: `urlopen` raises BadStatusLine."""
    return http.client.BadStatusLine(BAD_STATUS_LINE)


class StandInInternet:
    """Stands in for urlopen. `answers` gives each address its body, the error `urlopen` raises or a `FailsOnRead`; any
    other address does not answer. Every address asked for is kept."""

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
        if isinstance(answer, FailsOnRead):
            headers["Content-Length"] = str(CUT_OFF_LENGTH)
            return addinfourl(FailingBody(answer.error), headers, address, 200)
        headers["Content-Length"] = str(len(answer))
        return addinfourl(io.BytesIO(answer), headers, address, 200)


def locate_directory(home):
    """Where the metaschema directory is for a user with this home directory."""
    return home / metaschema_directory().relative_to(Path.home())


def make_home(home, *missing):
    """Make a home directory whose metaschema directory holds every file of FILES but those named, and nothing else, and
    return that directory. The directory of this machine is shared by every checkout, so it may hold a file another
    checkout's command fetched; only the files of FILES are copied from it."""
    names = {entry.name for entry in FILES}
    assert set(missing) <= names, f"not a metaschema file: {sorted(set(missing) - names)}"
    directory = locate_directory(home)
    directory.mkdir(parents=True)
    for name in names - set(missing):
        shutil.copy2(metaschema_directory() / name, directory / name)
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
