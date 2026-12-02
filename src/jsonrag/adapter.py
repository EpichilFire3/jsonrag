"""The adapter: a mapping plus the methods that read it, which a subclass named in a manifest may override."""

import re

from jsonrag.contracts import Frozen, Leaf, LeafClass
from jsonrag.mapping import Mapping


class Adapter:
    def __init__(self, mapping: Mapping) -> None:
        self.mapping = mapping

    def classify(self, key: str, value: Leaf) -> LeafClass:
        """The class of a leaf that is not a reference, by its nearest object key."""
        if key in self.mapping.filter_keys or isinstance(value, bool):
            return "F"
        if key in self.mapping.text_keys and isinstance(value, str):
            return "T"
        return "V"

    def accepts_version(self, declared: str) -> bool:
        version = self.mapping.version
        return version is None or re.fullmatch(version.accepts, declared) is not None


class AdapterDump(Frozen):
    """An adapter as data, so that two adapters for one metaschema compare as a diff of two files."""

    mapping: Mapping
    overrides: tuple[str, ...]


def dump_adapter(adapter: Adapter) -> AdapterDump:
    """A function rather than a method, so that no subclass can override what names its overrides."""
    classes = type(adapter).__mro__
    overrides = {
        name
        for subclass in classes[: classes.index(Adapter)]
        for name in vars(subclass)
        if callable(vars(Adapter).get(name))
    }
    return AdapterDump(mapping=adapter.mapping, overrides=tuple(sorted(overrides)))
