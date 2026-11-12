"""The workspace: the evaluation package builds on the product package's contracts, and the
product package never depends on the evaluation package (.spec/p1-harness-core.md, Technical
constraints: "the evaluation package imports the product's contracts").

The GPU cache filler is research infrastructure in the evaluation package, and never a product
dependency (requirement 27, and Technical constraints: "Rules out: ... the GPU cache filler inside
the product package"). So the product declares no Kaggle tooling, meaning no requirement whose
normalised name starts with "kaggle", extras included. And importing the product modules the
filler builds on loads neither an evaluation module nor a Kaggle module.
"""

import re
import subprocess
import sys
from importlib.metadata import requires

from jsonrag.contracts import Contract
from jsonrag_eval.contracts import RunManifest

PRODUCT_DISTRIBUTION = "jsonrag"
EVALUATION_DISTRIBUTION = "jsonrag-eval"
KAGGLE_TOOLING_PREFIX = "kaggle"


def import_probe(modules: str, loaded: str) -> str:
    """A script that imports modules, then prints, sorted, every loaded module name for which the
    expression loaded (over `name`) holds."""
    return "\n".join(
        [
            "import sys",
            f"import {modules}",
            f"print(sorted(name for name in sys.modules if {loaded}))",
        ]
    )


IMPORT_THE_PRODUCT_CONTRACTS = import_probe(
    "jsonrag.conformance, jsonrag.contracts, jsonrag.protocols, jsonrag.provisional",
    "name.partition('.')[0] == 'jsonrag_eval'",
)
IMPORT_WHAT_THE_FILLER_BUILDS_ON = import_probe(
    "jsonrag.contracts, jsonrag.protocols, jsonrag.local_embedder, jsonrag.embedding_cache, jsonrag.remote",
    "name.partition('.')[0] == 'jsonrag_eval' or name.startswith('kaggle')",
)


def normalise_project_name(requirement: str) -> str:
    """The PEP 503 normalised project name a requirement string declares."""
    name = re.match(r"[A-Za-z0-9._-]+", requirement).group(0)
    return re.sub(r"[-_.]+", "-", name).lower()


def declared_by_the_product() -> list[str]:
    """The normalised name of every requirement the product distribution declares, extras included."""
    return [normalise_project_name(requirement) for requirement in requires(PRODUCT_DISTRIBUTION) or []]


def run_probe(script: str, cwd) -> subprocess.CompletedProcess:
    """Run an import probe in a fresh interpreter."""
    return subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, cwd=cwd, check=False)


def test_evaluation_run_manifest_is_built_on_the_product_contract_base():
    assert issubclass(RunManifest, Contract)


def test_product_distribution_declares_no_dependency_on_the_evaluation_package():
    assert EVALUATION_DISTRIBUTION not in declared_by_the_product()


def test_product_distribution_declares_no_dependency_on_kaggle_tooling():
    assert [name for name in declared_by_the_product() if name.startswith(KAGGLE_TOOLING_PREFIX)] == []


def test_importing_the_product_contracts_loads_no_evaluation_module(tmp_path):
    result = run_probe(IMPORT_THE_PRODUCT_CONTRACTS, tmp_path)
    assert (result.returncode, result.stdout.strip()) == (0, "[]"), result.stderr


def test_importing_the_product_modules_the_filler_builds_on_loads_no_filler_or_kaggle_module(tmp_path):
    result = run_probe(IMPORT_WHAT_THE_FILLER_BUILDS_ON, tmp_path)
    assert (result.returncode, result.stdout.strip()) == (0, "[]"), result.stderr
