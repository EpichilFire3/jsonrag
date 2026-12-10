"""The query-aware card (spec Behaviour 6): the product matches the query's words against the document's key names and
the values of its closed-vocabulary keys, and writes the counts and value lists it finds, in a block of at most 300
tokens that sits after the document card, inside the budget. `write_query_card` gives the block whatever the
`query_card` setting, empty when the query names no key and no closed-vocabulary value.

The SBOM has nine components: seven under the MIT licence and two under Apache-2.0, so the count the block states for
MIT is 7, a number of its own (not a digit of a larger one). The SBOM is small, so the Context of ranked results is
built with the whole document off (spec Behaviour 3).
"""

import json
import re

from matching_fixtures import count

from jsonrag.known_retrievers import CycloneDX15Retriever


def component(number, licence):
    return {
        "type": "library",
        "bom-ref": f"pkg:part{number}",
        "name": f"part{number}",
        "version": "1.0.0",
        "licenses": [{"license": {"id": licence}}],
    }


SBOM = {
    "bomFormat": "CycloneDX",
    "specVersion": "1.5",
    "version": 1,
    "components": [component(number, "MIT" if number < 7 else "Apache-2.0") for number in range(9)],
}
LICENCE_QUESTION = "How many components carry the MIT license"
# 7 standing alone: not a digit of a larger number, a version or a name such as part7.
MIT_COUNT = re.compile(r"(?<![\w.])7(?![\w.])")


def test_query_card_states_the_count_of_components_with_the_licence():
    block = CycloneDX15Retriever(json.dumps(SBOM)).write_query_card(LICENCE_QUESTION)
    assert (MIT_COUNT.search(block) is not None, count(block) <= 300) == (True, True), block


def test_query_card_sits_after_the_document_card_inside_the_budget():
    retriever = CycloneDX15Retriever(json.dumps(SBOM), query_card=True, whole_document=False)
    block = retriever.write_query_card(LICENCE_QUESTION)
    # Arrangement: the query names a key and a closed value, so there is a block to place.
    assert MIT_COUNT.search(block) is not None, block
    context = retriever.retrieve(LICENCE_QUESTION, budget=8_000)
    after_card = context.text.find(block, len(retriever.card))
    placed = (
        context.text.startswith(retriever.card),
        after_card >= len(retriever.card),
        after_card < context.text.index(context.results[0].text),
        context.tokens <= 8_000,
    )
    assert placed == (True, True, True, True)


def test_query_naming_no_key_and_no_closed_value_gets_no_card():
    assert CycloneDX15Retriever(json.dumps(SBOM)).write_query_card("zebra quagga okapi") == ""
