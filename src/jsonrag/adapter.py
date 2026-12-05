"""The adapter: a mapping plus the methods that read it, which a subclass named in a manifest may override."""

import re

from pydantic import JsonValue

from jsonrag.card import write_card
from jsonrag.contracts import Frozen, Leaf, LeafClass, UnitGraph
from jsonrag.document import ParsedDocument
from jsonrag.mapping import Mapping
from jsonrag.unit_graph import build_graph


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

    def build_graph(self, parsed: ParsedDocument) -> UnitGraph:
        """The units the mapping selects, identified by their pointers into the document as written."""
        return build_graph(parsed, self.mapping, self.classify)

    def write_card(self, graph: UnitGraph, document: JsonValue) -> str:
        """The document card, at most 800 tokens after the mapping's trim rule."""
        return write_card(self.mapping.document_card, graph, document)

    def accepts_version(self, declared: str) -> bool:
        version = self.mapping.version
        return version is None or re.fullmatch(version.accepts, declared) is not None

    def recognises(self, found: str) -> bool:
        recognition = self.mapping.recognition
        return recognition is None or re.fullmatch(recognition.pattern, found) is not None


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
