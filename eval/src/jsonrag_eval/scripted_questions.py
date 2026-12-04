"""What the scripted transfer tests share (requirement 31): the error for a question the retriever cannot ask, which
carries the reason, and the retriever class the codegen would write.
"""

from pathlib import Path

from jsonrag.adapter import Adapter
from jsonrag.mapping import Mapping as AdapterMapping
from jsonrag.metaschema import load_metaschema
from jsonrag.retriever import Retriever


class NotExpressed(Exception):
    """A question the retriever cannot ask, and why."""


def make_class(metaschema: Path, mapping: AdapterMapping) -> type[Retriever]:
    """The class codegen would write for the metaschema and this mapping, without writing a file."""

    class TransferRetriever(Retriever):
        pass

    TransferRetriever.metaschema = load_metaschema(str(metaschema), Path.cwd())
    TransferRetriever.adapter = Adapter(mapping)
    return TransferRetriever
