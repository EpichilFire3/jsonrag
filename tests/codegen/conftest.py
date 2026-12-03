"""Small projects for codegen to read: an adapter manifest, a local metaschema and a hand-written mapping, all
about a recipe book, so nothing in them is an OpenAPI fact (core-promotion spec, requirements 1 and 27).

A project lives in its own directory under the test's temporary directory, and the adapter modules a manifest
names live in another, so "codegen writes nothing" is checked by comparing every file of the project before and
after. A module a test imports by name is dropped from sys.modules when the test ends.

`book_class` is the class codegen writes for the failing-book metaschema of failing_books.py, shared by the refusal,
fix and constant-form tests.
"""

import copy
import importlib
import json
import shutil
import sys
from pathlib import Path

import pytest
from failing_books import BOOK_METASCHEMA

from jsonrag import codegen

PACKAGE = Path(codegen.__file__).parent

KITCHEN_METASCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "https://kitchen.example/recipe-book/1",
    "type": "object",
    "required": ["book", "recipes"],
    "properties": {"book": {"type": "string"}, "recipes": {"type": "object"}},
}

KITCHEN_MAPPING = {
    "schema_version": "0.1.0",
    "unit_types": {"recipe": {"path": "$.recipes.*", "display_name": [{"kind": "token", "token": -1}]}},
    "primary_unit_type": "recipe",
    "views": {
        "short": [{"kind": "display_name"}, {"kind": "values", "path": "$.summary"}],
        "whole": [{"kind": "json", "omit": ["$.notes"]}],
    },
    "document_card": {
        "fields": [
            {"kind": "values", "label": "Title", "path": "$.title"},
            {"kind": "concatenated", "label": "Shelf", "paths": ["$.room", "$.shelf"]},
            {"kind": "entries", "label": "Cooks", "path": "$.cooks", "detail": "$.role"},
            {"kind": "count", "label": "Recipes", "unit_type": "recipe"},
            {"kind": "tally", "label": "Cuisines", "unit_type": "recipe", "path": "$.cuisine"},
        ]
    },
    "render_header": [{"kind": "display_name"}],
    "stub_line": [{"kind": "display_name"}],
    "name_map_keys": ["recipes"],
    "filter_keys": ["cuisine"],
    "text_keys": ["summary"],
    "component_schemas": {"paths": ["$.shapes"]},
    "version": {"path": "$.book", "accepts": "1\\.\\d+"},
    "tools": {
        "find": "find_recipes",
        "get": "get_recipe",
        "filters": {"cuisine": {"description": "The cuisine.", "value": {"kind": "values", "path": "$.cuisine"}}},
    },
}

KITCHEN_ENTRY = {
    "class": "KitchenRetriever",
    "metaschema": "kitchen.schema.json",
    "mapping": "kitchen.mapping.json",
}


class Project:
    """A directory with a metaschema and a mapping that are valid, and whatever manifest a test writes."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.manifest = root / "kitchen_retrievers.json"
        root.mkdir()
        self.write("kitchen.schema.json", KITCHEN_METASCHEMA)
        self.write("kitchen.mapping.json", KITCHEN_MAPPING)

    def write(self, name: str, content) -> Path:
        """Write content as a JSON file of the project."""
        return self.write_text(name, json.dumps(content, indent=2))

    def write_text(self, name: str, text: str) -> Path:
        path = self.root / name
        path.write_text(text, encoding="utf-8")
        return path

    def list_entries(self, *entries) -> Path:
        """Write the manifest with these entries, each given as the fields it changes in a valid entry."""
        written = [{**KITCHEN_ENTRY, **entry} for entry in entries]
        return self.write(self.manifest.name, {"schema_version": "0.1.0", "entries": written})

    def read_files(self) -> dict[str, bytes]:
        """Every file of the project with its bytes."""
        return {str(path.relative_to(self.root)): path.read_bytes() for path in self.root.rglob("*") if path.is_file()}


@pytest.fixture
def project(tmp_path):
    """A project with a valid metaschema and mapping and no manifest yet."""
    return Project(tmp_path / "project")


@pytest.fixture
def kitchen_metaschema():
    """The metaschema in kitchen.schema.json."""
    return copy.deepcopy(KITCHEN_METASCHEMA)


@pytest.fixture
def kitchen_mapping():
    """The mapping in kitchen.mapping.json, for a test to change."""
    return copy.deepcopy(KITCHEN_MAPPING)


@pytest.fixture
def package_directory():
    """The product package's directory, which holds its manifest, mappings and bundled metaschemas."""
    return PACKAGE


@pytest.fixture
def product_manifest_copy(tmp_path):
    """The product's own manifest with its mapping files, copied to where a test may write beside it."""
    root = tmp_path / "product"
    root.mkdir()
    shutil.copytree(PACKAGE / "mappings", root / "mappings")
    return Path(shutil.copy(PACKAGE / "openapi_retrievers.json", root))


@pytest.fixture
def import_file(monkeypatch):
    """Import a Python file by its name, the way a caller with its directory on the path does."""
    imported = []

    def load(path):
        monkeypatch.syspath_prepend(str(path.parent))
        imported.append(path.stem)
        return importlib.import_module(path.stem)

    yield load
    for name in imported:
        sys.modules.pop(name, None)


INVENTORY_MAPPING = {
    "schema_version": "0.1.0",
    "unit_types": {"component": {"path": "$.components[*]", "display_name": [{"kind": "values", "path": "$.name"}]}},
    "primary_unit_type": "component",
    "views": {"short": [{"kind": "display_name"}, {"kind": "values", "path": "$.description"}]},
    "document_card": {"fields": [{"kind": "count", "label": "Components", "unit_type": "component"}]},
    "render_header": [{"kind": "display_name"}],
    "stub_line": [{"kind": "display_name"}],
    "name_map_keys": [],
    "filter_keys": [],
    "text_keys": ["description"],
    "tools": {
        "find": "find_components",
        "get": "get_component",
        "filters": {"named": {"description": "The component name.", "value": {"kind": "values", "path": "$.name"}}},
    },
}


@pytest.fixture
def inventory_mapping():
    """A mapping for an inventory whose units are the items of its `components` list, each named by its `name`, for a
    test to change. It names no filter key, so every key is a document key of search options."""
    return copy.deepcopy(INVENTORY_MAPPING)


@pytest.fixture
def bind_class(project, import_file):
    """Write a metaschema split over the files given and a mapping into the project, run codegen on one entry naming the
    metaschema file and the mapping, and return the class it binds (one call per test)."""

    def bind(files, mapping, metaschema):
        for name, content in files.items():
            project.write(name, content)
        project.write("bound.mapping.json", mapping)
        manifest = project.list_entries({"metaschema": metaschema, "mapping": "bound.mapping.json"})
        return import_file(codegen.write_retrievers(manifest)).KitchenRetriever

    return bind


@pytest.fixture
def book_class(project, import_file):
    """The class codegen writes for the failing-book metaschema."""
    project.write("kitchen.schema.json", BOOK_METASCHEMA)
    return import_file(codegen.write_retrievers(project.list_entries({}))).KitchenRetriever


@pytest.fixture
def add_adapter_module(tmp_path, monkeypatch):
    """Put a module with the given source on the path, outside the project, for a manifest entry to name."""
    directory = tmp_path / "modules"
    directory.mkdir()
    added = []

    def add(name, source):
        (directory / f"{name}.py").write_text(source, encoding="utf-8")
        monkeypatch.syspath_prepend(str(directory))
        added.append(name)

    yield add
    for name in added:
        sys.modules.pop(name, None)
