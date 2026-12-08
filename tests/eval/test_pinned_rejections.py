"""Which provider refusals end an agent task as the model's own failed output (jsonrag_eval.pinned.TOOL_CALL_REJECTIONS),
rather than pausing the run: the client matches the refusal's body against these phrases."""

import pytest

from jsonrag_eval.pinned import TOOL_CALL_REJECTIONS

GROQ_PARSING_FAILED = (
    '{"error":{"message":"Upstream error from Groq: Parsing failed. The model generated output that could not be parsed. '
    'Please adjust your prompt. See \'failed_generation\' for more details.","code":400}}'
)


def is_rejected(body):
    return any(words in body for words in TOOL_CALL_REJECTIONS)


@pytest.mark.parametrize(
    "body",
    [
        pytest.param(GROQ_PARSING_FAILED, id="groq-parsing-failed"),
        pytest.param("Upstream error from Groq: Failed to parse tool call arguments as JSON", id="groq-tool-arguments"),
    ],
)
def test_the_models_own_unparsable_output_is_a_rejection(body):
    assert is_rejected(body)


def test_an_outage_is_not_a_rejection():
    assert not is_rejected('{"error":{"message":"Upstream error from Groq: service unavailable","code":503}}')
