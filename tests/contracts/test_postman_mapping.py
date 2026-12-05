"""The data contracts express a Postman Collection v2.1 adapter's output without change: a unit
graph built by hand from one collection (the collection root as the unit that describes the whole API,
folders, requests, the effective auth type and the collection's and folders' scripts as inherited values,
name-based variable edges), and the segment, hit and diagnostic that reach the same collection."""

import json

import pytest


@pytest.mark.parametrize("artifact", ["unit-graph", "segment", "hit", "diagnostic"])
def test_postman_worked_mapping_is_accepted_unchanged(artifact, postman_artifacts):
    contract, written = postman_artifacts[artifact]
    loaded = contract.model_validate_json(json.dumps(written))
    assert json.loads(loaded.model_dump_json()) == written
