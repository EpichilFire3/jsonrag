"""The product package declares no dependency on the GPU cache filler or on Kaggle tooling. The
filler is research infrastructure in the evaluation package, never a product dependency
(.spec/p1-harness-core.md, requirement 27, and Technical constraints: "Rules out: ... the GPU cache
filler inside the product package"; ticket criterion 4).

The filler lives in the evaluation distribution, jsonrag-eval. The existing test
test_workspace_packages.py already checks that the product's metadata does not declare
jsonrag-eval. The tests here add two checks: no declared requirement is Kaggle tooling, and
importing the product modules the filler builds on loads neither an evaluation module nor a Kaggle
module. Kaggle tooling means any distribution whose normalised name starts with "kaggle" (kaggle,
kagglehub, and the like). A requirement that is declared only under an extra still counts as
declared.
"""

import re
import subprocess
import sys
from importlib.metadata import requires

PRODUCT_DISTRIBUTION = "jsonrag"
KAGGLE_TOOLING_PREFIX = "kaggle"

# The product modules the filler imports or writes through, plus the ones every package builds on.
IMPORT_THE_PRODUCT_MODULES_THE_FILLER_BUILDS_ON = "\n".join(
    [
        "import sys",
        "import jsonrag.contracts, jsonrag.protocols, jsonrag.local_embedder, jsonrag.embedding_cache",
        "import jsonrag.conformance, jsonrag.provisional, jsonrag.remote",
        "print(sorted(name for name in sys.modules"
        " if name.partition('.')[0] == 'jsonrag_eval' or name.startswith('kaggle')))",
    ]
)


def normalise_project_name(requirement: str) -> str:
    """The PEP 503 normalised project name a requirement string declares."""
    name = re.match(r"[A-Za-z0-9._-]+", requirement).group(0)
    return re.sub(r"[-_.]+", "-", name).lower()


def test_product_distribution_declares_no_dependency_on_kaggle_tooling():
    declared = [normalise_project_name(requirement) for requirement in requires(PRODUCT_DISTRIBUTION) or []]
    assert [name for name in declared if name.startswith(KAGGLE_TOOLING_PREFIX)] == []


def test_importing_the_product_modules_the_filler_builds_on_loads_no_filler_or_kaggle_module(tmp_path):
    result = subprocess.run(
        [sys.executable, "-c", IMPORT_THE_PRODUCT_MODULES_THE_FILLER_BUILDS_ON],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        check=False,
    )
    assert (result.returncode, result.stdout.strip()) == (0, "[]"), result.stderr
