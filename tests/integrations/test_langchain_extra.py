"""The extra `jsonrag[langchain]`: what it requires, and that LangChain is loaded by the integration alone (MVP spec,
Behaviour 10 and 14; the extra is the ticket's).
"""

import re
import subprocess
import sys
from importlib.metadata import requires


def test_extra_requires_langchain():
    # Spaces, quotes and parentheses are the build backend's choice.
    declared = [re.sub(r"[\s'\"()]", "", requirement) for requirement in requires("jsonrag")]
    assert "langchain>=1.5;extra==langchain" in declared


def test_integration_imports_in_a_fresh_interpreter(tmp_path):
    script = "from jsonrag.integrations.langchain import DocumentRetriever; print(DocumentRetriever.__name__)"
    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, cwd=tmp_path, check=False)
    assert (result.returncode, result.stdout.strip()) == (0, "DocumentRetriever"), result.stderr


def test_importing_the_package_loads_no_langchain_module(tmp_path):
    script = "import sys, jsonrag; print(sorted(name for name in sys.modules if name.startswith('lang')))"
    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, cwd=tmp_path, check=False)
    assert (result.returncode, result.stdout.strip()) == (0, "[]"), result.stderr
