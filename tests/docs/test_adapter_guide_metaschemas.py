"""The adapter guide, docs/ADAPTERS.md, names the download command and the metaschemas' licence, in place of the notice the
package carried (generalization spec, Addendum 2, Behaviour 50 and the constraint on the licence field; ticket criterion 6).

No source gives the guide's words, so only markers are read, in any case: the command's module, each metaschema the spec
lists, and the licence and the publisher the old notice had to name. Which address and licence stand beside which metaschema
has no marker, and is read by the reviewers.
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
