"""The third-party metaschemas the shipped classes use: where each is published, its pinned sha256, and the directory of
the user's cache that `python -m jsonrag.download_metaschemas` fills and every class reads. The package holds none of them.

A file that is missing, or whose sha256 is not the pinned one, is never read: `metaschema` raises the error that names
the command.
"""

import hashlib
from collections.abc import Iterator
from pathlib import Path
from typing import Literal, NamedTuple

COMMAND = "python -m jsonrag.download_metaschemas"
_OAS = "https://spec.openapis.org/oas"
_CYCLONEDX = "https://raw.githubusercontent.com/CycloneDX/specification/268705713f7096049b94bff0ad7a069ed693c350/schema"
_YANNH = "https://raw.githubusercontent.com/yannh/kubernetes-json-schema/a64000ec7cecb7d86ae4253c596abdeb6c0c0e14"
_SARIF = "https://raw.githubusercontent.com/oasis-tcs/sarif-spec/ffa72eb4d4d7504ac43736489b0444aff7afdd74/Schemata"


def metaschema_directory() -> Path:
    """The one directory of the user's cache, beside the embedding cache, that every checkout and environment shares."""
    return Path("~/.cache/json-rag/metaschemas").expanduser()


class MetaschemaFile(NamedTuple):
    """A published file: the name it has in the directory, its `$id` (`id` in draft 4, an empty fragment left off), where
    it is fetched from and the sha256 of what is fetched, the edit the product makes to it (the file in the directory is
    the edited one, whose sha256 is pinned too), the licence it is published under and the files it refers to."""

    name: str
    id: str
    url: str
    source_sha256: str
    sha256: str
    edit: Literal["schema_base", "crd"] | None
    licence: str
    uses: tuple[str, ...] = ()


_OAI = "Apache-2.0 (OpenAPI Initiative)"
FILES = (
    MetaschemaFile(
        "swagger-2.0-schema.json",
        "http://swagger.io/v2/schema.json",
        f"{_OAS}/2.0/schema/2017-08-27",
        "b36871c8016292c5e66dd3b203e69aeff98bfef97e0b3c67c1909036095586a5",
        "b36871c8016292c5e66dd3b203e69aeff98bfef97e0b3c67c1909036095586a5",
        None,
        _OAI,
    ),
    MetaschemaFile(
        "oas-3.0-schema.json",
        f"{_OAS}/3.0/schema/2024-10-18",
        f"{_OAS}/3.0/schema/2024-10-18",
        "2385f5bbb8c37878daae73baeabe7f34b2f022a4a8c049329ee61f71796f039c",
        "2385f5bbb8c37878daae73baeabe7f34b2f022a4a8c049329ee61f71796f039c",
        None,
        _OAI,
    ),
    MetaschemaFile(
        "oas-3.1-schema.json",
        f"{_OAS}/3.1/schema/2025-11-23",
        f"{_OAS}/3.1/schema/2025-11-23",
        "1b8ccc6e34234b17536f2dd0eb3597142a32bd108438cd42471a5fca4c1a07ef",
        "1b8ccc6e34234b17536f2dd0eb3597142a32bd108438cd42471a5fca4c1a07ef",
        None,
        _OAI,
    ),
    MetaschemaFile(
        "oas-3.1-schema-base.json",
        f"{_OAS}/3.1/schema-base/2025-11-23",
        f"{_OAS}/3.1/schema-base/2025-11-23",
        "ab0bde84a429f43f280624f645a19d05c90b626e63862d7278074a465a20ff54",
        "09decb4d97e452c02a65ffe6b982413307129998bb3e551fdb04adc416fb1123",
        "schema_base",
        _OAI,
        ("oas-3.1-schema.json", "oas-3.1-dialect.json", "oas-3.1-meta.json"),
    ),
    MetaschemaFile(
        "oas-3.1-dialect.json",
        f"{_OAS}/3.1/dialect/2024-11-10",
        f"{_OAS}/3.1/dialect/2024-11-10",
        "647f32dfff64949d5020a28ecd1af4ffeffb1e9c695f861a52255a8004e07460",
        "647f32dfff64949d5020a28ecd1af4ffeffb1e9c695f861a52255a8004e07460",
        None,
        _OAI,
        ("oas-3.1-meta.json",),
    ),
    MetaschemaFile(
        "oas-3.1-meta.json",
        f"{_OAS}/3.1/meta/2024-11-10",
        f"{_OAS}/3.1/meta/2024-11-10",
        "80706a9a404affedbf84ac4dc1328c9ce0d2a00804cdfc4d95c0ddd0053121dd",
        "80706a9a404affedbf84ac4dc1328c9ce0d2a00804cdfc4d95c0ddd0053121dd",
        None,
        _OAI,
    ),
    MetaschemaFile(
        "bom-1.5.schema.json",
        "http://cyclonedx.org/schema/bom-1.5.schema.json",
        f"{_CYCLONEDX}/bom-1.5.schema.json",
        "2d956c1d05c092695457a91f3b5c57c749793c013ec224a0935807cfc8ae4480",
        "2d956c1d05c092695457a91f3b5c57c749793c013ec224a0935807cfc8ae4480",
        None,
        "Apache-2.0 (CycloneDX contributors)",
        ("spdx.schema.json", "jsf-0.82.schema.json"),
    ),
    MetaschemaFile(
        "spdx.schema.json",
        "http://cyclonedx.org/schema/spdx.schema.json",
        f"{_CYCLONEDX}/spdx.schema.json",
        "4b345e2329f209f34e960ae2a8e7cb46a166907e6a45e94978565925dc47b359",
        "4b345e2329f209f34e960ae2a8e7cb46a166907e6a45e94978565925dc47b359",
        None,
        "Apache-2.0 (CycloneDX contributors)",
    ),
    MetaschemaFile(
        "jsf-0.82.schema.json",
        "http://cyclonedx.org/schema/jsf-0.82.schema.json",
        f"{_CYCLONEDX}/jsf-0.82.schema.json",
        "8bae002c25e723db7ee1f26afde680ae1a2b1a8f6b4b4b0fd65dc3becb090aae",
        "8bae002c25e723db7ee1f26afde680ae1a2b1a8f6b4b4b0fd65dc3becb090aae",
        None,
        "Apache-2.0 (Anders Rundgren, by its own $comment)",
    ),
    MetaschemaFile(
        "kubernetes-crd-v1.json",
        "urn:kubernetes:crd:v1",
        f"{_YANNH}/v1.31.0/_definitions.json",
        "c588bcd318298193c3774dbe58d2e2356b8e847eafa2a1d53c52bf4eea089517",
        "1f9d41464808fe9ab1640624499e45100fe4bd8b39f14b9d35bc8a1d89730eee",
        "crd",
        "Apache-2.0 (the Kubernetes Authors; yannh/kubernetes-json-schema, Gareth Rushgrove and Yann Hamon)",
        ("oas-3.0-schema.json",),
    ),
    MetaschemaFile(
        "postman-2.1.0-collection.json",
        "https://schema.getpostman.com/json/collection/v2.1.0/",
        "https://schema.postman.com/json/collection/v2.1.0/collection.json",
        "0b99c704ae77a22cdedc841b67212eae9d72cc1fe24389d21b8c6e9ec05889df",
        "0b99c704ae77a22cdedc841b67212eae9d72cc1fe24389d21b8c6e9ec05889df",
        None,
        "as the publisher serves it, with no notice (the Apache-2.0 repository holds its split sources)",
    ),
    MetaschemaFile(
        "sarif-schema-2.1.0.json",
        "https://docs.oasis-open.org/sarif/sarif/v2.1.0/errata01/os/schemas/sarif-schema-2.1.0.json",
        f"{_SARIF}/sarif-schema-2.1.0.json",
        "c3b4bb2d6093897483348925aaa73af03b3e3f4bd4ca38cef26dcb4212a2682e",
        "c3b4bb2d6093897483348925aaa73af03b3e3f4bd4ca38cef26dcb4212a2682e",
        None,
        "OASIS (errata 01 of SARIF 2.1.0)",
    ),
)
BY_NAME = {each.name: each for each in FILES}
BY_ID = {each.id: each for each in FILES}


def read_needed(entry: MetaschemaFile) -> Iterator[MetaschemaFile]:
    """The file and every file it refers to, directly or not."""
    seen: dict[str, MetaschemaFile] = {}
    pending = [entry]
    while pending:
        each = pending.pop()
        if each.name not in seen:
            seen[each.name] = each
            pending.extend(BY_NAME[name] for name in each.uses)
    return iter(seen.values())


def read_state(directory: Path, entry: MetaschemaFile) -> str | None:
    """Why the file in the directory cannot be used: it is missing, or its sha256 is not the pinned one. None when it can."""
    try:
        found = hashlib.sha256((directory / entry.name).read_bytes()).hexdigest()
    except OSError:
        return "is missing"
    return None if found == entry.sha256 else f"has the sha256 {found}, not the pinned {entry.sha256}"
