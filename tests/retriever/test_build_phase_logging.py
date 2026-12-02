"""A build logs how long each of its phases took, at DEBUG through the standard logging module, and prints nothing
(core-promotion spec, Technical constraints).

A duration line is "<phase> in <seconds> s". The spec names no phase and counts none, so the tests ask for none by name:
one line per phase, and at least six of them, a floor set for this suite. They read no duration's size.
"""

import json
import logging
import re

import pytest

from jsonrag.openapi_retrievers import OpenAPI30Retriever

DURATION = re.compile(r"(?P<phase>.+) in \d+(\.\d+)?(e-\d+)? s")
PETS = {
    "openapi": "3.0.3",
    "info": {"title": "Pets", "version": "1.0.0"},
    "paths": {"/pets": {"get": {"operationId": "listPets", "responses": {"200": {"description": "Every pet"}}}}},
}


@pytest.fixture
def build_at_debug(caplog, hash_embedder, tmp_path):
    """Build a retriever with DEBUG logging enabled."""

    def build():
        with caplog.at_level(logging.DEBUG):
            OpenAPI30Retriever(json.dumps(PETS), embedder=hash_embedder, cache_directory=tmp_path)

    return build


@pytest.fixture
def logged_phases(build_at_debug, caplog):
    """The (phase, level) of each duration line a build logs, in the order logged."""
    build_at_debug()
    records = [record for record in caplog.records if record.name.split(".")[0] == "jsonrag"]
    timed = [(DURATION.fullmatch(record.getMessage()), record.levelno) for record in records]
    return [(match["phase"], level) for match, level in timed if match]


def test_build_logs_the_duration_of_its_phases_at_debug(logged_phases):
    assert (len(logged_phases) >= 6, {level for _, level in logged_phases}) == (True, {logging.DEBUG})


def test_build_logs_one_duration_line_per_phase(logged_phases):
    names = [name for name, _ in logged_phases]
    assert (len(names) > 1, sorted(names)) == (True, sorted(set(names)))


def test_build_with_debug_logging_prints_nothing_to_standard_output(build_at_debug, capfd):
    build_at_debug()
    assert capfd.readouterr().out == ""
