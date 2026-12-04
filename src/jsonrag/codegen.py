"""Codegen: write the retriever classes an adapter manifest lists, or stop and write nothing.

python -m jsonrag.codegen <manifest>.json            write <manifest>.py beside the manifest
python -m jsonrag.codegen --check <manifest>.json    fail when that file differs from what codegen writes
"""

import argparse
import importlib
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from jsonrag.adapter import Adapter
from jsonrag.mapping import AdapterManifest, ManifestEntry, load_mapping
from jsonrag.metaschema import MetaschemaError, check_local_metaschema, load_metaschema

LINE_LENGTH = 120  # the project's, so that the committed module is what the formatter would write
_DEFAULT_ADAPTER = f"{Adapter.__module__}:{Adapter.__name__}"


class CodegenError(Exception):
    """The manifest, or something it names, cannot be bound. Nothing was written."""


def describe_errors(error: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(map(str, problem['loc'])) or 'the file'}: {problem['msg']}" for problem in error.errors()
    )


def _read_manifest(path: Path) -> AdapterManifest:
    if path.suffix != ".json" or not path.stem.isidentifier():
        raise CodegenError(f"{path}: the manifest names the module written beside it, so call it <module name>.json")
    try:
        return AdapterManifest.model_validate_json(path.read_bytes())
    except OSError as error:
        raise CodegenError(f"{path}: {error.strerror}") from error
    except ValidationError as error:
        raise CodegenError(f"{path}: {describe_errors(error)}") from error


def _check_adapter(name: str) -> None:
    module, _, attribute = name.partition(":")
    try:
        found = getattr(importlib.import_module(module), attribute)
    except (Exception, SystemExit) as error:  # the project's own code runs at import and may call sys.exit
        raise CodegenError(f"adapter {name} cannot be imported: {type(error).__name__}: {error}") from error
    if not isinstance(found, type) or not issubclass(found, Adapter):
        raise CodegenError(f"adapter {name} is not a subclass of {_DEFAULT_ADAPTER}")


def _check_entry(entry: ManifestEntry, directory: Path) -> None:
    if entry.mapping == "generate":
        raise CodegenError(
            'mapping "generate" is refused: the generalization phase derives a mapping with '
            "`python -m jsonrag.derive <metaschema> <mapping file> <sample>...`; edit the file it writes and name it here"
        )
    try:
        check_local_metaschema(entry.metaschema, load_metaschema(entry.metaschema, directory), directory)
    except MetaschemaError as error:
        raise CodegenError(f"metaschema {error}") from error
    try:
        load_mapping(directory / entry.mapping)
    except OSError as error:
        raise CodegenError(f"mapping {entry.mapping}: {error.strerror}") from error
    except ValidationError as error:
        raise CodegenError(f"mapping {entry.mapping}: {describe_errors(error)}") from error
    except ValueError as error:  # a null byte in the path
        raise CodegenError(f"mapping {entry.mapping!r}: {error}") from error
    if entry.adapter:
        _check_adapter(entry.adapter)


def _wrap(head: str, arguments: str) -> str:
    """A call as the formatter writes it: on a line, else its arguments on one line, else one on each."""
    line = f"    {head}({arguments})"
    if len(line) <= LINE_LENGTH:
        return line
    if len(arguments) + 8 <= LINE_LENGTH:
        return f"    {head}(\n        {arguments}\n    )"
    return f"    {head}(\n" + "".join(f"        {each},\n" for each in arguments.split(", ")) + "    )"


def _render_class(entry: ManifestEntry) -> str:
    adapter = (entry.adapter or _DEFAULT_ADAPTER).replace(":", ".")
    metaschema, mapping = (json.dumps(name, ensure_ascii=False) for name in (entry.metaschema, entry.mapping))
    return f"""

class {entry.class_name}(jsonrag.retriever.Retriever):
{_wrap("metaschema = jsonrag.metaschema.load_metaschema", f"{metaschema}, _HERE")}
{_wrap(f"adapter = {adapter}", f"jsonrag.mapping.load_mapping(_HERE / {mapping})")}
"""


def _render_module(path: Path) -> str:
    manifest = _read_manifest(path)
    for entry in manifest.entries:
        try:
            _check_entry(entry, path.parent)
        except CodegenError as error:
            raise CodegenError(f"{path}: entry {entry.class_name}: {error}") from error
    modules = {"jsonrag.mapping", "jsonrag.metaschema", "jsonrag.retriever"}
    modules |= {(entry.adapter or _DEFAULT_ADAPTER).partition(":")[0] for entry in manifest.entries}
    return "\n".join(
        (
            f'"""Written by jsonrag.codegen from {path.name}. Never edit it: run codegen again."""',
            "",
            "import pathlib",
            "",
            *(f"import {module}" for module in sorted(modules)),
            "",
            "_HERE = pathlib.Path(__file__).parent",
            "",
        )
    ) + "".join(map(_render_class, manifest.entries))


def write_retrievers(manifest: Path) -> Path:
    """Write the manifest's classes and return the module they are in. Raises CodegenError, writing nothing."""
    text = _render_module(manifest)
    module = manifest.with_suffix(".py")
    module.write_text(text, encoding="utf-8")
    return module


def is_stale(manifest: Path) -> bool:
    """Whether the committed module is missing or differs from what codegen writes. Raises CodegenError."""
    text = _render_module(manifest)
    module = manifest.with_suffix(".py")
    return not module.exists() or module.read_text(encoding="utf-8") != text


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m jsonrag.codegen", description="Write a manifest's retrievers.")
    parser.add_argument("manifest", type=Path, help="the adapter manifest; its classes go to the .py beside it")
    parser.add_argument("--check", action="store_true", help="write nothing; fail when that .py is not up to date")
    arguments = parser.parse_args()
    try:
        if not arguments.check:
            write_retrievers(arguments.manifest)
        elif is_stale(arguments.manifest):
            sys.exit(f"{arguments.manifest.with_suffix('.py')} differs from what codegen writes; run codegen again")
    except CodegenError as error:
        sys.exit(f"codegen stopped, nothing written: {error}")


if __name__ == "__main__":
    main()
