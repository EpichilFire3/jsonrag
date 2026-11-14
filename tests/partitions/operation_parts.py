"""Operation objects the graph partition tests' hand documents are written from, in one place, because the
documents are module-level constants built at import time and a fixture cannot reach them there.

Keys are sorted at every level, so an operation's minified text is the same whether or not the minifier
sorts keys (ruling T13). The module is not a test module; pytest's default import mode puts this directory
on the import path for the test modules and the conftest.py beside it.
"""


def answering(operation_id):
    """An operation with one plain 200 response and no reference."""
    return {"operationId": operation_id, "responses": {"200": {"description": "OK"}}}


def returning(reference, operation_id, description="OK"):
    """An operation whose one 200 response's JSON schema is the given reference."""
    return {
        "operationId": operation_id,
        "responses": {
            "200": {"content": {"application/json": {"schema": {"$ref": reference}}}, "description": description},
        },
    }
