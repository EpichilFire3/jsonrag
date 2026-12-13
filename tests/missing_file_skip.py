"""The one skip for a fetched file that is absent, shared by the real-data tests of tests/retriever and tests/codegen.

Its reason names the file and the command that fills it, or says that no command does, and nothing else. The module is
beside tests/proposed_fixes.py, on the path of every test directory.
"""

import pytest

from jsonrag.metaschema_files import metaschema_directory

FETCH_UNSEEN = "uv run eval/corpus/fetch_unseen.py crd_cyclonedx_sources.lock.json"
DOWNLOAD_METASCHEMAS = "python -m jsonrag.download_metaschemas"


def name_fill_command(path):
    """The command that fills a file the fetch leaves: the one for the CycloneDX and CRD documents or for a metaschema
    of the download command, None for any other file, which no command fills."""
    if path.parent.name in ("cyclonedx", "crd"):
        return FETCH_UNSEEN
    if path.parent == metaschema_directory():
        return DOWNLOAD_METASCHEMAS
    return None


def skip_unless_present(path):
    """Skip, naming the file and the command that fills it, when a file a test reads is absent. Returns the path, so a
    test checks it before the path reaches a retriever class."""
    if not path.is_file():
        command = name_fill_command(path)
        pytest.skip(f"no file at {path}: " + (f"fill it with `{command}`" if command else "no command fills it"))
    return path
