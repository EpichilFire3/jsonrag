"""The two unseen formats of the final comparison, GeoJSON and Azure ARM templates: their pinned sources, the fetch that
checks every sha256, and the out-of-the-box result. The result is what the derive command and a build do with a format's
metaschema and documents, no hand edit to the mapping and none substituted when one fails: either a retriever per
document, or the failure and its message.

    uv run python -m jsonrag_eval.unseen_formats fetch
    uv run python -m jsonrag_eval.unseen_formats setup OUTPUT.json

The files go to `eval/corpus/data/unseen/` (gitignored) and are never committed; the committed pin is
`eval/corpus/unseen_sources.lock.json`.
"""

import argparse
import contextlib
import hashlib
import io
import tempfile
import urllib.request
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from jsonrag.contracts import Frozen
from jsonrag.derive import write_mapping
from jsonrag.mapping import load_mapping
from jsonrag_eval.fhir_transfer import StubEmbedder
from jsonrag_eval.queries import CORPUS
from jsonrag_eval.scripted_questions import make_class

LOCK = CORPUS.parent / "unseen_sources.lock.json"
DATA = CORPUS / "unseen"
OPEN_LICENCES = ("MIT", "public domain")
UnseenFormat = Literal["geojson", "azure-arm"]
Fetcher = Callable[[str], bytes]


class UnseenSource(Frozen):
    """One pinned file: the metaschema or a document of an unseen format."""

    format: UnseenFormat
    role: Literal["metaschema", "document"]
    target: str
    raw_url: str
    repo: str
    commit: str
    path: str
    licence: Literal["MIT", "public domain"]
    licence_source: str
    holder: str
    sha256: str
    bytes: int

    @property
    def file(self) -> Path:
        return DATA.parent / self.target


class _Lock(BaseModel):
    description: str
    entries: tuple[UnseenSource, ...]


class FetchFailure(Exception):
    """A pinned file did not download, or its sha256 is not the pin's."""


class DocumentOutcome(Frozen):
    document: str
    built: bool
    message: str | None = None


class OutOfTheBox(Frozen):
    """One format's out-of-the-box result. `stage` names where it failed, `derive` or `build`; a derive that fails leaves
    `documents` empty, since nothing was built on a mapping that was never written."""

    format: UnseenFormat
    is_success: bool
    stage: Literal["derive", "build"] | None = None
    message: str | None = None
    documents: tuple[DocumentOutcome, ...] = ()


def read_sources(lock: Path = LOCK) -> tuple[UnseenSource, ...]:
    """The pinned sources, each with a commit, a sha256, and an MIT or public-domain licence (the model refuses any
    other value)."""
    return _Lock.model_validate_json(lock.read_text(encoding="utf-8")).entries


def _download(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=120) as reply:
        return reply.read()


def fetch_sources(sources: Sequence[UnseenSource], download: Fetcher = _download) -> list[Path]:
    """Download each file that is not already on disk with its pinned sha256, and leave it at its target. Raises
    FetchFailure, naming the file, for a download that fails or a hash that differs; nothing is written for it."""
    written = []
    for source in sources:
        if source.file.is_file() and hashlib.sha256(source.file.read_bytes()).hexdigest() == source.sha256:
            continue
        body = download(source.raw_url)
        if hashlib.sha256(body).hexdigest() != source.sha256:
            raise FetchFailure(f"{source.raw_url}: sha256 is not the pinned {source.sha256}")
        source.file.parent.mkdir(parents=True, exist_ok=True)
        source.file.write_bytes(body)
        written.append(source.file)
    return written


def derive_and_build(
    unseen: UnseenFormat, sources: Sequence[UnseenSource], work: Path, embedder: object | None = None
) -> OutOfTheBox:
    """Derive one mapping from the format's documents with the derive command, then build a retriever on each document
    with the mapping as written. Every failure is the result, with its message."""
    own = [source for source in sources if source.format == unseen]
    (metaschema,) = (source.file for source in own if source.role == "metaschema")
    documents = [source.file for source in own if source.role == "document"]
    mapping_file = work / f"{unseen}.mapping.json"
    try:
        with contextlib.redirect_stdout(io.StringIO()):  # the command prints its candidates; the result keeps none
            write_mapping(str(metaschema), documents, mapping_file)
        mapping = load_mapping(mapping_file)
    except Exception as error:  # noqa: BLE001  any derive failure is the format's result, with its message
        return OutOfTheBox(format=unseen, is_success=False, stage="derive", message=f"{type(error).__name__}: {error}")
    retriever_class = make_class(metaschema, mapping)
    outcomes = []
    with tempfile.TemporaryDirectory() as cache:
        for document in documents:
            try:
                retriever_class(document, embedder=embedder or StubEmbedder(), cache_directory=Path(cache))
                outcomes.append(DocumentOutcome(document=document.name, built=True))
            except Exception as error:  # noqa: BLE001  any build failure is the document's result, with its message
                outcomes.append(
                    DocumentOutcome(document=document.name, built=False, message=f"{type(error).__name__}: {error}")
                )
    failed = [outcome for outcome in outcomes if not outcome.built]
    return OutOfTheBox(
        format=unseen,
        is_success=not failed,
        stage=None if not failed else "build",
        message=None if not failed else f"{len(failed)} of {len(outcomes)} documents did not build",
        documents=tuple(outcomes),
    )


def run_setup(output: Path, sources: Sequence[UnseenSource] | None = None) -> list[OutOfTheBox]:
    """Both formats' out-of-the-box results, written to `output` as JSON. Fetch first."""
    sources = read_sources() if sources is None else sources
    with tempfile.TemporaryDirectory() as work:
        results = [derive_and_build(unseen, sources, Path(work)) for unseen in ("geojson", "azure-arm")]
    output.write_text(
        "[" + ",\n".join(result.model_dump_json(indent=1) for result in results) + "]\n", encoding="utf-8"
    )
    return results


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m jsonrag_eval.unseen_formats")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("fetch", help="download the pinned files into eval/corpus/data/unseen/")
    setup = commands.add_parser("setup", help="derive and build each unseen format; write the results")
    setup.add_argument("output", type=Path)
    arguments = parser.parse_args()
    if arguments.command == "fetch":
        print(f"fetched {len(fetch_sources(read_sources()))} files")
        return
    for result in run_setup(arguments.output):
        print(result.format, "built" if result.is_success else f"failed at {result.stage}: {result.message}")


if __name__ == "__main__":
    main()
