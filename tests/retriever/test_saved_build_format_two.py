"""The saved build's format version is 2: a file of version 1 is refused naming the format, before any text is embedded.
A plain load of a build saved with the lexical ranking loads it as lexical. A loaded build still answers by long names
and still compares a datetime place as instants, as the build did.

What a refusal names is fixed and its wording is not, so the case looks for the word alone, in any case, in the message
with the file's own path taken out, as the saved-build refusal tests do.
"""

import re

import pytest
from fhir_fixtures import DATETIME_PLACE, bind_bundle_class, observe, observe_at, prescribe, write_bundle
from matching_fixtures import RecordingEmbedder
from saved_build_fixtures import PETS_TEXT, QUERY, NamedEmbedder, change_manifest, read_manifest

from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag.saved_build import SavedBuildRefused


@pytest.fixture(scope="module")
def saved(tmp_path_factory):
    """The saved build of PETS under the named embedder."""
    directory = tmp_path_factory.mktemp("builds")
    built = OpenAPI30Retriever(PETS_TEXT, embedder=NamedEmbedder(), cache_directory=directory / "cache")
    built.save(directory / "pets")
    return directory / "pets"


def test_saved_build_records_format_version_2(saved):
    assert read_manifest(saved)["format_version"] == 2


def test_saved_build_of_format_version_1_is_refused_naming_the_format(saved, tmp_path_factory):
    # A directory whose name holds no word the refusal is searched for.
    copy = change_manifest(saved, tmp_path_factory.mktemp("copies") / "pets", format_version=1)
    recording = RecordingEmbedder(NamedEmbedder())
    with pytest.raises(SavedBuildRefused) as refusal:
        OpenAPI30Retriever.load(copy, embedder=recording, cache_directory=tmp_path_factory.mktemp("empty"))
    message = str(refusal.value).replace(str(copy), "")
    assert (re.search(r"(?<![a-z])format", message, re.IGNORECASE) is not None, recording.calls) == (True, [])


def test_plain_load_of_a_lexical_saved_build_ranks_lexically_without_a_model(default_loads, tmp_path):
    built = OpenAPI30Retriever(PETS_TEXT, cache_directory=tmp_path / "vectors", ranking="lexical")
    built.save(tmp_path / "pets.saved")
    loaded = OpenAPI30Retriever.load(tmp_path / "pets.saved", cache_directory=tmp_path / "loaded-vectors")
    assert (loaded.retrieve(QUERY) == built.retrieve(QUERY), default_loads) == (True, [])


def save_and_load(retriever_class, text, directory):
    """Build the text with the class under the named embedder, save it and load it back."""
    built = retriever_class(text, embedder=NamedEmbedder(), cache_directory=directory / "cache")
    built.save(directory / "bundle")
    return retriever_class.load(directory / "bundle", embedder=NamedEmbedder(), cache_directory=directory / "cache")


def test_loaded_build_summarises_a_long_name_as_the_build_did(tmp_path):
    observations = [
        observe(0, valueQuantity={"value": 70, "unit": "beats/min"}),
        observe(1, valueQuantity={"value": 80, "unit": "/min"}),
    ]
    loaded = save_and_load(bind_bundle_class(), write_bundle(observations, [prescribe(0, 2.5, "mg")]), tmp_path)
    statistics = loaded.aggregate(value="Observation.valueQuantity.value").statistics
    # The dose, 2.5, shares the short name Quantity.value and is not in the long name's mean.
    assert (statistics.values, statistics.sum, statistics.mean) == (2, 150, pytest.approx(75.0))


def test_loaded_build_compares_a_datetime_range_as_instants(tmp_path):
    # The first is 03:30 UTC on 4 May; the third is 22:00 UTC on 3 May.
    text = write_bundle(observe_at("2020-05-03T23:30:00-04:00", "2020-05-04T01:00:00Z", "2020-05-03T22:00:00Z"))
    loaded = save_and_load(bind_bundle_class((DATETIME_PLACE,)), text, tmp_path)
    hits = loaded.search(filters=[{"key": DATETIME_PLACE, "range": {"min": "2020-05-04T00:00:00Z"}}])
    assert sorted(hit.pointer for hit in hits) == ["/observations/0", "/observations/1"]
