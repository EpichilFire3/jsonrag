"""The two BM25 tokenizers (.spec/p1-retrieval-build.md, Behaviour 6). bm25-default keeps the
library's default tokenizer, the naive floor: lower-case word runs of two or more characters, English
stopwords dropped. bm25-ident's identifier tokenizer cuts camelCase, snake_case, kebab-case and path
segments into word parts (ticket criterion 1) and then applies exactly those default rules, so the two
differ only in identifier splitting: by is a stopword and x is under the minimum length, and both
tokenizers drop them (p1_retrieval.retrievers.tokenize_default and split_identifiers). An acronym
stays whole only before a bare plural s (an s not followed by a lower-case letter), so IDs, URLs and
APIs stay whole; otherwise it is cut from the following capitalised word, two-letter words included,
so HTTPServer gives http and server and getUserIDByName gives id and by, by then dropped.

Tokens are compared as sorted lists: the spec states no token order, and BM25 reads a bag of words.
"""

import pytest

from p1_retrieval.retrievers import split_identifiers, tokenize_default


@pytest.mark.parametrize(
    ("text", "word_parts"),
    [
        pytest.param("getUserById", ["get", "id", "user"], id="camelCase"),
        pytest.param("user_id", ["id", "user"], id="snake_case"),
        pytest.param("x-rate-limit", ["limit", "rate"], id="kebab-case"),
        pytest.param("/users/{id}/posts", ["id", "posts", "users"], id="path-segments"),
        pytest.param("fetch getUserById", ["fetch", "get", "id", "user"], id="identifier-in-prose"),
        pytest.param("HTTPServer", ["http", "server"], id="acronym-before-a-capitalised-word"),
        pytest.param("userIDList", ["id", "list", "user"], id="acronym-inside-camelCase"),
        pytest.param("IDs", ["ids"], id="plural-acronym-IDs"),
        pytest.param("URLs", ["urls"], id="plural-acronym-URLs"),
        pytest.param("APIs", ["apis"], id="plural-acronym-APIs"),
        pytest.param("userIDs", ["ids", "user"], id="plural-acronym-after-a-word"),
        pytest.param("getUserIDByName", ["get", "id", "name", "user"], id="acronym-before-a-two-letter-word"),
        pytest.param("convertXMLToJSON", ["convert", "json", "xml"], id="acronym-before-a-two-letter-stopword"),
        pytest.param("updateURLOfImage", ["image", "update", "url"], id="acronym-before-of"),
        pytest.param("IDsList", ["ids", "list"], id="plural-acronym-before-a-capitalised-word"),
    ],
)
def test_identifier_tokenizer_splits_an_identifier_into_its_word_parts(text, word_parts):
    assert sorted(split_identifiers(text)) == word_parts


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("", id="empty"),
        pytest.param(" ", id="one-space"),
        pytest.param(" \t\n ", id="whitespace-only"),
    ],
)
def test_identifier_tokenizer_finds_no_word_part_in_a_text_without_words(text):
    assert split_identifiers(text) == []


def test_default_tokenizer_keeps_an_identifier_whole_as_lower_case_word_runs():
    tokens = tokenize_default("getUserById by x-rate-limit /users/{id}/posts")
    assert sorted(tokens) == ["getuserbyid", "id", "limit", "posts", "rate", "users"]
