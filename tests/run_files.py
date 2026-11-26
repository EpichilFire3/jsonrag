"""Readers of a run directory's outputs, shared by the harness and the card's run-end tests."""

from pydantic import ValidationError

from jsonrag_eval.contracts import RunManifest


def parse_manifest(content):
    """The manifest a file holds, read through RunManifest's reader, or None when it holds another
    thing."""
    try:
        return RunManifest.model_validate_json(content)
    except ValidationError:
        return None


def list_verdict_files(directory):
    """The names of the files under the run directory whose name contains "verdict", in any case."""
    return sorted(path.name for path in directory.rglob("*") if path.is_file() and "verdict" in path.name.lower())
