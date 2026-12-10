"""Keyword ranking on a derived format (spec item 7): a derived adapter's units carry lexical text, so the lexical ranking
returns hits for words in the units' values, and key names are read split into words (`rotationPolicy` also reads as
"rotation policy").

The class is the one codegen binds for the GeoJSON-shaped metaschema of geojson_cases.py with the mapping the derive
command writes, unedited. A river's name sits under `properties`, whose keys the metaschema does not declare. Each
retriever is built with the ranked-list shape (no whole document, no rest unit, at most ten results), so the Context is
the ranked units alone.
"""

import json

import pytest
from geojson_cases import GAUGES, RIVERS, bind_geojson


@pytest.fixture
def geojson_class(project, import_file, no_hosted_endpoint):
    return bind_geojson(project, import_file)


def rank_lexically(retriever_class, document, query):
    """The first pointer and the score of each ranked result of the query, under the lexical ranking."""
    retriever = retriever_class(
        json.dumps(document), ranking="lexical", whole_document=False, rest_unit=False, result_cap=10
    )
    return [(result.pointers[0], result.score) for result in retriever.retrieve(query).results]


def test_lexical_query_naming_a_river_returns_the_feature_holding_it(geojson_class):
    ranked = rank_lexically(geojson_class, RIVERS, "Mekong")
    # The Mekong is the second feature's name, and no other feature holds the word.
    assert "/features/1" in [pointer for pointer, _ in ranked], ranked


@pytest.mark.parametrize(
    "query",
    [
        pytest.param("rotation policy", id="rotation-policy"),
        pytest.param("rotationPolicy", id="rotationPolicy-as-written"),
    ],
)
def test_lexical_query_of_a_key_split_into_words_scores_the_unit_holding_it(geojson_class, query):
    ranked = rank_lexically(geojson_class, GAUGES, query)
    assert "/features/0" in [pointer for pointer, score in ranked if score > 0], ranked
