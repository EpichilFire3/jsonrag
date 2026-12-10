"""List counts (spec Behaviour 5): every list of two or more items in a unit render, a pruned tree or the whole-document
text carries a `# N items` comment giving its full length, right after the list's opening and before its first item. A
one-item list carries none. A value that could be read as such a comment is quoted by the serialiser.

A comment is read as matching_fixtures.LIST_LENGTH reads it: `[`, any white space, then `# N items`. A quoted value is
in JSON's double quotes, unquoted notation being JSON structure with quotes left out where that is unambiguous.
"""

import json
import re

from matching_fixtures import find_pointer, list_list_lengths
from test_rest_of_document_unit import GIZMO_CRD, PLURAL, PLURAL_QUESTION

from jsonrag.known_retrievers import KubernetesCRDV1Retriever
from jsonrag.openapi_retrievers import OpenAPI30Retriever

TAGS_34 = [f"tag{number:02d}" for number in range(34)]
ANY_LENGTH_COMMENT = re.compile(r"# \d+ items")


def tagged(tags):
    """A document of one GET operation whose tags are those given and which holds no other list."""
    operation = {"summary": "Read the tags", "tags": tags, "responses": {"200": {"description": "Done"}}}
    return {"openapi": "3.0.3", "info": {"title": "Tags", "version": "1.0.0"}, "paths": {"/tags": {"get": operation}}}


TAGS = find_pointer("/tags")


def test_unit_render_list_of_34_carries_its_length_after_its_opening():
    text = OpenAPI30Retriever(json.dumps(tagged(TAGS_34))).get(TAGS).text
    assert (list_list_lengths(text), text.index("# 34 items") < text.index("tag00")) == ([34], True)


def test_one_item_list_carries_no_length_comment():
    text = OpenAPI30Retriever(json.dumps(tagged(["solo"]))).get(TAGS).text
    # Arrangement: the render shows the one-item list.
    assert "solo" in text
    assert ANY_LENGTH_COMMENT.findall(text) == []


def test_string_that_reads_as_a_length_comment_is_quoted():
    text = OpenAPI30Retriever(json.dumps(tagged(["# 34 items", "plain"]))).get(TAGS).text
    # The list has two items: its own comment says 2, and the look-alike value is written quoted.
    assert (list_list_lengths(text), '"# 34 items"' in text) == ([2], True)


def test_pruned_tree_of_the_rest_unit_carries_the_list_length():
    retriever = KubernetesCRDV1Retriever(json.dumps(GIZMO_CRD), whole_document=False)
    texts = [result.text for result in retriever.retrieve(PLURAL_QUESTION).results if PLURAL in result.text]
    # The rest unit's 34 categories are its only list of two or more items.
    assert [list_list_lengths(text) for text in texts] == [[34]]


def test_whole_document_text_carries_the_list_length():
    context = OpenAPI30Retriever(json.dumps(tagged(TAGS_34))).retrieve("Which call reads the tags")
    # Arrangement: the document is small, so the Context is the card and the whole document (spec Behaviour 3).
    assert context.results == ()
    assert list_list_lengths(context.text) == [34]
