"""The benchmark reads the phase durations a build logs at DEBUG (core-promotion spec, Technical constraints).

A duration line is "<phase> in <seconds> s", the seconds being the record's last argument. The seam is PhaseLog of
scripts/benchmark.py, a logging handler.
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
def phase_log(benchmark_script):
    """A PhaseLog attached to the logger a build logs through."""
    logger = logging.getLogger("jsonrag.retriever")
    handler = benchmark_script.PhaseLog()
    logger.addHandler(handler)
    yield handler
    logger.removeHandler(handler)


def test_every_phase_a_build_logs_is_read_in_order(phase_log, caplog, hash_embedder, tmp_path):
    with caplog.at_level(logging.DEBUG):
        OpenAPI30Retriever(json.dumps(PETS), embedder=hash_embedder, cache_directory=tmp_path)
    messages = [record.getMessage() for record in caplog.records if record.name == "jsonrag.retriever"]
    logged = [match["phase"] for match in map(DURATION.fullmatch, messages) if match]
    assert ([phase.name for phase in phase_log.phases], len(logged) > 1) == (logged, True)


def test_seconds_of_a_phase_are_the_ones_logged(phase_log, caplog):
    with caplog.at_level(logging.DEBUG):
        logging.getLogger("jsonrag.retriever").debug("%s in %.3f s", "graph", 1.25)
    assert [phase.seconds for phase in phase_log.phases] == [pytest.approx(1.25)]
