"""The benchmark reads the phase durations a build logs at DEBUG, and nothing else the build logs.

A duration line is "<phase> in <seconds> s", the seconds being the record's last argument. The seam is PhaseLog of
scripts/benchmark.py, a logging handler. A build that must embed more than 256 texts also logs a WARNING and one INFO line
per part: those are progress, not phases. SHELVES has more than 256 view texts, so its cold build logs them.
"""

import dataclasses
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
SHELVES = {
    "openapi": "3.0.3",
    "info": {"title": "Shelves", "version": "1.0.0"},
    "paths": {
        f"/shelves{number:03d}": {
            "get": {
                "operationId": f"readShelf{number:03d}",
                "summary": f"Read shelf {number:03d}",
                "responses": {"200": {"description": "Done"}},
            }
        }
        for number in range(200)
    },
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


@pytest.fixture
def build_log(benchmark_script):
    """A PhaseLog attached to the jsonrag logger, as the benchmark attaches it, the logger at DEBUG."""
    logger = logging.getLogger("jsonrag")
    handler = benchmark_script.PhaseLog()
    level = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG)
    yield handler
    logger.setLevel(level)
    logger.removeHandler(handler)


def test_progress_lines_of_a_long_embed_are_not_read_as_phases(build_log, caplog, hash_embedder, tmp_path):
    with caplog.at_level(logging.DEBUG):
        OpenAPI30Retriever(json.dumps(SHELVES), embedder=hash_embedder, cache_directory=tmp_path)
    records = [record for record in caplog.records if record.name.split(".")[0] == "jsonrag"]
    durations = [record.getMessage() for record in records if record.levelno == logging.DEBUG]
    logged = [match["phase"] for match in map(DURATION.fullmatch, durations) if match]
    progress = [record for record in records if record.levelno >= logging.INFO]
    assert ([phase.name for phase in build_log.phases], len(progress) > 1) == (logged, True)


def test_warm_build_has_a_figure_for_every_phase_of_the_cold_build(
    benchmark_script, build_log, measure, hash_embedder, tmp_path
):
    builds = {}
    for build in ("cold", "warm"):
        build_log.phases.clear()
        OpenAPI30Retriever(json.dumps(SHELVES), embedder=hash_embedder, cache_directory=tmp_path)
        builds[build] = benchmark_script.Build(seconds=1.0, phases=tuple(build_log.phases))
    result = dataclasses.replace(measure("shelves.json"), **builds)
    rows = [line for line in benchmark_script.write_phase_tables([result]) if line.startswith("| ")]
    assert [row for row in rows if "nan" in row] == []
