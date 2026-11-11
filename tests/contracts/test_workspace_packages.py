"""The workspace: the evaluation package builds on the product package's contracts, and the
product package never depends on the evaluation package (.spec/p1-harness-core.md, Technical
constraints: "the evaluation package imports the product's contracts")."""

import re
import subprocess
import sys
from importlib.metadata import requires

from jsonrag.contracts import Contract
from jsonrag_eval.contracts import RunManifest

PRODUCT_DISTRIBUTION = "jsonrag"
EVALUATION_DISTRIBUTION = "jsonrag-eval"

IMPORT_THE_PRODUCT_CONTRACTS = "\n".join(
    [
        "import sys",
        "import jsonrag.conformance, jsonrag.contracts, jsonrag.protocols, jsonrag.provisional",
        "print(sorted(name for name in sys.modules if name.partition('.')[0] == 'jsonrag_eval'))",
    ]
)


def normalise_project_name(requirement: str) -> str:
    """The PEP 503 normalised project name a requirement string declares."""
    name = re.match(r"[A-Za-z0-9._-]+", requirement).group(0)
    return re.sub(r"[-_.]+", "-", name).lower()


def test_evaluation_run_manifest_is_built_on_the_product_contract_base():
    assert issubclass(RunManifest, Contract)


def test_product_distribution_declares_no_dependency_on_the_evaluation_package():
    declared = [normalise_project_name(requirement) for requirement in requires(PRODUCT_DISTRIBUTION) or []]
    assert EVALUATION_DISTRIBUTION not in declared


def test_importing_the_product_contracts_loads_no_evaluation_module(tmp_path):
    result = subprocess.run(
        [sys.executable, "-c", IMPORT_THE_PRODUCT_CONTRACTS],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        check=False,
    )
    assert (result.returncode, result.stdout.strip()) == (0, "[]"), result.stderr
