"""What the saved-build tests share (MVP spec, Behaviour 18 to 22, Failure 44 and 45): an embedder of any model and
revision, a small OpenAPI document, and the reading and rewriting of a saved build's parts.

A saved build is read here with zipfile, json and hashlib alone, never with the product, so a slip of its writer cannot
be shared by its reader. `rewrite` makes the damaged and the altered files: with `rehash` the manifest's sha256 of each
changed part is brought up to date, so what is left wrong is the part's content and not its hash.

It imports nothing but the embedder protocol from the product, because child processes import it too.

PETS has three operations. Its one unneeded key (`cache`) and its one boolean written as a string are the two coercions
of a build. `x-team` is a key no mapping declares, with one value in each of two operations. The description of
`listOwners` alone is 500 tokens, so a budget of 400 cannot hold its render. No object's keys are in
alphabetical order.
"""

import hashlib
import json
import zipfile

import numpy as np

from jsonrag.protocols import Embedder

MANIFEST = "manifest.json"
MODEL = "toy/saved-build-embedder"
REVISION = "2222222222222222222222222222222222222222"

LIST_PETS = "/paths/~1pets/get"
ADD_PET = "/paths/~1pets/post"
LIST_OWNERS = "/paths/~1owners/get"
PET = "/components/schemas/Pet"
QUERY = "which call lists every owner"


def answer_with(name):
    schema = {"$ref": f"#/components/schemas/{name}"}
    return {"200": {"description": "Done", "content": {"application/json": {"schema": schema}}}}


PETS = {
    "openapi": "3.0.3",
    "info": {"title": "Adoption Desk", "version": "1.0.0"},
    "paths": {
        "/pets": {
            "get": {
                "summary": "List every pet",
                "operationId": "listPets",
                "tags": ["pets"],
                "x-team": "kennel",
                "cache": {"ttl": 60},
                "parameters": [{"name": "limit", "in": "query", "required": "false", "schema": {"type": "integer"}}],
                "responses": answer_with("Pet"),
            },
            "post": {
                "summary": "Add a pet",
                "operationId": "addPet",
                "tags": ["pets"],
                "responses": answer_with("Pet"),
            },
        },
        "/owners": {
            "get": {
                "summary": "List every owner",
                "operationId": "listOwners",
                "tags": ["owners"],
                "x-team": "desk",
                "description": " ".join(["hello"] * 500),
                "responses": answer_with("Owner"),
            }
        },
    },
    "components": {
        "schemas": {
            "Pet": {
                "type": "object",
                "properties": {"name": {"type": "string"}, "owner": {"$ref": "#/components/schemas/Owner"}},
                "description": "A pet of the café, 犬 or 猫",
            },
            "Owner": {"type": "object", "properties": {"email": {"type": "string", "format": "email"}}},
        }
    },
}
PETS_TEXT = json.dumps(PETS)


class NamedEmbedder(Embedder):
    """One deterministic unit-length row per text, under the model and revision given."""

    def __init__(self, model=MODEL, revision=REVISION):
        self._model = model
        self._revision = revision

    @property
    def model(self):
        return self._model

    @property
    def revision(self):
        return self._revision

    @property
    def input_limit(self):
        return 512

    def count_tokens(self, texts, mode):
        return [len(text.split()) + 2 for text in texts]

    def embed(self, texts, mode):
        rows = np.zeros((len(texts), 8), dtype=np.float32)
        for row, text in zip(rows, texts, strict=True):
            digest = hashlib.sha256(f"{mode}: {text}".encode()).digest()
            row[:] = np.frombuffer(digest[:8], dtype=np.uint8).astype(np.float32) + 1.0
        return rows / np.linalg.norm(rows, axis=1, keepdims=True)


def hash_bytes(content):
    return hashlib.sha256(content).hexdigest()


def read_parts(path):
    """The bytes of every part of a saved build, the manifest included, by name."""
    with zipfile.ZipFile(path) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def read_manifest(path):
    return json.loads(read_parts(path)[MANIFEST])


def write_parts(path, parts):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as archive:
        for name, content in parts.items():
            archive.writestr(name, content)
    return path


def rewrite(source, target, changes, *, rehash):
    """A copy of a saved build at `target` with the content of each part in `changes` set, or the part left out where
    the content is None. With `rehash` the manifest names the sha256 of each changed part."""
    parts = read_parts(source)
    unknown = sorted(set(changes) - set(parts))
    assert unknown == [], f"the saved build has no part {unknown}; it has {sorted(parts)}"
    parts.update(changes)
    kept = {name: content for name, content in parts.items() if content is not None}
    if rehash:
        manifest = json.loads(kept[MANIFEST])
        for record in manifest["parts"]:
            record["sha256"] = hash_bytes(kept[record["name"]])
        kept[MANIFEST] = json.dumps(manifest).encode()
    return write_parts(target, kept)


def change_manifest(source, target, **fields):
    """A copy of a saved build whose manifest has the fields given."""
    manifest = {**read_manifest(source), **fields}
    return rewrite(source, target, {MANIFEST: json.dumps(manifest).encode()}, rehash=False)
