"""The two unseen formats of the final comparison, GeoJSON and Azure ARM templates: their pinned sources and the
out-of-the-box result. The result is what the derive command and a build do with a format's metaschema and documents, no
hand edit to the mapping and none substituted when one fails: either a retriever per document, or the failure and its
message.

    uv run eval/corpus/fetch_unseen.py
    uv run python -m jsonrag_eval.unseen_formats OUTPUT.json

The fetch script checks every sha256 against the committed pin, `eval/corpus/unseen_sources.lock.json`, and writes the
files to `eval/corpus/data/unseen/` (gitignored); they are never committed. Only the corpus scripts download.
"""

import argparse
import contextlib
import io
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from jsonrag.contracts import Frozen
from jsonrag.derive import write_mapping
from jsonrag.mapping import Mapping, load_mapping
from jsonrag_eval.fhir_transfer import StubEmbedder
from jsonrag_eval.queries import CORPUS
from jsonrag_eval.scripted_questions import make_class

LOCK = CORPUS.parent / "unseen_sources.lock.json"
UnseenFormat = Literal["geojson", "azure-arm"]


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
        return CORPUS / self.target


class _Lock(BaseModel):
    description: str
    entries: tuple[UnseenSource, ...]


class DocumentOutcome(Frozen):
    document: str
    built: bool
    message: str | None = None


class OutOfTheBox(Frozen):
    """One format's out-of-the-box result. `stage` names where it failed, `derive` or `build`; a derive that fails, or a
    mapping that builds no retriever class, leaves `documents` empty, since nothing was built on it."""

    format: UnseenFormat
    is_success: bool
    stage: Literal["derive", "build"] | None = None
    message: str | None = None
    documents: tuple[DocumentOutcome, ...] = ()


def read_sources(lock: Path = LOCK) -> tuple[UnseenSource, ...]:
    """The pinned sources, each with a commit, a sha256, and an MIT or public-domain licence (the model refuses any
    other value)."""
    return _Lock.model_validate_json(lock.read_text(encoding="utf-8")).entries


def _message(error: Exception) -> str:
    return f"{type(error).__name__}: {error}"


def derive_mapping(metaschema: Path, documents: Sequence[Path], mapping_file: Path) -> Mapping:
    """The mapping the derive command writes from the metaschema and the documents, loaded back as written. The command
    prints its candidates, which nothing here keeps."""
    with contextlib.redirect_stdout(io.StringIO()):
        write_mapping(str(metaschema), documents, mapping_file)
    return load_mapping(mapping_file)


def derive_and_build(unseen: UnseenFormat, sources: Sequence[UnseenSource], work: Path) -> OutOfTheBox:
    """Derive one mapping from the format's documents with the derive command, then build a retriever on each document
    with the mapping as written. Every failure is the result, with its message."""
    own = [source for source in sources if source.format == unseen]
    (metaschema,) = (source.file for source in own if source.role == "metaschema")
    documents = [source.file for source in own if source.role == "document"]
    mapping_file = work / f"{unseen}.mapping.json"
    try:
        mapping = derive_mapping(metaschema, documents, mapping_file)
    except Exception as error:  # noqa: BLE001  any derive failure is the format's result, with its message
        return OutOfTheBox(format=unseen, is_success=False, stage="derive", message=_message(error))
    try:
        retriever_class = make_class(metaschema, mapping)
    except Exception as error:  # noqa: BLE001  a mapping that builds no retriever is the format's result, with its message
        return OutOfTheBox(format=unseen, is_success=False, stage="build", message=_message(error))
    outcomes = []
    with tempfile.TemporaryDirectory() as cache:
        for document in documents:
            try:
                retriever_class(document, embedder=StubEmbedder(), cache_directory=Path(cache))
                outcomes.append(DocumentOutcome(document=document.name, built=True))
            except Exception as error:  # noqa: BLE001  any build failure is the document's result, with its message
                outcomes.append(DocumentOutcome(document=document.name, built=False, message=_message(error)))
    failed = [outcome for outcome in outcomes if not outcome.built]
    return OutOfTheBox(
        format=unseen,
        is_success=not failed,
        stage=None if not failed else "build",
        message=None if not failed else f"{len(failed)} of {len(outcomes)} documents did not build",
        documents=tuple(outcomes),
    )


def run_setup(output: Path, sources: Sequence[UnseenSource] | None = None) -> list[OutOfTheBox]:
    """Both formats' out-of-the-box results, written to `output` as JSON. Run eval/corpus/fetch_unseen.py first."""
    sources = read_sources() if sources is None else sources
    with tempfile.TemporaryDirectory() as work:
        results = [derive_and_build(unseen, sources, Path(work)) for unseen in ("geojson", "azure-arm")]
    output.write_text(
        "[" + ",\n".join(result.model_dump_json(indent=1) for result in results) + "]\n", encoding="utf-8"
    )
    return results


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m jsonrag_eval.unseen_formats")
    parser.add_argument("output", type=Path, help="where the two out-of-the-box results are written, as JSON")
    arguments = parser.parse_args()
    for result in run_setup(arguments.output):
        print(result.format, "built" if result.is_success else f"failed at {result.stage}: {result.message}")


if __name__ == "__main__":
    main()
