"""A place declared with an enum or a constant and no type has the type of those values as its metaschema datatype, as
an OpenAPI 3.1 parameter's `in` (generalization spec, Behaviour 19; ticket #131's criterion from #125)."""

import json

from jsonrag.openapi_retrievers import OpenAPI31Retriever

READ_PETS = "/paths/~1pets/get"


def test_openapi_3_1_parameter_in_has_the_datatype_of_its_enum(change_document):
    # The 3.1 document's one parameter is limit, in the query.
    retriever = OpenAPI31Retriever(json.dumps(change_document("3.1", {})))
    hits = retriever.search(filters=[{"key": "in", "datatype": "string"}])
    assert [(hit.pointer, hit.matches) for hit in hits] == [(READ_PETS, (f"{READ_PETS}/parameters/0/in",))]
