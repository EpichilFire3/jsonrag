"""The sweep's commands: tune, choose, the held-out run (repeatable against a later product version), the embedder check
and the embedding fills. Nothing here runs unless a person runs it; the paid and Kaggle commands are the attended run's.

    uv run python -m jsonrag_eval.sweep_run tune RECORDS ROOT OUTPUT --cache DIR
    uv run python -m jsonrag_eval.sweep_run held-out RECORDS ROOT CHOICES OUTPUT --cache DIR
    uv run python -m jsonrag_eval.sweep_run check RECORDS ROOT CHOICES OUTPUT --cache DIR --cost-log FILE [--cap USD]
    uv run python -m jsonrag_eval.sweep_run embed-local RECORDS ROOT --cache DIR
    uv run python -m jsonrag_eval.sweep_run kaggle-upload RECORDS ROOT NAME --cache DIR --work DIR
    uv run python -m jsonrag_eval.sweep_run kaggle-download RECORDS ROOT NAME --cache DIR --work DIR

`tune` runs the tuning questions and writes the rows, the choice and the table; `held-out` runs the held-out questions at
the choice the file holds, under a label (the commit it ran from), beside any earlier label's rows. A recorded run starts
only from a clean tree at a commit reachable from development (`runs.check_recordable`); `--scratch` runs from any tree
and takes the label `scratch`.
"""

import argparse
import os
import sys
import tempfile
from collections.abc import Iterable
from pathlib import Path
from typing import get_args

from pydantic import JsonValue

from jsonrag.embedding_cache import FileEmbeddingCache
from jsonrag.known_retrievers import (
    CycloneDX15Retriever,
    FHIRR4Retriever,
    KubernetesCRDV1Retriever,
    Postman21Retriever,
    SARIF210Retriever,
)
from jsonrag.local_embedder import LocalEmbedder, default_embedder
from jsonrag.openapi_retrievers import OpenAPI30Retriever, OpenAPI31Retriever, Swagger20Retriever
from jsonrag.protocols import Embedder
from jsonrag.retriever import Retriever
from jsonrag_eval.agent_run import KEY_NAME
from jsonrag_eval.question_sets import QuestionRecords, SplitQuestion
from jsonrag_eval.runs import RunEnd, RunPermit, build_manifest, check_recordable, write_manifest
from jsonrag_eval.scripted_questions import make_class
from jsonrag_eval.spend import CostLog
from jsonrag_eval.sweep import FULL_SELECTION, Row, Sweeper, sweep
from jsonrag_eval.sweep_choice import Choices, choose, tabulate, write_table
from jsonrag_eval.sweep_embedding import (
    LARGE_MODEL,
    LARGE_REVISION,
    SPEND_CAP_USD,
    check_selections,
    compare,
    data_class_of,
    embed_restricted,
    kaggle_filler,
    large_embedder,
    project_spend,
    texts_by_class,
)
from jsonrag_eval.sweep_rungs import RungUnavailable
from jsonrag_eval.unseen_formats import UnseenFormat, derive_mapping, read_sources

SCRATCH_LABEL = "scratch"


def known_class(document: JsonValue) -> type[Retriever] | None:
    """The shipped retriever class of a document, by what the document declares of itself."""
    if not isinstance(document, dict):
        return None
    version = str(document.get("openapi", ""))
    if version.startswith("3.1"):
        return OpenAPI31Retriever
    if version.startswith("3.0"):
        return OpenAPI30Retriever
    if document.get("swagger") == "2.0":
        return Swagger20Retriever
    if document.get("bomFormat") == "CycloneDX":
        return CycloneDX15Retriever
    if "resourceType" in document:
        return FHIRR4Retriever
    if document.get("kind") == "CustomResourceDefinition":
        return KubernetesCRDV1Retriever
    info = document.get("info")
    if isinstance(info, dict) and "collection/v2.1" in str(info.get("schema", "")):
        return Postman21Retriever
    if "runs" in document and "sarif" in str(document.get("$schema", "")):
        return SARIF210Retriever
    return None


class Classes:
    """The retriever class of a document: a shipped one by what it declares, or for an unseen format the class the derive
    command writes from the format's metaschema and documents, once, with no hand edit. A derive or build that fails is
    RungUnavailable with its message, which the sweep records for the jsonrag rungs (spec Failure 37)."""

    def __init__(self, work: Path) -> None:
        self._work = work
        self._derived: dict[str, type[Retriever] | RungUnavailable] = {}

    def __call__(self, name: str, document: JsonValue) -> type[Retriever]:
        source, _, rest = name.partition("/")
        if source == "unseen":
            unseen = rest.partition("/")[0]
            if unseen not in get_args(UnseenFormat):
                raise RungUnavailable(f"{name} names no unseen format")
            return self._derive(unseen)
        found = known_class(document)
        if found is None:
            raise RungUnavailable(f"{name} declares no format a shipped retriever class reads")
        return found

    def _derive(self, unseen: str) -> type[Retriever]:
        if unseen not in self._derived:
            self._derived[unseen] = self._build(unseen)
        built = self._derived[unseen]
        if isinstance(built, RungUnavailable):
            raise built
        return built

    def _build(self, unseen: str) -> type[Retriever] | RungUnavailable:
        own = [source for source in read_sources() if source.format == unseen]
        (metaschema,) = (source.file for source in own if source.role == "metaschema")
        documents = [source.file for source in own if source.role == "document"]
        mapping_file = self._work / f"{unseen}.mapping.json"
        try:
            return make_class(metaschema, derive_mapping(metaschema, documents, mapping_file))
        except Exception as error:  # noqa: BLE001  any derive or build failure is the format's result, with its message
            return RungUnavailable(f"{type(error).__name__}: {error}")


def read_records(path: Path) -> QuestionRecords:
    return QuestionRecords.model_validate_json(path.read_text(encoding="utf-8"))


def write_rows(path: Path, rows: Iterable[Row]) -> int:
    count = 0
    with path.open("x", encoding="utf-8") as file:
        for row in rows:
            file.write(row.model_dump_json() + "\n")
            count += 1
    return count


def read_rows(path: Path) -> list[Row]:
    return [Row.model_validate_json(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def questions_of(records: QuestionRecords, split: str, only_open: bool = False) -> list[SplitQuestion]:
    """The questions of one split, read at the point a run needs them."""
    return [q for q in records.questions if q.split == split and (not only_open or data_class_of(q.document) == "open")]


def tune(sweeper: Sweeper, records: QuestionRecords, output: Path) -> Choices:
    """The tuning questions swept, the choice made on them and written with the rows and the table. `output` must not hold
    an earlier tuning; an existing empty directory is accepted."""
    output.mkdir(parents=True, exist_ok=True)
    if any((output / name).exists() for name in ("rows.jsonl", "choices.json", "table.md")):
        raise FileExistsError(f"{output} already holds a tuning")
    rows = list(sweep(sweeper, questions_of(records, "tuning")))
    write_rows(output / "rows.jsonl", rows)
    choices = choose(rows)
    (output / "choices.json").write_text(choices.model_dump_json(indent=1) + "\n", encoding="utf-8")
    (output / "table.md").write_text(write_table(tabulate(rows, choices)), encoding="utf-8")
    return choices


def held_out(sweeper: Sweeper, records: QuestionRecords, choices: Choices, output: Path, label: str) -> Path:
    """The held-out questions swept, written under `output/<label>`: a rerun under a later label sits beside the first and a
    label already there is refused. The choice is read, never made: no held-out row reaches `choose`."""
    directory = output / label
    directory.mkdir(parents=True)
    rows = list(sweep(sweeper, questions_of(records, "held_out")))
    write_rows(directory / "rows.jsonl", rows)
    (directory / "table.md").write_text(write_table(tabulate(rows, choices)), encoding="utf-8")
    return directory


def embedder_check(
    sweeper: Sweeper, records: QuestionRecords, choices: Choices, output: Path, label: str, bge_rows: Path
) -> Path:
    """The open-data held-out questions swept again with the embedder `sweeper` holds (text-embedding-3-large), for each
    chosen standard pipeline and the recipe pipeline, and the figures laid beside the bge-base rows of the same label."""
    open_questions = questions_of(records, "held_out", only_open=True)
    selections = check_selections(choices, (q.format for q in open_questions))
    directory = output / label
    directory.mkdir(parents=True)
    rows = [row for q in open_questions for row in sweeper.rows(q, selections[q.format])]
    write_rows(directory / "rows.jsonl", rows)
    beside = compare(read_rows(bge_rows), rows, choices)
    (directory / "beside.jsonl").write_text("".join(b.model_dump_json() + "\n" for b in beside), encoding="utf-8")
    return directory


def recording_permit(is_scratch: bool, repo: Path, output: Path) -> RunPermit | None:
    """The permit of a recorded run, None for a scratch run. What `output` already holds does not make the tree dirty."""
    if is_scratch:
        return None
    is_inside = output.resolve().is_relative_to(repo.resolve())
    return check_recordable(repo, outputs=output if is_inside else None)


def recording_label(permit: RunPermit | None) -> str:
    return SCRATCH_LABEL if permit is None else permit.commit


def record_manifest(
    repo: Path,
    directory: Path,
    permit: RunPermit | None,
    argv: list[str],
    models: dict[str, str],
    cost_usd: float = 0.0,
) -> None:
    """The recorded run's manifest, naming its commit, beside its rows; a scratch run writes none. No balance is read, so
    the credit figures are zero."""
    if permit is None:
        return
    end = RunEnd(
        config=" ".join(argv),
        model_revisions=models,
        cost_usd=cost_usd,
        credit_before=0.0,
        credit_after=0.0,
        diagnostics=(),
        tables={},
    )
    write_manifest(directory, build_manifest(repo, end, permit))


def make_sweeper(arguments: argparse.Namespace, embedder: Embedder) -> Sweeper:
    return Sweeper(arguments.root, Classes(Path(tempfile.mkdtemp())), embedder, arguments.cache)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m jsonrag_eval.sweep_run")
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name: str, *positional: str) -> argparse.ArgumentParser:
        each = commands.add_parser(name)
        each.add_argument("records", type=Path, help="the question records")
        each.add_argument("root", type=Path, help="the directory the documents are named from")
        for argument in positional:
            each.add_argument(argument, type=Path if argument in ("choices", "output", "work") else str)
        each.add_argument("--cache", type=Path, required=True, help="the shared embedding cache")
        each.add_argument("--scratch", action="store_true", help="run from any tree, labelled scratch")
        return each

    command("tune", "output")
    command("held-out", "choices", "output")
    check = command("check", "choices", "output")
    check.add_argument("--cost-log", type=Path, required=True)
    check.add_argument(
        "--bge-rows", type=Path, required=True, help="the held-out rows of the same label under bge-base"
    )
    check.add_argument("--cap", type=float, default=SPEND_CAP_USD)
    command("embed-local")
    for name in ("kaggle-upload", "kaggle-download"):
        command(name, "name").add_argument("--work", type=Path, required=True)
    arguments = parser.parse_args(argv)
    records = read_records(arguments.records)
    repo = Path.cwd()

    if arguments.command in ("tune", "held-out", "embed-local", "kaggle-upload", "kaggle-download"):
        embedder: Embedder = default_embedder()
        sweeper = make_sweeper(arguments, embedder)
    if arguments.command == "tune":
        permit = recording_permit(arguments.scratch, repo, arguments.output)
        print(tune(sweeper, records, arguments.output).model_dump_json())
        record_manifest(repo, arguments.output, permit, sys.argv, {})
    elif arguments.command == "held-out":
        choices = Choices.model_validate_json(arguments.choices.read_text(encoding="utf-8"))
        permit = recording_permit(arguments.scratch, repo, arguments.output)
        directory = held_out(sweeper, records, choices, arguments.output, recording_label(permit))
        record_manifest(repo, directory, permit, sys.argv, {})
        print(directory)
    elif arguments.command == "check":
        choices = Choices.model_validate_json(arguments.choices.read_text(encoding="utf-8"))
        permit = recording_permit(arguments.scratch, repo, arguments.output)
        key = os.environ.get(KEY_NAME)
        if not key:
            raise OSError(f"the environment variable {KEY_NAME} is not set")
        log = CostLog(arguments.cost_log, arguments.cap)
        large = large_embedder(key, log)
        sweeper = make_sweeper(arguments, large)
        open_questions = questions_of(records, "held_out", only_open=True)
        texts = texts_by_class(sweeper, open_questions, check_selections(choices, (q.format for q in open_questions)))[
            "open"
        ]
        projection = project_spend(large, FileEmbeddingCache(arguments.cache), texts, log.total, arguments.cap)
        print(
            f"{projection.tokens} tokens, USD {projection.cost_usd:.4f}, logged USD {log.total:.4f}, cap USD {arguments.cap}"
        )
        if not projection.is_within_cap:
            raise SystemExit("the projection passes the cap: stopped before the first request")
        directory = embedder_check(
            sweeper, records, choices, arguments.output, recording_label(permit), arguments.bge_rows
        )
        record_manifest(repo, directory, permit, sys.argv, {LARGE_MODEL: LARGE_REVISION}, log.total)
        print(directory)
    else:
        by_class = texts_by_class(
            sweeper, questions_of(records, "held_out") + questions_of(records, "tuning"), FULL_SELECTION
        )
        _fill(arguments, embedder, by_class)


def _fill(arguments: argparse.Namespace, embedder: Embedder, by_class: dict) -> None:
    """Restricted texts are embedded here; open ones go to Kaggle by the two-step fill, never the restricted ones."""
    cache = FileEmbeddingCache(arguments.cache)
    if arguments.command == "embed-local":
        print(embed_restricted(embedder, cache, by_class["restricted"]), "restricted texts embedded here")
        return
    assert isinstance(embedder, LocalEmbedder)
    filler = kaggle_filler(embedder, "open", arguments.name, arguments.work)
    if arguments.command == "kaggle-upload":
        filler.upload(by_class["open"], "document")
    else:
        print("lowest cosine", filler.download(cache, by_class["open"], "document"))


if __name__ == "__main__":
    main()
