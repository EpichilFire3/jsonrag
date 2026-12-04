"""The extra `jsonrag[mcp]`: what it requires, and that the MCP SDK is loaded by the integration alone, so the package
imports without it.
"""

import re
import subprocess
import sys
from importlib.metadata import requires


def test_extra_requires_the_mcp_sdk():
    # Spaces, quotes and parentheses are the build backend's choice, and any version of the SDK will do here.
    declared = [re.sub(r"[\s'\"()]", "", requirement) for requirement in requires("jsonrag")]
    sdk = [requirement for requirement in declared if re.match(r"mcp(?![\w.-])", requirement)]
    assert [requirement.partition(";")[2] for requirement in sdk] == ["extra==mcp"]


def test_importing_the_package_loads_no_mcp_module(tmp_path):
    script = "import sys, jsonrag; print(sorted(name for name in sys.modules if name.split('.')[0] == 'mcp'))"
    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, cwd=tmp_path, check=False)
    assert (result.returncode, result.stdout.strip()) == (0, "[]"), result.stderr
