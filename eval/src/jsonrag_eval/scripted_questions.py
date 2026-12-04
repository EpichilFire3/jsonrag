"""What the scripted transfer tests share (requirements 31 and 49): the error for a question the retriever cannot ask,
the check of the mapping fields a derived mapping never writes, and the retriever class the codegen would write.

`NotExpressed` carries the reason a template cannot be asked, and `require_fields` raises it for the fields a derived
mapping never writes (requirement 49), so that the reason names the field.
"""

from pathlib import Path
from typing import Literal

from jsonrag.adapter import Adapter
from jsonrag.mapping import Mapping as AdapterMapping
from jsonrag.metaschema import load_metaschema
from jsonrag.retriever import Retriever

# The mapping fields the derive command never writes (requirements 2 and 10).
Unwritten = Literal["links", "inherited_context", "component_schemas"]


class NotExpressed(Exception):
    """A question the retriever cannot ask, and why."""


def require_fields(mapping: AdapterMapping, *fields: Unwritten) -> None:
    """Raises NotExpressed for the first field a question needs and the mapping does not hold, naming it."""
    for field in fields:
        if not getattr(mapping, field):
            raise NotExpressed(f"needs {field}, which the derive command never writes")


def make_class(metaschema: Path, mapping: AdapterMapping) -> type[Retriever]:
    """The class codegen would write for the metaschema and this mapping, without writing a file."""

    class TransferRetriever(Retriever):
        pass

    TransferRetriever.metaschema = load_metaschema(str(metaschema), Path.cwd())
    TransferRetriever.adapter = Adapter(mapping)
    return TransferRetriever
