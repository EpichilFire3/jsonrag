"""An adapter dumps as its mapping plus the list of methods its subclass overrides (core-promotion spec,
requirement 28)."""

import pytest

from jsonrag.adapter import Adapter, dump_adapter
from jsonrag.mapping import load_mapping


class LenientAdapter(Adapter):
    def accepts_version(self, declared):
        return True


class PlainTextAdapter(LenientAdapter):
    def classify(self, key, value):
        return "T"


class ShoutingAdapter(LenientAdapter):
    def shout(self, text):
        return text.upper()


class RenamedAdapter(LenientAdapter):
    """Overrides nothing itself."""


@pytest.fixture
def mapping(project):
    """The project's mapping file, loaded."""
    return load_mapping(project.root / "kitchen.mapping.json")


def test_adapter_without_a_subclass_dumps_as_its_mapping_with_no_override(mapping):
    dump = dump_adapter(Adapter(mapping))
    assert (dump.mapping, dump.overrides) == (mapping, ())


def test_dump_lists_every_method_the_subclass_overrides(mapping):
    dump = dump_adapter(PlainTextAdapter(mapping))
    assert sorted(dump.overrides) == ["accepts_version", "classify"]


def test_dump_leaves_out_a_method_the_subclass_adds(mapping):
    dump = dump_adapter(ShoutingAdapter(mapping))
    assert dump.overrides == ("accepts_version",)


def test_dump_lists_an_override_inherited_from_a_class_in_between(mapping):
    dump = dump_adapter(RenamedAdapter(mapping))
    assert dump.overrides == ("accepts_version",)
