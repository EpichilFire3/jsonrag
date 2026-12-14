"""The mapping's own schema, and what the default adapter reads from a mapping: the accepted versions and the leaf
classes."""

import pytest

from jsonrag import contracts as product_contracts
from jsonrag import mapping as mapping_contracts
from jsonrag.adapter import Adapter
from jsonrag.contracts import find_stale_schemas
from jsonrag.mapping import load_mapping


def test_committed_mapping_and_manifest_schemas_agree_with_the_code():
    assert find_stale_schemas(mapping_contracts.CONTRACTS, product_contracts.SCHEMAS) == []


@pytest.mark.parametrize(
    ("declared", "is_accepted"),
    [
        pytest.param("1.4", True, id="matches"),
        pytest.param("2.4", False, id="another-major"),
        pytest.param("1.4-draft", False, id="matches-at-the-start-only"),
        pytest.param("v1.4", False, id="matches-at-the-end-only"),
        pytest.param("", False, id="empty"),
    ],
)
def test_declared_version_is_accepted_when_the_whole_of_it_matches(project, declared, is_accepted):
    adapter = Adapter(load_mapping(project.root / "kitchen.mapping.json"))
    assert adapter.accepts_version(declared) is is_accepted


def test_mapping_path_with_a_ten_condition_filter_is_accepted(project, kitchen_mapping):
    conditions = " || ".join(f"@.name == 'recipe{number}'" for number in range(10))
    kitchen_mapping["version"]["path"] = path = f"$.recipes[?{conditions}].version"
    mapping = load_mapping(project.write("long-path.mapping.json", kitchen_mapping))
    assert mapping.version.path == path


def test_mapping_without_a_version_accepts_any_version(project, kitchen_mapping):
    del kitchen_mapping["version"]
    adapter = Adapter(load_mapping(project.write("unversioned.mapping.json", kitchen_mapping)))
    assert adapter.accepts_version("97.1") is True


@pytest.mark.parametrize(
    ("key", "value", "leaf_class"),
    [
        pytest.param("cuisine", "thai", "F", id="text-under-a-filter-key"),
        pytest.param("cuisine", 3, "F", id="number-under-a-filter-key"),
        pytest.param("summary", "A quick curry.", "T", id="text-under-a-text-key"),
        pytest.param("summary", 3, "V", id="number-under-a-text-key"),
        pytest.param("summary", True, "F", id="boolean-under-a-text-key"),
        pytest.param("spicy", False, "F", id="boolean-under-another-key"),
        pytest.param("servings", 4, "V", id="number-under-another-key"),
        pytest.param("servings", "four", "V", id="text-under-another-key"),
        pytest.param("servings", None, "V", id="null-under-another-key"),
    ],
)
def test_leaf_class_follows_the_filter_and_text_keys(project, key, value, leaf_class):
    adapter = Adapter(load_mapping(project.root / "kitchen.mapping.json"))
    assert adapter.classify(key, value) == leaf_class
