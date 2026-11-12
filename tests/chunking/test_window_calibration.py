"""The window size W of window-512 is the largest multiple of 32 for which at most 5 percent of the corpus's
windows exceed 512 bge-small-en-v1.5 tokens, and the calibration returns W with the measured share
(.spec/p1-retrieval-build.md, Behaviour 3; ticket criterion 1). A window exceeds 512 when the model would
cut it off: its count includes [CLS] and [SEP], as the model receives it.

Each hand-built document is one string of "hello" words. o200k_base reads its first word as one token and
each later " hello" as one more; bge-small-en-v1.5 reads each word as one token and adds two special tokens
(tests/embedding/test_local_embedder.py). A window of W tokens inside the string is therefore W + 2 bge
tokens, and the window holding the document's opening or closing punctuation at most a handful more, since
bge splits every punctuation character and o200k_base never reads one as more than one token. At W = 480 no
window exceeds 512, a share of 0. At W = 512 every full window exceeds 512, 9 of the 12 windows of the three
documents, far above 5 percent. The largest multiple of 32 is 480 whether the search stops below the model
limit or includes it.

calibrate_window takes any iterable of documents, so it is also given a one-pass iterator.
"""

import pytest
from tokenizers import Tokenizer

from p1_retrieval.chunkers import calibrate_window

BGE_SMALL_MODEL = "BAAI/bge-small-en-v1.5"
BGE_SMALL_PINNED_REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"

HELLO_DOCUMENTS = [{"note": " ".join(["hello"] * count)} for count in (1500, 2000, 2500)]


@pytest.fixture(scope="module")
def bge():
    """The bge-small-en-v1.5 tokenizer at the pinned revision, as the Hub serves it."""
    return Tokenizer.from_pretrained(BGE_SMALL_MODEL, revision=BGE_SMALL_PINNED_REVISION)


@pytest.mark.parametrize(
    "pass_documents",
    [
        pytest.param(list, id="list-of-documents"),
        pytest.param(iter, id="one-pass-iterator-of-documents"),
    ],
)
def test_window_calibration_is_the_largest_multiple_of_32_whose_windows_stay_within_512_bge_tokens(
    bge, pass_documents
):
    calibration = calibrate_window(pass_documents(HELLO_DOCUMENTS), bge)
    assert calibration == (480, pytest.approx(0.0))
