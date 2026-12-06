"""The pinned sources of the two unseen formats, GeoJSON and Azure ARM templates (unseen_formats.read_sources).

Every document names an MIT or public-domain source and a pinned location (AC4); the setup uses three GeoJSON documents
of different sizes and ten Azure ARM quickstart templates, built from their metaschemas (Behaviour 13, Technical
constraints). A pinned location is a commit and a sha256, with the raw URL taken at that commit (ledger Ruling R4).

The refusal cases read a lock file written by the test. The committed lock, eval/corpus/unseen_sources.lock.json, is an
ordinary file; reading it needs no network and reads no corpus document.
"""

import json
import re
from collections import Counter
from urllib.parse import urlparse

import pytest
from pydantic import ValidationError

from jsonrag_eval.unseen_formats import read_sources

COMMIT = "0123456789abcdef0123456789abcdef01234567"
FULL_COMMIT = re.compile(r"[0-9a-f]{40}")
FULL_SHA256 = re.compile(r"[0-9a-f]{64}")


def entry(**changes):
    """One lock entry with every field of UnseenSource, changed by the fields given."""
    return {
        "format": "geojson",
        "role": "document",
        "target": "geojson/point.geojson",
        "raw_url": f"https://raw.githubusercontent.com/example/geo-samples/{COMMIT}/point.geojson",
        "repo": "example/geo-samples",
        "commit": COMMIT,
        "path": "point.geojson",
        "licence": "MIT",
        "licence_source": f"https://github.com/example/geo-samples/blob/{COMMIT}/LICENSE",
        "holder": "Example Contributors",
        "sha256": "a" * 64,
        "bytes": 120,
        **changes,
    }


def write_lock(path, *entries):
    path.write_text(json.dumps({"description": "Fixture lock.", "entries": list(entries)}), encoding="utf-8")
    return path


def test_lock_with_mit_and_public_domain_entries_reads_every_entry(tmp_path):
    lock = write_lock(
        tmp_path / "lock.json",
        entry(),
        entry(format="azure-arm", target="azure-arm/storage.json", licence="public domain"),
    )
    assert sorted((source.target, source.licence) for source in read_sources(lock)) == [
        ("azure-arm/storage.json", "public domain"),
        ("geojson/point.geojson", "MIT"),
    ]


def test_lock_entry_with_another_licence_is_refused(tmp_path):
    lock = write_lock(tmp_path / "lock.json", entry(), entry(target="geojson/lines.geojson", licence="Apache-2.0"))
    with pytest.raises(ValidationError, match="licence"):
        read_sources(lock)


def is_pinned_location(source):
    """A pinned location is (URL, commit or version, sha256, licence): a 40-hex commit, a 64-hex sha256, and an absolute
    https URL, which either holds the commit or is a fixed URL whose content the fetch checks by sha256 (Decision #175:
    "a fixed URL whose content fetch checks by sha256 is a pinned location")."""
    url = urlparse(source.raw_url)
    return bool(
        FULL_COMMIT.fullmatch(source.commit)
        and FULL_SHA256.fullmatch(source.sha256)
        and url.scheme == "https"
        and url.netloc
    )


def test_every_committed_entry_is_pinned_to_a_commit_and_a_sha256():
    unpinned = [source.target for source in read_sources() if not is_pinned_location(source)]
    assert unpinned == []


def test_committed_lock_holds_three_geojson_documents_and_ten_arm_templates():
    documents = Counter(source.format for source in read_sources() if source.role == "document")
    assert documents == Counter({"geojson": 3, "azure-arm": 10})


def test_committed_lock_holds_a_metaschema_for_each_unseen_format():
    assert {source.format for source in read_sources() if source.role == "metaschema"} == {"geojson", "azure-arm"}


def test_committed_geojson_documents_differ_in_size():
    sizes = [source.bytes for source in read_sources() if (source.format, source.role) == ("geojson", "document")]
    assert (len(sizes), len(set(sizes))) == (3, 3)
