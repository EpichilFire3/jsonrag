"""Counting the tokens of a large batch in one call holds memory bounded by its batch and returns one
count per text (ticket #35, PRB-12: 224,017 W-GURU leaf texts counted in one call ran a 7 GB machine
out of memory).

The count runs in a child interpreter, so a count that holds every encoding at once costs the child,
not the test session, and its peak is the child's alone. The child builds bge-small-en-v1.5 at the
pinned revision, warms the tokenizer on 64 texts, resets its peak resident set through
/proc/self/clear_refs, counts every text in one call, and reports how far the peak rose above the
resident set just before the call, with the counts.

The batch is 50,000 texts of 200 one-token words, 202 tokens each with [CLS] and [SEP]: 10,100,000
tokens. Holding every encoding at once keeps all of them alive, at least 32 bytes each in ids, masks
and offsets before any token string, over 300 MB. One batch of up to about a thousand such texts is a
few tens of MB. The ticket gives no number for the bound, only that the count "should hold memory
bounded by its batch, as embedding already does", so the budget of 128 MiB sits between the two: a
count that holds every encoding exceeds it, and one that holds a batch of up to about a thousand
texts stays under it. The texts are one string repeated, so the input list itself is 400 KB and lies
under the resident set before the call.
"""

import json
import subprocess
import sys

import pytest
from build_once import build_once

# The child counts 10 million tokens on the real model: 47 CPU seconds, over the wide run's 10 second limit, and the
# batch size that separates bounded from unbounded memory cannot be scaled down. It runs on request, with --realdata.
pytestmark = pytest.mark.realdata

BGE_SMALL_MODEL = "BAAI/bge-small-en-v1.5"
BGE_SMALL_PINNED_REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"

TEXT_COUNT = 50_000
WORDS_PER_TEXT = 200
# 200 one-token words plus the two special tokens.
TOKENS_PER_TEXT = 202
PEAK_GROWTH_BUDGET_KIB = 131_072
CHILD_TIMEOUT_SECONDS = 900

COUNT_IN_ONE_CALL = "\n".join(
    [
        "import json, sys",
        "from jsonrag.local_embedder import LocalEmbedder",
        "",
        "def status_kib(field):",
        "    with open('/proc/self/status', encoding='ascii') as status:",
        "        line = next(line for line in status if line.startswith(field + ':'))",
        "    return int(line.split()[1])",
        "",
        "model, revision, text_count, words = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])",
        "embedder = LocalEmbedder(model, revision, provider='cpu')",
        "texts = ['hello ' * words] * text_count",
        "embedder.count_tokens(texts[:64], 'document')",
        "with open('/proc/self/clear_refs', 'w', encoding='ascii') as clear_refs:",
        "    clear_refs.write('5')",
        "before = status_kib('VmRSS')",
        "counts = embedder.count_tokens(texts, 'document')",
        "peak = status_kib('VmHWM')",
        "print(json.dumps({'peak_growth_kib': peak - before, 'counts': counts}))",
    ]
)


@pytest.fixture(scope="module")
def large_count(tmp_path_factory):
    """What the child reported after counting TEXT_COUNT texts in one call: its peak growth in KiB
    and the counts, read from the last line it printed. The child is killed by the kernel (exit 137) when the count runs it out of
    memory; the fixture then fails with the child's exit code and error output. The child runs once for the
    session, not once per xdist worker."""

    def count():
        completed = subprocess.run(
            [
                sys.executable,
                "-c",
                COUNT_IN_ONE_CALL,
                BGE_SMALL_MODEL,
                BGE_SMALL_PINNED_REVISION,
                str(TEXT_COUNT),
                str(WORDS_PER_TEXT),
            ],
            capture_output=True,
            text=True,
            cwd=tmp_path_factory.mktemp("large-count"),
            check=False,
            timeout=CHILD_TIMEOUT_SECONDS,
        )
        if completed.returncode != 0:
            pytest.fail(f"the counting child exited {completed.returncode}: {completed.stderr[-4000:]}")
        return json.loads(completed.stdout.strip().splitlines()[-1])

    return build_once(tmp_path_factory, "token-count-memory-large-count", count)


def test_counting_fifty_thousand_texts_in_one_call_returns_one_count_per_text(large_count):
    assert large_count["counts"] == [TOKENS_PER_TEXT] * TEXT_COUNT


def test_counting_fifty_thousand_texts_in_one_call_keeps_peak_memory_growth_under_the_budget(large_count):
    assert large_count["peak_growth_kib"] < PEAK_GROWTH_BUDGET_KIB, large_count["peak_growth_kib"]
