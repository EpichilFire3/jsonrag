"""Where a jsonrag render's leaves lie in the raw document (jsonrag_eval.sweep_rungs.held_pointers), when the render holds
a list longer than the document's list at the same place: the attended run's W-BIG sweep met an OpenAPI operation whose
rendered parameters carried the path's own parameters merged in."""

from jsonrag_eval.sweep_rungs import held_pointers

DOCUMENT = {
    "paths": {
        "/#X-Amz-Target=Service.Update": {
            "parameters": [{"name": "X-Amz-Target", "in": "header"}],
            "post": {"parameters": [{"name": "workgroup", "in": "query"}]},
        }
    }
}
OPERATION = "/paths/~1#X-Amz-Target=Service.Update/post"


def test_render_list_longer_than_the_documents_counts_only_the_items_the_document_holds_there():
    rendered = {"parameters": [{"name": "workgroup", "in": "query"}, {"name": "X-Amz-Target", "in": "header"}]}
    # The arrangement: the document's list at this place holds one item, the render's two.
    assert len(DOCUMENT["paths"]["/#X-Amz-Target=Service.Update"]["post"]["parameters"]) == 1
    assert held_pointers(rendered, DOCUMENT, OPERATION) == [
        f"{OPERATION}/parameters/0/name",
        f"{OPERATION}/parameters/0/in",
    ]


def test_render_list_no_longer_than_the_documents_counts_every_item():
    rendered = {"parameters": [{"name": "workgroup"}]}
    assert held_pointers(rendered, DOCUMENT, OPERATION) == [f"{OPERATION}/parameters/0/name"]
