"""Direct search and default matching split identifiers the same way.

split_words gives the words the bm25-ident index is built from, and split_identifiers the words of a query matched
against that index. The two must agree, or a query would miss an identifier the index holds. Both give lower-case words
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
