"""The factual prompt never explains the serialisation (.spec/p2-assembly-card.md, requirement 19; decision D10;
ticket #65 round 3 R3-10).

Stage 2b's factual prompt, its system turn prompts.FACTUAL_SYSTEM and its user turn prompts.FACTUAL_USER, is sent in
every cell, so it says nothing of how the operation is serialised: no mention of quotes or of the render format. The
words checked are "quote" (quotes, quoted, unquoted), "serialis" and "serializ", and the names of the six
serialisations: pretty, minified, ts-like (and TypeScript), yaml and flat-paths. Case does not matter. The prompt's own
three rules (yes or no, a declared type, default, minimum and maximum) are its wording, which no test fixes.
"""

import pytest

from p2_assembly.prompts import FACTUAL_SYSTEM, FACTUAL_USER

SERIALISATION_WORDS = [
    pytest.param("quote", id="quotes"),
    pytest.param("serialis", id="serialisation"),
    pytest.param("serializ", id="serialization"),
    pytest.param("pretty", id="pretty"),
    pytest.param("minified", id="minified"),
    pytest.param("ts-like", id="ts-like"),
    pytest.param("typescript", id="typescript"),
    pytest.param("yaml", id="yaml"),
    pytest.param("flat-paths", id="flat-paths"),
]


@pytest.mark.parametrize("word", SERIALISATION_WORDS)
def test_factual_prompt_never_mentions_the_serialisation(word):
    assert word not in f"{FACTUAL_SYSTEM}\n{FACTUAL_USER}".lower()
