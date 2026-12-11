"""A saved build written before the header ids (format version 3) is refused by its format version, not loaded.

Ticket #192 criterion 1: "Given a saved build written before #182 (format version 3), when it is loaded, then it is
refused with the format-version message". The file is a copy of a build saved now with its manifest's format version
set to 3, the version such a file carries. What a refusal names is fixed and its wording is not, so the case looks for
the word alone, in any case, in the message with the file's own path taken out. The load is given an embedder that
records its calls, which a build would make. That a build saved now records the bumped version and loads is
test_saved_build_file.py's and test_saved_build_answers.py's.
"""

import re

import pytest
from matching_fixtures import RecordingEmbedder
from saved_build_fixtures import PETS_TEXT, NamedEmbedder, change_manifest, read_manifest

from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag.saved_build import SavedBuildRefused

# The format version of a saved build written before #182.
BEFORE_HEADER_IDS = 3


@pytest.fixture(scope="module")
def saved(tmp_path_factory):
    """The saved build of PETS under the named embedder, as this checkout writes it."""
    directory = tmp_path_factory.mktemp("builds")
    built = OpenAPI30Retriever(PETS_TEXT, embedder=NamedEmbedder(), cache_directory=directory / "cache")
    built.save(directory / "pets")
    return directory / "pets"


def test_build_saved_at_format_version_3_is_refused_naming_the_format(saved, tmp_path_factory):
    old = change_manifest(saved, tmp_path_factory.mktemp("copies") / "pets", format_version=BEFORE_HEADER_IDS)
    # The arrangement: the copy carries format version 3 and the build saved now does not.
    assert (read_manifest(old)["format_version"], read_manifest(saved)["format_version"] != 3) == (3, True)
    recording = RecordingEmbedder(NamedEmbedder())
    with pytest.raises(SavedBuildRefused) as refusal:
        OpenAPI30Retriever.load(old, embedder=recording, cache_directory=tmp_path_factory.mktemp("empty"))
    message = str(refusal.value).replace(str(old), "")
    assert (re.search(r"(?<![a-z])format", message, re.IGNORECASE) is not None, recording.calls) == (True, [])
