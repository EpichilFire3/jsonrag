"""The usage documentation, docs/USAGE.md, says who can read a saved build (Behaviour 77): the account that saved it
alone, and what a server that runs as another account needs, which is to save the build as that account or to widen the
file's mode by hand.

The guide is free to choose its words, so what is read is markers in any case. The first statement is read in one
sentence: an account, alone or only, a word of reading, and the build or the file. The second is read in one paragraph:
the server, the account, and each of the two remedies, saving as that account, and the file's mode (or chmod)."""

import re

import pytest
from documentation_files import USAGE
from test_repository_licences import collapse


def read_paragraphs():
    return [collapse(paragraph) for paragraph in re.split(r"\n\s*\n", USAGE.read_text(encoding="utf-8"))]


def read_sentences():
    return [sentence for paragraph in read_paragraphs() for sentence in re.split(r"(?<=[.!?;])\s+", paragraph)]


def holding_all(texts, markers):
    return [text for text in texts if all(re.search(marker, text, re.IGNORECASE) for marker in markers)]


def test_usage_says_a_saved_build_is_readable_by_the_saving_account_alone():
    markers = (r"\baccount\b", r"\b(?:alone|only)\b", r"\bread", r"\b(?:builds?|file)\b")
    assert holding_all(read_sentences(), markers) != [], f"no sentence holds all of {markers}"


@pytest.mark.parametrize(
    "remedy",
    [
        pytest.param(
            r"\bsav(?:e|ed|es|ing)\b[^.]{0,60}?\b(?:as|by)\b[^.]{0,40}?\baccount\b", id="save-as-that-account"
        ),
        pytest.param(r"\bmode\b|\bchmod\b", id="widen-the-mode"),
    ],
)
def test_usage_says_what_a_server_running_as_another_account_needs(remedy):
    markers = (r"\bserver\b", r"\baccount\b", remedy)
    assert holding_all(read_paragraphs(), markers) != [], f"no paragraph holds all of {markers}"
