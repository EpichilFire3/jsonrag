"""Download the third-party metaschemas the shipped classes use, once, into the shared cache.

python -m jsonrag.download_metaschemas

Each file comes from a fixed address over HTTPS and is kept only when its sha256 is the pinned one. A file already in the
directory with its pinned sha256 is left alone, so a second run makes no request. The two files the product edits (the
OpenAPI 3.1 schema-base and the Kubernetes CRD v1 definitions) are made from their published files before the check,
and the edited file's sha256 is pinned too. Nothing else in the package reads the network for a metaschema.
"""

import hashlib
import http.client
import json
import os
import re
import sys
import tempfile
import urllib.request
from pathlib import Path
from typing import NamedTuple

from jsonrag.metaschema_files import FILES, MetaschemaFile, metaschema_directory, read_state

TIMEOUT_SECONDS = 60

_SCHEMA_BASE_COMMENT = (
    "Modified by json-rag from the OpenAPI Initiative's schema-base 2025-11-23, in two rules: $defs.dialect allows both "
    "https://spec.openapis.org/oas/3.1/dialect/base and https://spec.openapis.org/oas/3.1/dialect/2024-11-10 instead of "
    "the second alone, and the reference to $defs.dialect from $defs.schema.properties.$schema is the absolute URI "
    "https://spec.openapis.org/oas/3.1/schema-base/2025-11-23#/$defs/dialect instead of the relative #/$defs/dialect, "
    "which does not resolve in jsonschema. See NOTICE."
)
_CRD_COMMENT = (
    "The CustomResourceDefinition of apiextensions.k8s.io/v1 "
    "(https://kubernetes.io/docs/reference/kubernetes-api/extend-resources/custom-resource-definition-v1/) and the "
    "definitions it reaches, copied from Kubernetes v1.31.0's OpenAPI definitions as yannh/kubernetes-json-schema "
    "publishes them (Apache License 2.0); pruned and given this root and this $id by json-rag. See NOTICE."
)
_CRD_ROOT = "io.k8s.apiextensions-apiserver.pkg.apis.apiextensions.v1.CustomResourceDefinition"
_OAS_DIALECT = "https://spec.openapis.org/oas/3.1/dialect"


class Outcome(NamedTuple):
    """What became of one file: `failure` is None when the file is in the directory with its pinned sha256."""

    file: MetaschemaFile
    failure: str | None
    is_downloaded: bool = False


def _dump(document: object) -> bytes:
    return (json.dumps(document, indent=2, ensure_ascii=False) + "\n").encode()


def _edit_schema_base(raw: bytes) -> bytes:
    """Two rules: `$defs.dialect` allows the standard's base dialect as well, and the reference to it from
    `$defs.schema.properties.$schema` is absolute, which jsonschema resolves; a `$comment` says so."""
    document = json.loads(raw)
    edited = {key: document[key] for key in ("$id", "$schema")} | {"$comment": _SCHEMA_BASE_COMMENT}
    edited |= {key: value for key, value in document.items() if key not in edited}
    definitions = edited["$defs"]
    definitions["dialect"] = {"enum": [f"{_OAS_DIALECT}/base", f"{_OAS_DIALECT}/2024-11-10"]}
    definitions["schema"]["properties"]["$schema"]["$ref"] = f"{document['$id']}#/$defs/dialect"
    return _dump(edited)


def _edit_crd(raw: bytes) -> bytes:
    """The definitions that the CustomResourceDefinition reaches, each unchanged, under a root of their own."""
    definitions = json.loads(raw)["definitions"]
    reached: set[str] = set()
    pending = [_CRD_ROOT]
    while pending:
        name = pending.pop()
        if name not in reached:
            reached.add(name)
            pending.extend(re.findall(r'"\$ref": "#/definitions/([^"]+)"', json.dumps(definitions[name])))
    return _dump(
        {
            "$schema": "http://json-schema.org/draft-07/schema#",
            "$id": "urn:kubernetes:crd:v1",
            "$comment": _CRD_COMMENT,
            "$ref": f"#/definitions/{_CRD_ROOT}",
            "definitions": {name: each for name, each in definitions.items() if name in reached},
        }
    )


_EDITS = {"schema_base": _edit_schema_base, "crd": _edit_crd}


def _fetch(url: str) -> bytes:
    if not url.startswith("https://"):
        raise ValueError(f"{url} is not an HTTPS address")
    # schema.postman.com refuses urllib's default agent, so the request names this command.
    request = urllib.request.Request(url, headers={"User-Agent": "jsonrag-download-metaschemas"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return response.read()


def _write_whole(path: Path, content: bytes) -> None:
    """Move the file into place whole: a failure leaves no file at the path."""
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(content)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def _download_one(directory: Path, entry: MetaschemaFile) -> Outcome:
    if read_state(directory, entry) is None:
        return Outcome(entry, None)
    try:
        raw = _fetch(entry.url)
        found = hashlib.sha256(raw).hexdigest()
        if found != entry.source_sha256:
            return Outcome(entry, f"has the sha256 {found}, not the pinned {entry.source_sha256}")
        content = _EDITS[entry.edit](raw) if entry.edit else raw
        found = hashlib.sha256(content).hexdigest()
        if found != entry.sha256:
            return Outcome(entry, f"edited has the sha256 {found}, not the pinned {entry.sha256}")
        _write_whole(directory / entry.name, content)
    # URLError and HTTPError are OSErrors; a body cut off (IncompleteRead) and a bad status line are not
    except (OSError, http.client.HTTPException, ValueError) as error:
        return Outcome(entry, f"{type(error).__name__}: {error}")
    return Outcome(entry, None, is_downloaded=True)


def download(directory: Path | None = None) -> list[Outcome]:
    """Every file of the shipped classes' metaschemas, in the directory, or its failure. A file that fails is not
    written, and the others go on."""
    target = directory or metaschema_directory()
    target.mkdir(parents=True, exist_ok=True)
    return [_download_one(target, entry) for entry in FILES]


def main() -> None:
    outcomes = download()
    for outcome in outcomes:
        if outcome.failure is None:
            print(f"{'downloaded' if outcome.is_downloaded else 'present   '}  {outcome.file.name}  {outcome.file.url}")
        else:
            print(f"FAILED      {outcome.file.name}  {outcome.file.url}  {outcome.failure}", file=sys.stderr)
    if failed := [outcome for outcome in outcomes if outcome.failure is not None]:
        sys.exit(f"{len(failed)} of {len(outcomes)} metaschemas are not in {metaschema_directory()}")


if __name__ == "__main__":
    main()
