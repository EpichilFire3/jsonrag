"""The window size W of window-512 is the largest multiple of 32 for which at most 5 percent of the corpus's
windows exceed the model limit of bge-small-en-v1.5, 512 tokens, and the calibration returns W with the
measured share (.spec/p1-retrieval-build.md, Behaviour 3; ticket criterion 1). The calibration counts
through the embedder, the repo's one definition of the model limit: its input_limit, and its count_tokens
for a document-side input, special tokens included (orchestrator ruling R18b). Without documents there is
no share to measure, and the calibration refuses.

The embedder is the local bge-small-en-v1.5 at its pinned revision on the CPU provider, tests/conftest.py's
bge_small. Its input limit is 512, and it counts a text as its WordPiece tokens plus [CLS] and [SEP], each
"hello" one token (tests/embedding/test_local_embedder.py).

Each hand-built document is one string of "hello" words. o200k_base reads its first word as one token and
each later " hello" as one more, so a window of W tokens inside the string counts W + 2 in the embedder, and
the window holding the document's opening or closing punctuation at most a handful more, since bge splits
every punctuation character and o200k_base never reads one as more than one token. At W = 480 no window
exceeds 512, a share of 0. At W = 512 every full window exceeds 512, 9 of the 12 windows of the three
documents, far above 5 percent. The search starts at the input limit and steps down by 32, so W is 480.

calibrate_window takes any iterable of documents, so it is also given a one-pass iterator.
"""

import pytest

from p1_retrieval.chunkers import calibrate_window

HELLO_DOCUMENTS = [{"note": " ".join(["hello"] * count)} for count in (1500, 2000, 2500)]


@pytest.mark.parametrize(
    "pass_documents",
    [
        pytest.param(list, id="list-of-documents"),
        pytest.param(iter, id="one-pass-iterator-of-documents"),
    ],
)
def test_window_calibration_is_the_largest_multiple_of_32_whose_windows_stay_within_the_model_limit(
    bge_small, pass_documents
):
    calibration = calibrate_window(pass_documents(HELLO_DOCUMENTS), bge_small)
    assert calibration == (480, pytest.approx(0.0))


@pytest.mark.parametrize(
    "pass_documents",
    [
        pytest.param(list, id="empty-list"),
        pytest.param(iter, id="empty-iterator"),
    ],
)
def test_window_calibration_refuses_an_empty_set_of_documents(bge_small, pass_documents):
    with pytest.raises(ValueError):
        calibrate_window(pass_documents([]), bge_small)
