"""The GPU cache filler: open data class texts are embedded on a Kaggle GPU kernel with the local
embedder's routine, and their vectors come back into the shared embedding cache under the keys the
local embedder uses, once the kernel's vectors agree with the CPU's at a per-text cosine of at least
0.999 over up to 200 texts. Every upload passes the routing guard as a hosted embedding call, so
restricted content raises before anything is sent.

The Kaggle command line is the one external boundary. Every filler here is built with
fake_kaggle_cli.py, the file beside this one, as its cli. It plays the Kaggle side in a directory of
the test's own: it logs each invocation, keeps a copy of each pushed directory, and on a pull hands
over the kernel output the test left there. That output is what a finished kernel leaves: an
embedding cache in the shared format at output/cache, holding one row per text under the local
embedder's key. No test pushes to the real Kaggle, reads a keys file, or needs a GPU. What only a
GPU kernel on Kaggle can show (the CUDA routine itself, and its agreement with the CPU on real
hardware) is out of reach here.

The kernel rows a test leaves are built from the local embedder's own CPU vectors. Each row is
c*v + sqrt(1 - c^2)*u: v is the text's CPU vector normalised, and u is a unit vector orthogonal to
v, drawn from a seeded generator. Each row's cosine to the CPU is then the literal c that the
test's table gives. A vector read back from the cache is the kernel's row, not one the local model
made: the two differ by far more than the 1e-6 tolerance the comparisons allow.

The local embedder (bge-small-en-v1.5 at the pinned revision, on the CPU provider), the embedding
cache and the routing guard are real. W-REST and W-PM content is restricted; W-GURU, W-SOC and W-BIG
content is open. The upload tests run behind tests/conftest.py's shared network guard, so a filler
that reached Kaggle by any route other than its cli fails the test that made it do so.

An empty list of texts is refused before anything is staged, sent or fetched. The agreement sample
is drawn from distinct texts, so repeating a text cannot crowd out another text. The filler also
refuses an embedder that is not on the CPU provider, but no test here can show it: a LocalEmbedder
on the CUDA provider cannot be built on a machine without CUDA.

The kernel script the upload sends (fill.py, as the fake CLI received it) is also run here, on the
CPU provider and offline. The test rewrites the script before running it: the pip install and the
CUDA library preload become no-ops, "cuda" becomes "cpu", /kaggle/input, /kaggle/working/cache and
/tmp/src point into the test's temporary directory, and Hugging Face runs offline against the
local model cache. Each rewrite must find its text in the script, so a rewrite meant to keep the
run offline cannot miss silently.

A fill named "<user>/<slug>" pushes a private dataset with that id, and a private GPU kernel with
the id "<user>/<slug>-kernel" that lists the dataset among its dataset sources. Kaggle refuses a
kernel push whose id equals its dataset's (409 Conflict). The download asks Kaggle for that
kernel's output.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from pairing import paired

from jsonrag.embedding_cache import FileEmbeddingCache, embed_cached, make_cache_key
from jsonrag.local_embedder import NO_PREFIXES
from jsonrag.protocols import CacheKey
from jsonrag_eval import filler as filler_module
from jsonrag_eval.filler import FillError, GpuCacheFiller
from jsonrag_eval.routing import RoutingError

FAKE_KAGGLE_CLI = Path(__file__).with_name("fake_kaggle_cli.py")
FILL_NAME = "toy-researcher/jsonrag-cache-fill"
FILL_KERNEL = "toy-researcher/jsonrag-cache-fill-kernel"
KERNEL_SEED = 2026

BGE_SMALL_MODEL = "BAAI/bge-small-en-v1.5"
BGE_SMALL_PINNED_REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"

SHA256_EMPTY = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
SHA256_ABC = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
SHA256_HELLO = "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
SHA256_HELLO_WORLD = "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9"

# The kernel's vectors are accepted when every per-text cosine between the CPU and the CUDA provider is
# at least 0.999, over a sample of up to 200 texts.
SAMPLE_SIZE = 200
ONE_ABOVE_THE_BOUND = 0.9991
ONE_BELOW_THE_BOUND = 0.9989
AGREEING = 0.9995
CLOSE_AGREEMENT = 0.9999

# Tolerances: a vector read back is its float32 kernel row; a returned cosine is within float32
# rounding of the cosine the row was built at, far inside the 1e-4 between the bound and its
# neighbours above.
VECTOR_TOLERANCE = 1e-6
COSINE_TOLERANCE = 1e-5

RESTRICTED_TEXTS = ["List the charges of a customer", "Refund a captured payment"]
OPEN_TEXTS = ["list all pets", "cancel an authorised payment", "health check"]
THREE_TEXTS = ["hello", "hello world", "abc"]

RESTRICTED_WORKLOADS = [
    pytest.param("w-rest", id="w-rest"),
    pytest.param("w-pm", id="w-pm"),
]
OPEN_WORKLOADS = [
    pytest.param("w-guru", id="w-guru"),
    pytest.param("w-soc", id="w-soc"),
    pytest.param("w-big", id="w-big"),
]
INPUT_MODES = [
    pytest.param("document", id="document-mode"),
    pytest.param("query", id="query-mode"),
]

# Texts that a staging or keying step could change on the way to Kaggle and back.
TEXT_SETS = [
    pytest.param(OPEN_TEXTS, id="plain-texts"),
    pytest.param(
        ["first line\nsecond line", "tab\tseparated", "carriage\r\nreturn"],
        id="newline-tab-carriage-return",
    ),
    pytest.param(["line separator", "paragraph separator"], id="unicode-line-and-paragraph-separators"),
    pytest.param(
        ["宠物列表", "مرحبا", "café", "café"],
        id="cjk-right-to-left-and-both-normal-forms-of-an-accent",
    ),
    pytest.param(
        ["family \U0001f468‍\U0001f469‍\U0001f467", "zero\u200bwidth"],
        id="emoji-with-joiners-and-zero-width-space",
    ),
    pytest.param(
        ['say "hello"', "back\\slash", '{"text": "not an object"}', "null", "0"],
        id="quotes-backslash-json-and-literal-strings",
    ),
    pytest.param(["", " ", "  padded  "], id="empty-whitespace-only-and-padded"),
]


def local_key(mode: str, sha256: str) -> CacheKey:
    """The local embedder's cache key for a text: bge-small at the pinned revision, the input mode,
    and the sha256 of the exact text."""
    return CacheKey(model=BGE_SMALL_MODEL, revision=BGE_SMALL_PINNED_REVISION, input_mode=mode, sha256=sha256)


THREE_TEXT_KEYS = [
    local_key("document", SHA256_HELLO),
    local_key("document", SHA256_HELLO_WORLD),
    local_key("document", SHA256_ABC),
]


def numbered_texts(count: int) -> list[str]:
    """count distinct short open texts."""
    return [f"open operation {number}: list the pets of owner {number}" for number in range(count)]


def kernel_rows(cpu_rows, cosines) -> np.ndarray:
    """One float32 kernel row per CPU row, at the cosine given for that row (see the module
    docstring)."""
    v = np.asarray(cpu_rows, dtype=np.float64)
    v = v / np.linalg.norm(v, axis=1, keepdims=True)
    drawn = np.random.default_rng(KERNEL_SEED).standard_normal(v.shape)
    u = drawn - np.sum(drawn * v, axis=1, keepdims=True) * v
    u = u / np.linalg.norm(u, axis=1, keepdims=True)
    c = np.asarray(cosines, dtype=np.float64)[:, None]
    return (c * v + np.sqrt(1.0 - c * c) * u).astype(np.float32)


def with_zero_last_row(rows: np.ndarray) -> np.ndarray:
    zeroed = rows.copy()
    zeroed[-1] = 0.0
    return zeroed


def as_lists(rows) -> list:
    """Each row as a list of floats; a cache miss stays None."""
    return [np.asarray(row).tolist() for row in rows]


def approximately(rows) -> list:
    """Each row as a matcher at the vector tolerance."""
    return [pytest.approx(row, abs=VECTOR_TOLERANCE) for row in np.asarray(rows).tolist()]


def holds_kernel_rows(cache_root, keys, rows) -> list[bool]:
    """For each key, whether the cache under cache_root holds that key's kernel row."""
    held = as_lists(FileEmbeddingCache(cache_root).get(keys))
    return [row == matcher for row, matcher in zip(held, approximately(rows), strict=True)]


def cosines_to(rows, references) -> list:
    """Each row's cosine to its reference row; a cache miss stays None."""
    return [
        None if row is None else float(np.dot(row, reference) / (np.linalg.norm(row) * np.linalg.norm(reference)))
        for row, reference in zip(rows, references, strict=True)
    ]


def replace_present(text: str, old: str, new: str) -> str:
    """text with every occurrence of old replaced by new. old must occur, so a rewrite that keeps
    the kernel script offline cannot miss silently."""
    if old not in text:
        raise ValueError(f"the kernel script does not contain {old!r}")
    return text.replace(old, new)


def offline_on_the_cpu(script: str, input_root: Path, output_cache: Path, source_root: Path) -> str:
    """The kernel script rewritten to run here: the pip install and the CUDA library preload become
    no-ops, the CUDA provider becomes the CPU provider, and the Kaggle paths and /tmp/src move into
    the test's temporary directory."""
    rewrites = [
        ('subprocess.run([sys.executable, "-m", "pip", "install", "-q", *REQUIREMENTS], check=True)', "None"),
        ("onnxruntime.preload_dlls()", "None"),
        ('provider="cuda"', 'provider="cpu"'),
        ("/kaggle/input", str(input_root)),
        ("/kaggle/working/cache", str(output_cache)),
        ("/tmp/src", str(source_root)),
    ]
    for old, new in rewrites:
        script = replace_present(script, old, new)
    return script


class FakeKaggle:
    """The Kaggle side of fake_kaggle_cli.py: what reached it, and the output its kernel left."""

    def __init__(self, root: Path) -> None:
        self.root = root

    @property
    def cli(self) -> tuple[str, ...]:
        return (sys.executable, str(FAKE_KAGGLE_CLI), str(self.root))

    def invocations(self) -> list:
        """The Kaggle arguments of every invocation, in order."""
        log = (self.root / "invocations.jsonl").read_text(encoding="utf-8")
        return [json.loads(line) for line in log.splitlines()]

    def received_kernel_script(self) -> str:
        """fill.py, as the kernel push sent it."""
        return (self.root / "received" / "kernel" / "fill.py").read_text(encoding="utf-8")

    def received_dataset_metadata(self) -> dict:
        """dataset-metadata.json, as the dataset create sent it."""
        return json.loads((self.root / "received" / "dataset" / "dataset-metadata.json").read_text(encoding="utf-8"))

    def received_kernel_metadata(self) -> dict:
        """kernel-metadata.json, as the kernel push sent it."""
        return json.loads((self.root / "received" / "kernel" / "kernel-metadata.json").read_text(encoding="utf-8"))

    def received_texts(self) -> list[str]:
        """The texts in the dataset Kaggle received: texts.jsonl, one JSON string per line."""
        content = (self.root / "received" / "dataset" / "texts.jsonl").read_text(encoding="utf-8")
        return [json.loads(line) for line in content.split("\n") if line]

    def kernel_output_cache(self) -> FileEmbeddingCache:
        """The cache a finished kernel leaves at output/cache, created empty when it is missing."""
        path = self.root / "kernel-output" / "cache"
        path.mkdir(parents=True, exist_ok=True)
        return FileEmbeddingCache(path)

    def leave_kernel_output(self, embedder, mode: str, texts, rows) -> None:
        """A finished kernel's output: each row under the local embedder's key for its text."""
        keys = [make_cache_key(embedder, mode, text) for text in texts]
        self.kernel_output_cache().put(keys, np.asarray(rows, dtype=np.float32))

    def leave_empty_kernel_output(self) -> None:
        """A finished kernel whose output cache holds no vector."""
        self.kernel_output_cache()


@pytest.fixture
def kaggle(monkeypatch, tmp_path):
    """The fake Kaggle side, with nothing received and no kernel output yet. A stub token and an
    empty Kaggle configuration directory mean nothing the filler starts can find real Kaggle
    credentials on the machine."""
    config = tmp_path / "kaggle-config"
    config.mkdir()
    monkeypatch.setenv("KAGGLE_API_TOKEN", "kaggle-token-stub")
    monkeypatch.setenv("KAGGLE_CONFIG_DIR", str(config))
    root = tmp_path / "kaggle"
    root.mkdir()
    (root / "invocations.jsonl").touch()
    return FakeKaggle(root)


@pytest.fixture
def workdir(tmp_path):
    """The filler's work directory: outside any git checkout, and not yet created."""
    return tmp_path / "fill"


@pytest.fixture
def build_filler(bge_small_at_pinned_revision, kaggle, workdir):
    """Builds a filler for a workload, using the local embedder, the work directory, and the fake
    Kaggle CLI as its cli."""

    def build(workload):
        return GpuCacheFiller(bge_small_at_pinned_revision, workload, FILL_NAME, workdir, cli=kaggle.cli)

    return build


@pytest.fixture
def open_filler(build_filler):
    """A filler for W-GURU, whose content is open."""
    return build_filler("w-guru")


@pytest.fixture
def cpu_rows(bge_small_at_pinned_revision):
    """The local embedder's own CPU vectors for texts in a mode."""

    def embed(texts, mode="document"):
        return np.asarray(bge_small_at_pinned_revision.embed(texts, mode))

    return embed


@pytest.mark.parametrize(("workload", "mode"), paired(RESTRICTED_WORKLOADS, INPUT_MODES))
def test_filler_upload_of_restricted_content_raises_before_anything_is_sent(
    build_filler, kaggle, no_hosted_endpoint, workload, mode
):
    filler = build_filler(workload)
    with pytest.raises(RoutingError):
        filler.upload(RESTRICTED_TEXTS, mode)
    assert kaggle.invocations() == []


@pytest.mark.parametrize("workload", OPEN_WORKLOADS)
def test_filler_upload_of_open_content_sends_the_texts_to_kaggle(build_filler, kaggle, no_hosted_endpoint, workload):
    build_filler(workload).upload(OPEN_TEXTS, "document")
    assert sorted(kaggle.received_texts()) == sorted(OPEN_TEXTS)


@pytest.mark.parametrize("texts", TEXT_SETS)
def test_filler_upload_sends_each_text_unchanged(open_filler, kaggle, no_hosted_endpoint, texts):
    open_filler.upload(texts, "document")
    assert sorted(kaggle.received_texts()) == sorted(texts)


def test_filler_upload_pushes_a_kernel_whose_id_is_the_fill_name_with_a_kernel_suffix_not_the_dataset_id(
    open_filler, kaggle, no_hosted_endpoint
):
    open_filler.upload(OPEN_TEXTS, "document")
    ids = (kaggle.received_dataset_metadata()["id"], kaggle.received_kernel_metadata()["id"])
    assert ids == (FILL_NAME, FILL_KERNEL)


def test_filler_upload_pushes_a_kernel_whose_dataset_sources_name_the_fill_dataset(
    open_filler, kaggle, no_hosted_endpoint
):
    open_filler.upload(OPEN_TEXTS, "document")
    assert FILL_NAME in kaggle.received_kernel_metadata()["dataset_sources"]


def test_filler_upload_pushes_the_kernel_only_after_the_dataset_is_ready(open_filler, kaggle, no_hosted_endpoint):
    open_filler.upload(OPEN_TEXTS, "document")
    assert [invocation[:2] for invocation in kaggle.invocations()] == [
        ["datasets", "create"],
        ["datasets", "status"],
        ["kernels", "push"],
    ]


def test_filler_upload_whose_dataset_never_turns_ready_pushes_no_kernel(
    open_filler, kaggle, no_hosted_endpoint, monkeypatch
):
    monkeypatch.setattr(filler_module, "DATASET_READY_TIMEOUT_SECONDS", 0)
    (kaggle.root / "dataset-status").write_text("pending")
    with pytest.raises(FillError, match="not ready"):
        open_filler.upload(OPEN_TEXTS, "document")
    assert [invocation[:2] for invocation in kaggle.invocations()] == [["datasets", "create"], ["datasets", "status"]]


def test_filler_download_gives_the_output_pull_the_long_timeout(open_filler, kaggle, cache_root, monkeypatch):
    # The pull of a large fill's output takes about an hour; it must not die at the other calls' 30-minute limit.
    seen = []
    real_run = filler_module.subprocess.run

    def run(command, **options):
        if "kernels" in command:
            seen.append((command[-4:-2], options.get("timeout")))
        return real_run(command, **options)

    monkeypatch.setattr(filler_module.subprocess, "run", run)
    kaggle.leave_empty_kernel_output()
    with pytest.raises(FillError):
        open_filler.download(FileEmbeddingCache(cache_root), THREE_TEXTS, "document")
    assert seen == [(["output", FILL_KERNEL], filler_module.OUTPUT_TIMEOUT_SECONDS)]
    assert filler_module.OUTPUT_TIMEOUT_SECONDS > filler_module.CLI_TIMEOUT_SECONDS


def test_filler_download_asks_kaggle_for_the_output_of_the_fill_kernel(
    open_filler, kaggle, cpu_rows, bge_small_at_pinned_revision, cache_root
):
    rows = kernel_rows(cpu_rows(THREE_TEXTS), [AGREEING] * 3)
    kaggle.leave_kernel_output(bge_small_at_pinned_revision, "document", THREE_TEXTS, rows)
    open_filler.download(FileEmbeddingCache(cache_root), THREE_TEXTS, "document")
    assert [invocation[:3] for invocation in kaggle.invocations()] == [["kernels", "output", FILL_KERNEL]]


@pytest.mark.parametrize("mode", INPUT_MODES)
def test_kernel_script_the_upload_sends_writes_the_local_embedder_keys_and_vectors(
    open_filler, kaggle, cpu_rows, tmp_path, no_hosted_endpoint, mode
):
    open_filler.upload(THREE_TEXTS, mode)
    input_root = tmp_path / "kaggle-input"
    mounted = input_root / "jsonrag-cache-fill"
    mounted.mkdir(parents=True)
    (mounted / "texts.jsonl").write_bytes((kaggle.root / "received" / "dataset" / "texts.jsonl").read_bytes())
    output_cache = tmp_path / "kaggle-working" / "cache"
    output_cache.mkdir(parents=True)
    script = tmp_path / "fill.py"
    script.write_text(
        offline_on_the_cpu(kaggle.received_kernel_script(), input_root, output_cache, tmp_path / "kernel-src"),
        encoding="utf-8",
    )
    result = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env={**os.environ, "HF_HUB_OFFLINE": "1"},
        check=False,
    )
    keys = [local_key(mode, SHA256_HELLO), local_key(mode, SHA256_HELLO_WORLD), local_key(mode, SHA256_ABC)]
    written = cosines_to(FileEmbeddingCache(output_cache).get(keys), cpu_rows(THREE_TEXTS, mode))
    assert (result.returncode, written) == (0, [pytest.approx(1.0, abs=VECTOR_TOLERANCE)] * 3), result.stderr


def test_kernel_script_builds_its_embedder_with_the_local_embedders_own_prefixes(
    open_filler, kaggle, no_hosted_endpoint
):
    # A model pinned with instruction prefixes (bge-base) refuses to be built without them, so the kernel must carry the
    # prefixes of the embedder the fill checks against, not the constructor's default.
    open_filler.upload(THREE_TEXTS, "document")
    script = kaggle.received_kernel_script()
    # bge-small, the fixture's model, is pinned with no prefixes.
    assert f"PREFIXES = {dict(NO_PREFIXES)!r}" in script
    assert 'LocalEmbedder(MODEL, REVISION, provider="cuda", prefixes=PREFIXES)' in script


def test_filler_upload_of_no_texts_is_refused_before_anything_is_staged_or_sent(
    open_filler, kaggle, workdir, no_hosted_endpoint
):
    with pytest.raises(FillError):
        open_filler.upload([], "document")
    assert (sorted(workdir.glob("dataset/*")), kaggle.invocations()) == ([], [])


def test_filler_download_of_no_texts_is_refused_before_anything_is_fetched(open_filler, kaggle, cache_root):
    kaggle.leave_empty_kernel_output()
    with pytest.raises(FillError):
        open_filler.download(FileEmbeddingCache(cache_root), [], "document")
    assert kaggle.invocations() == []


@pytest.mark.parametrize(
    ("mode", "texts", "keys"),
    [
        pytest.param("document", ["hello world"], [local_key("document", SHA256_HELLO_WORLD)], id="one-text"),
        pytest.param(
            "document",
            ["hello", "hello world", "abc", ""],
            [
                local_key("document", SHA256_HELLO),
                local_key("document", SHA256_HELLO_WORLD),
                local_key("document", SHA256_ABC),
                local_key("document", SHA256_EMPTY),
            ],
            id="four-texts-with-the-empty-text",
        ),
        pytest.param(
            "query",
            ["hello", "hello world"],
            [local_key("query", SHA256_HELLO), local_key("query", SHA256_HELLO_WORLD)],
            id="query-mode",
        ),
    ],
)
def test_filler_download_puts_the_kernel_vectors_under_the_local_embedder_keys(
    open_filler, kaggle, cpu_rows, bge_small_at_pinned_revision, cache_root, mode, texts, keys
):
    rows = kernel_rows(cpu_rows(texts, mode), [AGREEING] * len(texts))
    kaggle.leave_kernel_output(bge_small_at_pinned_revision, mode, texts, rows)
    open_filler.download(FileEmbeddingCache(cache_root), texts, mode)
    assert as_lists(FileEmbeddingCache(cache_root).get(keys)) == approximately(rows)


@pytest.mark.parametrize("texts", TEXT_SETS)
def test_local_embed_after_a_fill_reads_the_kernel_vectors_from_the_cache(
    open_filler, kaggle, cpu_rows, bge_small_at_pinned_revision, cache_root, texts
):
    rows = kernel_rows(cpu_rows(texts), [AGREEING] * len(texts))
    kaggle.leave_kernel_output(bge_small_at_pinned_revision, "document", texts, rows)
    open_filler.download(FileEmbeddingCache(cache_root), texts, "document")
    vectors = embed_cached(bge_small_at_pinned_revision, FileEmbeddingCache(cache_root), texts, "document")
    assert as_lists(vectors) == approximately(rows)


def test_filler_download_of_a_repeated_text_caches_its_kernel_vector(
    open_filler, kaggle, cpu_rows, bge_small_at_pinned_revision, cache_root
):
    distinct = ["hello world", "abc"]
    rows = kernel_rows(cpu_rows(distinct), [AGREEING, AGREEING])
    kaggle.leave_kernel_output(bge_small_at_pinned_revision, "document", distinct, rows)
    open_filler.download(FileEmbeddingCache(cache_root), ["hello world", "abc", "hello world"], "document")
    keys = [local_key("document", SHA256_HELLO_WORLD), local_key("document", SHA256_ABC)]
    assert as_lists(FileEmbeddingCache(cache_root).get(keys)) == approximately(rows)


# Embeds a 200-text sample on the real model: over 20 CPU seconds, so it runs on request, with --realdata.
@pytest.mark.realdata
def test_filler_download_caches_every_text_of_a_fill_larger_than_the_sample(
    open_filler, kaggle, cpu_rows, bge_small_at_pinned_revision, cache_root
):
    texts = numbered_texts(SAMPLE_SIZE + 1)
    rows = kernel_rows(cpu_rows(texts), [AGREEING] * len(texts))
    kaggle.leave_kernel_output(bge_small_at_pinned_revision, "document", texts, rows)
    open_filler.download(FileEmbeddingCache(cache_root), texts, "document")
    vectors = embed_cached(bge_small_at_pinned_revision, FileEmbeddingCache(cache_root), texts, "document")
    assert as_lists(vectors) == approximately(rows)


@pytest.mark.parametrize(
    ("texts", "cosines", "lowest"),
    [
        pytest.param(
            THREE_TEXTS,
            [CLOSE_AGREEMENT, ONE_ABOVE_THE_BOUND, AGREEING],
            0.9991,
            id="lowest-of-three-one-above-the-bound",
        ),
        pytest.param(["hello world"], [0.9993], 0.9993, id="one-text"),
        pytest.param(THREE_TEXTS, [AGREEING, AGREEING, AGREEING], 0.9995, id="all-equal"),
    ],
)
def test_filler_download_returns_the_lowest_cosine_between_the_kernel_and_the_cpu(
    open_filler, kaggle, cpu_rows, bge_small_at_pinned_revision, cache_root, texts, cosines, lowest
):
    rows = kernel_rows(cpu_rows(texts), cosines)
    kaggle.leave_kernel_output(bge_small_at_pinned_revision, "document", texts, rows)
    returned = open_filler.download(FileEmbeddingCache(cache_root), texts, "document")
    assert returned == pytest.approx(lowest, abs=COSINE_TOLERANCE)


@pytest.mark.parametrize(
    "make_rows",
    [
        pytest.param(
            lambda cpu: kernel_rows(cpu, [CLOSE_AGREEMENT, ONE_BELOW_THE_BOUND, CLOSE_AGREEMENT]),
            id="one-row-one-below-the-bound",
        ),
        pytest.param(
            lambda cpu: kernel_rows(cpu, [ONE_BELOW_THE_BOUND] * 3),
            id="every-row-one-below-the-bound",
        ),
        pytest.param(
            lambda cpu: kernel_rows(cpu, [CLOSE_AGREEMENT, CLOSE_AGREEMENT, -1.0]),
            id="one-row-opposite-to-the-cpu",
        ),
        pytest.param(
            lambda cpu: with_zero_last_row(kernel_rows(cpu, [CLOSE_AGREEMENT] * 3)),
            id="one-row-the-zero-vector-whose-cosine-is-undefined",
        ),
    ],
)
def test_filler_download_refuses_kernel_vectors_that_disagree_with_the_cpu(
    open_filler, kaggle, cpu_rows, bge_small_at_pinned_revision, cache_root, make_rows
):
    rows = make_rows(cpu_rows(THREE_TEXTS))
    kaggle.leave_kernel_output(bge_small_at_pinned_revision, "document", THREE_TEXTS, rows)
    with pytest.raises(FillError):
        open_filler.download(FileEmbeddingCache(cache_root), THREE_TEXTS, "document")
    assert holds_kernel_rows(cache_root, THREE_TEXT_KEYS, rows) == [False, False, False]


# Embeds a 200-text sample on the real model: over 20 CPU seconds, so it runs on request, with --realdata.
@pytest.mark.realdata
def test_filler_download_compares_every_text_of_a_200_text_fill(
    open_filler, kaggle, cpu_rows, bge_small_at_pinned_revision, cache_root
):
    texts = numbered_texts(SAMPLE_SIZE)
    rows = kernel_rows(cpu_rows(texts), [CLOSE_AGREEMENT] * (SAMPLE_SIZE - 1) + [ONE_BELOW_THE_BOUND])
    kaggle.leave_kernel_output(bge_small_at_pinned_revision, "document", texts, rows)
    with pytest.raises(FillError):
        open_filler.download(FileEmbeddingCache(cache_root), texts, "document")


def test_filler_download_samples_distinct_texts_so_a_repeated_text_cannot_hide_a_disagreeing_one(
    open_filler, kaggle, cpu_rows, bge_small_at_pinned_revision, cache_root
):
    # Two distinct texts, fewer than the sample, so both are compared, however often the first repeats.
    distinct = ["hello world", "abc"]
    rows = kernel_rows(cpu_rows(distinct), [CLOSE_AGREEMENT, ONE_BELOW_THE_BOUND])
    kaggle.leave_kernel_output(bge_small_at_pinned_revision, "document", distinct, rows)
    with pytest.raises(FillError):
        open_filler.download(FileEmbeddingCache(cache_root), ["hello world"] * SAMPLE_SIZE + ["abc"], "document")


@pytest.mark.parametrize(
    "leave_output",
    [
        pytest.param(
            lambda kaggle, embedder, rows: kaggle.leave_kernel_output(embedder, "document", THREE_TEXTS[:2], rows[:2]),
            id="one-of-three-texts-missing",
        ),
        pytest.param(
            lambda kaggle, embedder, rows: kaggle.leave_empty_kernel_output(),
            id="no-text-present",
        ),
        pytest.param(
            lambda kaggle, embedder, rows: kaggle.leave_kernel_output(embedder, "query", THREE_TEXTS, rows),
            id="present-only-under-the-other-input-mode",
        ),
    ],
)
def test_filler_download_refuses_a_kernel_output_missing_vectors(
    open_filler, kaggle, cpu_rows, bge_small_at_pinned_revision, cache_root, leave_output
):
    rows = kernel_rows(cpu_rows(THREE_TEXTS), [AGREEING] * 3)
    leave_output(kaggle, bge_small_at_pinned_revision, rows)
    with pytest.raises(FillError):
        open_filler.download(FileEmbeddingCache(cache_root), THREE_TEXTS, "document")
    assert holds_kernel_rows(cache_root, THREE_TEXT_KEYS, rows) == [False, False, False]
