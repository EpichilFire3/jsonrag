"""The adapter guide, docs/ADAPTERS.md, names the command that downloads the metaschemas, each metaschema,
and the Apache 2.0 licence.

The guide is free to choose its words, so only markers are read, in any case: the command's module, the name and
version of each metaschema, and the licence. Which address and licence stand beside which metaschema
has no marker, and is not read.
"""

import re
from pathlib import Path

import pytest

ADAPTER_GUIDE = Path(__file__).resolve().parents[2] / "docs" / "ADAPTERS.md"


@pytest.mark.parametrize(
    "marker",
    [
        pytest.param(r"jsonrag\.download_metaschemas", id="command"),
        pytest.param(r"\bswagger 2\.0\b", id="swagger-2.0"),
        pytest.param(r"\bopenapi 3\.0\b", id="openapi-3.0"),
        pytest.param(r"\bopenapi 3\.1\b", id="openapi-3.1"),
        pytest.param(r"\bcyclonedx 1\.5\b", id="cyclonedx-1.5"),
        pytest.param(r"\bkubernetes crd\b", id="kubernetes-crd-v1"),
        pytest.param(r"\bpostman 2\.1\b", id="postman-2.1"),
        pytest.param(r"\bsarif 2\.1\.0\b", id="sarif-2.1.0"),
        pytest.param(r"\bapache\b[^\n]{0,20}\b2\.0\b", id="apache-2.0"),
    ],
)
def test_adapter_guide_names_the_command_the_metaschemas_and_their_licence(marker):
    assert re.search(marker, ADAPTER_GUIDE.read_text(encoding="utf-8"), re.IGNORECASE)
