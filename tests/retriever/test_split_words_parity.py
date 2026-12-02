"""Direct search and default matching split identifiers the same way (core-promotion spec, requirements 9 and 17).

split_words fills the leaf table's keyword index and split_identifiers the bm25-ident index. Both give lower-case words
of two or more characters, English stopwords dropped.
"""

import pytest

from jsonrag.matching import split_identifiers, split_words


@pytest.mark.parametrize(
    ("text", "words"),
    [
        pytest.param("getUserName", ["get", "user", "name"], id="camel-case"),
        pytest.param("user_name", ["user", "name"], id="snake-case"),
        pytest.param("x-rate-limit", ["rate", "limit"], id="kebab-case-with-a-single-letter"),
        pytest.param("/users/{id}/posts", ["users", "id", "posts"], id="path-segments"),
        pytest.param("int64 page_2 8080", ["int64", "page", "8080"], id="digits"),
        pytest.param("listOfUsers", ["list", "users"], id="stopword"),
        pytest.param("HTTPServer Started", ["http", "server", "started"], id="mixed-case"),
        pytest.param("", [], id="empty"),
    ],
)
def test_both_splitters_give_the_same_words(text, words):
    assert (split_words(text), split_identifiers(text)) == (words, words)
