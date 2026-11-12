"""Shared by every test directory: the data contracts the two packages list, how a test reads the
version the code declares for one (.spec/p1-harness-core.md, requirement 10: each subclass declares
its version as the schema_version default), the one deterministic embedder for open text, and the
built corpus.

A test that takes `data_contract` runs once per data contract the two packages list, so a contract
added to either package's CONTRACTS joins every such test without an edit here. The embedder is an
implementation of jsonrag.protocols.Embedder, the external boundary a dense retriever reads, that
embeds any text without a model.

The built corpus is read-only data, read for real. It lives only in the main checkout, at
eval/corpus/data under the parent of git's common directory, whether the tests run there or in a
worktree, and it is built and verified when its VALIDATION.json exists. A test that takes
`corpus_root` fails without it, saying where it looked. The OpenAPI corpus property module is
collected only when the corpus is built; otherwise the run's summary names the missing file and the
module left out, so its tests neither pass vacuously nor fail (requirement 44). A test that takes
`corpus_document` runs once per OpenAPI document of the built corpus (requirement 30: the whole
built corpus), as (workload, path relative to the workload directory).
"""

import hashlib
import subprocess
from pathlib import Path

import numpy as np
import pytest

from jsonrag import contracts as product_contracts
from jsonrag.protocols import Embedder
from jsonrag_eval import contracts as evaluation_contracts

DATA_CONTRACTS = (*product_contracts.CONTRACTS, *evaluation_contracts.CONTRACTS)

CORPUS_MARKER = "VALIDATION.json"
OPENAPI_CORPUS_MODULE = Path(__file__).parent / "openapi" / "test_openapi_corpus_properties.py"
W_REST_DOCUMENTS = ("spotify_oas.json", "tmdb_oas.json")
W_BIG_DOCUMENTS = ("stripe_spec3.json", "github_api.github.com.json", "kubernetes_swagger.json")


def find_corpus_directory():
    """eval/corpus/data under the main checkout, the parent of git's common directory; None when git
    cannot say where that is."""
    try:
        common_dir = subprocess.run(
            ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
            cwd=Path(__file__).parent,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    return Path(common_dir).parent / "eval" / "corpus" / "data"


CORPUS = find_corpus_directory()
CORPUS_IS_BUILT = CORPUS is not None and (CORPUS / CORPUS_MARKER).is_file()


def list_openapi_documents(corpus):
    """Every OpenAPI document of the built corpus, as (workload, path relative to the workload
    directory): W-GURU's YAML files, the two W-REST and three W-BIG documents, and every W-SOC service
    file."""
    return [
        *(("w-guru", path.name) for path in sorted((corpus / "w-guru").glob("*.yaml"))),
        *(("w-rest", name) for name in W_REST_DOCUMENTS),
        *(("w-big", name) for name in W_BIG_DOCUMENTS),
        *(
            ("w-soc", path.relative_to(corpus / "w-soc").as_posix())
            for path in sorted((corpus / "w-soc").glob("*/*/*/openapi.json"))
        ),
    ]


def pytest_generate_tests(metafunc):
    if "data_contract" in metafunc.fixturenames:
        metafunc.parametrize(
            "data_contract",
            DATA_CONTRACTS,
            ids=[contract.__name__ for contract in DATA_CONTRACTS],
        )
    if "corpus_document" in metafunc.fixturenames and CORPUS_IS_BUILT:
        documents = list_openapi_documents(CORPUS)
        metafunc.parametrize(
            "corpus_document",
            documents,
            ids=[f"{workload}/{document}" for workload, document in documents],
            scope="module",
        )


def pytest_ignore_collect(collection_path, config):
    if collection_path.name == OPENAPI_CORPUS_MODULE.name and not CORPUS_IS_BUILT:
        return True
    return None


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    if not CORPUS_IS_BUILT:
        terminalreporter.write_line(
            f"corpus not built: no {CORPUS / CORPUS_MARKER if CORPUS else 'git common directory'}; "
            f"not collected: {OPENAPI_CORPUS_MODULE} (the OpenAPI corpus property tests)"
        )


@pytest.fixture(scope="session")
def corpus_root():
    """The built corpus directory of the main checkout. A test that reads it fails without it, saying
    where it looked."""
    if CORPUS is None or not CORPUS.is_dir():
        pytest.fail(f"no built corpus at {CORPUS}; these tests read it and fail without it")
    return CORPUS


@pytest.fixture(scope="session")
def corpus_documents(corpus_root):
    """Every OpenAPI document of the built corpus, as (workload, path relative to the workload
    directory), the list `corpus_document` runs over."""
    return list_openapi_documents(corpus_root)


def read_version(contract):
    """The version the code declares for a data contract: the default of its schema_version field."""
    return contract.model_fields["schema_version"].default


@pytest.fixture(name="read_version")
def read_version_fixture():
    """read_version, for tests and for the fixtures that build payloads."""
    return read_version


@pytest.fixture
def data_contracts():
    """Every data contract the two packages list."""
    return DATA_CONTRACTS


_PREFIXES = {"document": "passage: ", "query": "query: "}


class _HashEmbedder(Embedder):
    """Correct and sync-only: one deterministic unit-length float32 row per text, the mode's input
    prefix included. aembed is the contract's default."""

    @property
    def model(self) -> str:
        return "toy/hash-embedder"

    @property
    def revision(self) -> str:
        return "1111111111111111111111111111111111111111"

    @property
    def input_limit(self) -> int:
        return 512

    def count_tokens(self, texts, mode):
        return [len(f"{_PREFIXES[mode]}{text}".split()) + 2 for text in texts]

    def embed(self, texts, mode):
        rows = np.zeros((len(texts), 8), dtype=np.float32)
        for row, text in zip(rows, texts, strict=True):
            digest = hashlib.sha256(f"{_PREFIXES[mode]}{text}".encode()).digest()
            row[:] = np.frombuffer(digest[:8], dtype=np.uint8).astype(np.float32) + 1.0
        return rows / np.linalg.norm(rows, axis=1, keepdims=True)


@pytest.fixture
def hash_embedder():
    """An embedder for any text."""
    return _HashEmbedder()
