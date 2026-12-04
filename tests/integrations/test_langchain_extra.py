"""The extra `jsonrag[langchain]`: what it requires, and that LangChain is loaded by the integration alone (MVP spec,
Behaviour 10 and 14; the extra is the ticket's).
"""

import subprocess
import sys
from importlib.metadata import requires

from packaging.requirements import Requirement


def run_in_fresh_interpreter(script, cwd):
    return subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, cwd=cwd, check=False)


def test_extra_requires_langchain():
    conditional = [entry for entry in map(Requirement, requires("jsonrag")) if entry.marker is not None]
    added = [
        (entry.name, str(entry.specifier))
        for entry in conditional
        if entry.marker.evaluate({"extra": "langchain"}) and not entry.marker.evaluate({"extra": ""})
    ]
    assert ("langchain", ">=1.5") in added


def test_integration_imports_in_a_fresh_interpreter(tmp_path):
    script = "from jsonrag.integrations.langchain import DocumentRetriever; print(DocumentRetriever.__name__)"
    result = run_in_fresh_interpreter(script, tmp_path)
    assert (result.returncode, result.stdout.strip()) == (0, "DocumentRetriever"), result.stderr


def test_importing_the_package_loads_no_langchain_module(tmp_path):
    script = "import sys, jsonrag; print(sorted(name for name in sys.modules if name.startswith('lang')))"
    result = run_in_fresh_interpreter(script, tmp_path)
    assert (result.returncode, result.stdout.strip()) == (0, "[]"), result.stderr
