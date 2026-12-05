"""The usage text of the two demo scripts: the download of the metaschemas comes before the run of the script.

The usage text is the script's module docstring. scripts/ is not a package, so it is read by path and nothing is run.
"""

import ast
import re
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).parents[2] / "scripts"


@pytest.mark.parametrize("name", ["demo_stripe_plan.py", "demo_sbom_question.py"])
def test_usage_text_names_the_metaschema_download_before_the_run_of_the_script(name):
    usage = ast.get_docstring(ast.parse((SCRIPTS / name).read_text(encoding="utf-8")))
    steps = re.findall(rf"python -m jsonrag\.download_metaschemas|scripts/{re.escape(name)}", usage)
    assert steps[:2] == ["python -m jsonrag.download_metaschemas", f"scripts/{name}"], usage
