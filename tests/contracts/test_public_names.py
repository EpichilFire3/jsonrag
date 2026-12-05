"""The names a caller imports from the package itself."""

import subprocess
import sys

import pytest

import jsonrag


@pytest.mark.parametrize("name", jsonrag.__all__)
def test_public_name_is_what_its_own_module_defines(name):
    found = getattr(jsonrag, name)
    assert (found.__name__, getattr(sys.modules[found.__module__], name) is found) == (name, True)


def test_unknown_name_raises_the_usual_error():
    with pytest.raises(AttributeError, match="OpenAPI99Retriever"):
        _ = jsonrag.OpenAPI99Retriever


def test_importing_the_package_loads_none_of_its_modules():
    script = "import sys, jsonrag; print([name for name in sys.modules if name.startswith('jsonrag.')])"
    ran = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=True)
    assert ran.stdout.strip() == "[]"
