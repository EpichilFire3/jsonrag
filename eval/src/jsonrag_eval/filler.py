"""The GPU cache filler: open content embedded on a Kaggle GPU by the local
embedder's own routine on the CUDA provider, and read back into the shared embedding cache. Research
infrastructure: the product package depends on neither this module nor the Kaggle tooling."""

import json
import random
import re
import subprocess
import time
from collections.abc import Sequence
from importlib.metadata import requires, version
from importlib.resources import files
from pathlib import Path
from typing import NamedTuple

import numpy as np

from jsonrag.contracts import InputMode
from jsonrag.embedding_cache import FileEmbeddingCache, make_cache_key
from jsonrag.local_embedder import LocalEmbedder
from jsonrag.protocols import EmbeddingCache
from jsonrag.remote import ProviderPreferences
from jsonrag_eval.routing import DATA_CLASSES, DataClass, Workload, check_route

KAGGLE_API = "https://www.kaggle.com/api/v1"
# Run through uvx, so no package declares the Kaggle tooling; the version phase 0 pushed its kernels with.
KAGGLE_CLI = ("uvx", "--from", "kaggle==2.2.5", "--with", "six", "kaggle")
CLI_TIMEOUT_SECONDS = 1800
# A fill's output comes down one file per request (about 22 MB a minute for 1.36 GB of vectors in the attended run),
# so the pull gets far longer than any other call; a timeout kills only the uvx wrapper and orphans the download.
OUTPUT_TIMEOUT_SECONDS = 6 * 3600
# Kaggle processes a new dataset after `datasets create` returns; a kernel pushed before it is ready runs without it.
DATASET_READY_POLL_SECONDS = 15
DATASET_READY_TIMEOUT_SECONDS = 1800
ACCELERATOR = "NvidiaTeslaT4"
TEXTS = "texts.jsonl"
SAMPLE = 200
MIN_COSINE = 0.999  # per text, the least cosine between the CPU and the CUDA provider

# Runs on Kaggle after the constants REQUIREMENTS, SOURCES, MODEL, REVISION, PREFIXES, MODE and TEXTS.
_KERNEL = """
import glob, json, subprocess, sys
from pathlib import Path

subprocess.run([sys.executable, "-m", "pip", "install", "-q", *REQUIREMENTS], check=True)
package = Path("/tmp/src/jsonrag")
package.mkdir(parents=True, exist_ok=True)
for name, source in SOURCES.items():
    (package / name).write_text(source)
sys.path.insert(0, str(package.parent))

import onnxruntime
# Phase 0's smoke kernel reached the CUDA provider on Kaggle's image after this call, which loads the
# CUDA and cuDNN libraries the image installs as pip packages.
onnxruntime.preload_dlls()
from jsonrag.embedding_cache import FileEmbeddingCache, embed_cached
from jsonrag.local_embedder import LocalEmbedder

[path] = glob.glob(f"/kaggle/input/**/{TEXTS}", recursive=True)
texts = [json.loads(line) for line in open(path)]
embedder = LocalEmbedder(MODEL, REVISION, provider="cuda", prefixes=PREFIXES)
embed_cached(embedder, FileEmbeddingCache(Path("/kaggle/working/cache")), texts, MODE)
"""


class DatasetLicence(NamedTuple):
    """The licence an uploaded copy carries: Kaggle's name for it and the notice written beside the texts."""

    name: str
    notice: str


class FillError(Exception):
    """A fill that cannot go on: it has no texts, or the kernel's output is missing vectors or disagrees
    with the CPU, and so stays out of the cache."""


class GpuCacheFiller:
    """One fill: a private Kaggle dataset of texts called name ("<user>/<slug>", new for each fill)
    and a private GPU kernel called name with "-kernel" appended (Kaggle refuses a kernel whose id is
    the dataset's), staged and downloaded under workdir. embedder is the CPU reference the kernel's
    vectors are checked against. cli is the Kaggle command line, which reads KAGGLE_API_TOKEN from
    the environment. `licence`, when given, is the licence the uploaded copy keeps (FHIR's ODbL notice)."""

    def __init__(
        self,
        embedder: LocalEmbedder,
        workload: Workload,
        name: str,
        workdir: Path,
        cli: Sequence[str] = KAGGLE_CLI,
        licence: DatasetLicence | None = None,
    ):
        # A CUDA embedder here would check the kernel's CUDA vectors against CUDA, and always agree.
        if embedder.provider != "cpu":
            raise ValueError(f"the filler checks the kernel against the CPU provider, not {embedder.provider}")
        self._embedder = embedder
        self._data_class: DataClass = DATA_CLASSES[workload]
        self._name = name
        self._kernel_name = f"{name}-kernel"
        self._workdir = workdir
        self._cli = cli
        self._licence = licence
        # Opened first, so a workdir a git checkout would track is refused before any text is staged in it.
        self._output = FileEmbeddingCache(workdir / "output" / "cache")

    def _run(self, *args: str, timeout: float = CLI_TIMEOUT_SECONDS) -> None:
        subprocess.run([*self._cli, *args], check=True, timeout=timeout)

    def _render_kernel(self, mode: InputMode) -> str:
        """The product's own sources and dependencies at the versions installed here, onnxruntime
        swapped for its CUDA build, so the kernel runs this machine's routine with only the provider
        changed."""
        names = [re.split(r"[^\w.-]", requirement, maxsplit=1)[0] for requirement in requires("jsonrag") or []]
        constants = {
            "REQUIREMENTS": [f"{'onnxruntime-gpu' if n == 'onnxruntime' else n}=={version(n)}" for n in names],
            "SOURCES": {f.name: f.read_text() for f in files("jsonrag").iterdir() if f.name.endswith(".py")},
            "MODEL": self._embedder.model,
            "REVISION": self._embedder.revision,
            # The model's pinned instruction prefixes: bge-base refuses to be built without its own.
            "PREFIXES": dict(self._embedder._prefixes),
            "MODE": mode,
            "TEXTS": TEXTS,
        }
        return "".join(f"{name} = {value!r}\n" for name, value in constants.items()) + _KERNEL

    def upload(self, texts: Sequence[str], mode: InputMode) -> None:
        """Raises RoutingError for restricted content, and FillError for no texts, before anything is
        staged or sent."""
        check_route(self._data_class, "other", KAGGLE_API, ProviderPreferences())
        if not texts:
            raise FillError("a fill needs at least one text")
        slug = self._name.partition("/")[2]
        dataset, kernel = self._workdir / "dataset", self._workdir / "kernel"
        dataset.mkdir(parents=True, exist_ok=True)
        kernel.mkdir(parents=True, exist_ok=True)
        (dataset / TEXTS).write_text("".join(f"{json.dumps(text)}\n" for text in texts))
        licence = "other"
        if self._licence is not None:
            licence = self._licence.name
            (dataset / "NOTICE.txt").write_text(self._licence.notice + "\n")
        dataset_metadata = {"id": self._name, "title": slug, "licenses": [{"name": licence}]}
        (dataset / "dataset-metadata.json").write_text(json.dumps(dataset_metadata, indent=1))
        (kernel / "fill.py").write_text(self._render_kernel(mode))
        kernel_metadata = {
            "id": self._kernel_name,
            "title": f"{slug}-kernel",
            "code_file": "fill.py",
            "language": "python",
            "kernel_type": "script",
            "is_private": True,
            "enable_gpu": True,
            "enable_tpu": False,
            "enable_internet": True,
            "machine_shape": ACCELERATOR,
            "dataset_sources": [self._name],
            "competition_sources": [],
            "kernel_sources": [],
            "model_sources": [],
        }
        (kernel / "kernel-metadata.json").write_text(json.dumps(kernel_metadata, indent=1))
        self._run("datasets", "create", "-p", str(dataset), "-q")
        self._wait_for_dataset()
        self._run("kernels", "push", "-p", str(kernel), "--accelerator", ACCELERATOR)

    def _wait_for_dataset(self) -> None:
        """Returns once Kaggle reports the fill's dataset ready; FillError, before any kernel is pushed, when it is not
        ready within DATASET_READY_TIMEOUT_SECONDS. A kernel pushed earlier is refused its dataset source and fails."""
        deadline = time.monotonic() + DATASET_READY_TIMEOUT_SECONDS
        while True:
            status = subprocess.run(
                [*self._cli, "datasets", "status", self._name],
                check=True,
                capture_output=True,
                text=True,
                timeout=CLI_TIMEOUT_SECONDS,
            ).stdout.strip()
            if status.lower().endswith("ready"):
                return
            if time.monotonic() >= deadline:
                raise FillError(
                    f"dataset {self._name} is not ready on Kaggle (last status {status!r}); no kernel pushed"
                )
            time.sleep(DATASET_READY_POLL_SECONDS)

    def download(self, cache: EmbeddingCache, texts: Sequence[str], mode: InputMode) -> float:
        """Puts the finished kernel's vectors into cache under the keys the local embedder uses, once
        up to SAMPLE of them agree with the same texts embedded here; returns the lowest cosine."""
        if not texts:
            raise FillError("a fill needs at least one text")
        self._run(
            "kernels", "output", self._kernel_name, "-p", str(self._workdir / "output"), timeout=OUTPUT_TIMEOUT_SECONDS
        )
        keys = [make_cache_key(self._embedder, mode, text) for text in texts]
        found = [vector for vector in self._output.get(keys) if vector is not None]
        if len(found) < len(keys):
            raise FillError(
                f"kernel {self._kernel_name} returned {len(found)} of {len(keys)} vectors; has it finished?"
            )
        vectors = np.stack(found)
        rows = {text: row for row, text in enumerate(texts)}
        # Seeded, so a rerun checks the same texts; drawn from distinct texts, so a repeat never takes a place.
        sample = random.Random(0).sample(list(rows), min(SAMPLE, len(rows)))
        here, there = self._embedder.embed(sample, mode), vectors[[rows[text] for text in sample]]
        cosines = (here * there).sum(axis=1) / (np.linalg.norm(here, axis=1) * np.linalg.norm(there, axis=1))
        lowest = float(cosines.min())
        if not (np.isfinite(lowest) and lowest >= MIN_COSINE):
            raise FillError(
                f"kernel {self._kernel_name} disagrees with the CPU: cosine {lowest} over {len(sample)} texts"
            )
        cache.put(keys, vectors)
        return lowest
