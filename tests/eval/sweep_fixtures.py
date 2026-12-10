"""Fixture documents, questions and rows shared by the retrieval sweep's tests (tests/eval/test_sweep_*.py).

The documents are small hand-written JSON, written under a test's temporary directory and named as the corpus names
them (a path under the root): an OpenAPI 3.0.3 description of two operations in w-guru (open data), a FHIR Bundle of one
patient (restricted data) and a GeoJSON collection of one feature (an unseen format). No test reads the real corpus.

A sweeper is built with the embedder a test passes (the hash embedder of tests/conftest.py), a cache directory and a
derive work directory inside the test's temporary directory, and the experiment's own retriever classes (Classes), so
the jsonrag rungs run the product's real retriever over the fixture.

The rung a row carries is read off the rows of one narrow sweep (the standard pipeline's rows are the ones with a
chunker, the recipe pipeline's the ones with a k and no chunker), never named here: the bundle does not give the rung
values. Every expected value in a test is a hand-set pipeline, setting or score.
"""

import json
from pathlib import Path

from jsonrag_eval.question_gold import FieldGold, Place, UnitGold
from jsonrag_eval.question_sets import SplitQuestion
from jsonrag_eval.sweep import STANDARD_PIPELINES, Row, Selection, Sweeper
from jsonrag_eval.sweep_run import Classes

CERTS = "w-guru/certs.json"
ROTATION = "/certificates/{name}/rotation"
ROTATION_POINTER = "/paths/~1certificates~1{name}~1rotation/post"
OPERATION_ID_POINTER = f"{ROTATION_POINTER}/operationId"
LISTING_POINTER = "/paths/~1certificates/get"
CERTS_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Certificate authority", "version": "2.1.0"},
    "paths": {
        ROTATION: {
            "post": {
                "operationId": "rotateCertificate",
                "summary": "rotate signing certificates",
                "responses": {"202": {"description": "Accepted"}},
            }
        },
        "/certificates": {
            "get": {
                "operationId": "listCertificates",
                "summary": "list issued certificates",
                "responses": {"200": {"description": "OK"}},
            }
        },
    },
}

PATIENT = "fhir/patient-1.json"
PATIENT_MARKER = "Zyxquorvale"
PATIENT_DOCUMENT = {
    "resourceType": "Bundle",
    "type": "collection",
    "entry": [{"resource": {"resourceType": "Patient", "id": "p1", "name": [{"family": PATIENT_MARKER}]}}],
}

HARBOUR = "geojson/harbour.json"
HARBOUR_DOCUMENT = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "properties": {"name": "Harbour light"},
            "geometry": {"type": "Point", "coordinates": [1.5, 2.5]},
        }
    ],
}

DOCUMENTS = {CERTS: CERTS_DOCUMENT, PATIENT: PATIENT_DOCUMENT, HARBOUR: HARBOUR_DOCUMENT}

UNIT_GOLD = UnitGold(places=(Place(document=CERTS, pointer=ROTATION_POINTER),))
FIELD_GOLD = FieldGold(places=(Place(document=CERTS, pointer=OPERATION_ID_POINTER),), answer="rotateCertificate")
HARBOUR_GOLD = UnitGold(places=(Place(document=HARBOUR, pointer="/features/0"),))
PATIENT_GOLD = FieldGold(
    places=(Place(document=PATIENT, pointer="/entry/0/resource/name/0/family"),), answer=PATIENT_MARKER
)

PIPELINES = tuple(STANDARD_PIPELINES)
FIRST_PIPELINE = PIPELINES[0]
SECOND_PIPELINE = PIPELINES[1]
THIRD_PIPELINE = PIPELINES[2]

# One standard pipeline and nothing else: the narrowest sweep, for tests that need rows but not the whole grid.
NARROW = Selection(standard=(FIRST_PIPELINE,), has_recipe=False, has_jsonrag=False)
RECIPE_ONLY = Selection(standard=(), has_recipe=True, has_jsonrag=False)


def question(
    identifier,
    *,
    fmt="openapi-small",
    kind="find_unit",
    document=CERTS,
    gold: UnitGold | FieldGold = UNIT_GOLD,
    split="tuning",
):
    """A question of the final comparison over one fixture document."""
    return SplitQuestion(
        id=identifier,
        format=fmt,
        kind=kind,
        text=f"which call rotates a certificate ({identifier})",
        document=document,
        source="subagent",
        gold=gold,
        split=split,
    )


def write_documents(root: Path) -> Path:
    """Every fixture document under root, by its corpus name; root is returned."""
    for name, document in DOCUMENTS.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(document), encoding="utf-8")
    return root


def build_sweeper(directory: Path, embedder, class_for=None) -> Sweeper:
    """A sweeper over the fixture documents written under directory/corpus, caching under directory/cache. class_for
    defaults to the experiment's own Classes, deriving under directory/work."""
    root = write_documents(directory / "corpus")
    cache = directory / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    work = directory / "work"
    work.mkdir(parents=True, exist_ok=True)
    return Sweeper(root, class_for or Classes(work), embedder, cache)


def read_rung(directory: Path, embedder, selection: Selection):
    """The rung of the rows one sweep of the unit question under selection gives."""
    rows = list(build_sweeper(directory, embedder).rows(question("rung-probe"), selection))
    return rows[0].rung


def key(pipeline):
    """A standard pipeline as the plain tuple its cells and rows name it by."""
    return (pipeline.chunker, pipeline.size, pipeline.ranking)


def scored_row(rung, question_id, fmt, pipeline, every_field, *, fraction, budget=8000, k=10, split="tuning"):
    """One scored row of a standard pipeline (or, with pipeline None, of a rung that has no chunker)."""
    return Row(
        question=question_id,
        format=fmt,
        kind="find_unit",
        split=split,
        rung=rung,
        chunker=None if pipeline is None else pipeline.chunker,
        size=None if pipeline is None else pipeline.size,
        ranking=FIRST_PIPELINE.ranking if pipeline is None else pipeline.ranking,
        budget=budget,
        k=k,
        every_field=every_field,
        fraction=fraction,
        note=None,
    )


def format_rows(rung, fmt, pipeline, arrivals, *, budget=8000, k=10, split="tuning"):
    """One row per question of fmt under one standard setting: question i arrives when arrivals[i] is true, its fraction
    1.0 when it arrives and 0.0 when it does not."""
    return [
        scored_row(
            rung,
            f"{fmt}-q{index}",
            fmt,
            pipeline,
            arrived,
            fraction=float(arrived),
            budget=budget,
            k=k,
            split=split,
        )
        for index, arrived in enumerate(arrivals)
    ]
