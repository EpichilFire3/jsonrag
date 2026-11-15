"""What a recorded run records beside its manifest's configuration: the R, lme4 and emmeans versions read
from this machine, and the configuration as run, the file verbatim followed by a [measured] table of what
the run computed (ticket #31, criterion 14; .spec/p1-retrieval-build.md, Behaviour 14; ruling R18 c;
implementer ruling "RunManifest has no field for W ... or the R, lme4 and emmeans versions, so they go in
a [measured] table appended to the configuration as run, which the manifest's config field holds
verbatim"). The manifest holding RunEnd.config verbatim is tests/runs/test_run_manifest.py's.

The versions are checked against Rscript itself, which the bundle declares installed: R's dotted version
from getRversion(), and each package's installed version in the two spellings R gives it, packageVersion's
dotted form and the DESCRIPTION file's Version field.
"""

import shutil
import subprocess
import tomllib

import pytest

from p1_retrieval.analysis import read_r_versions
from p1_retrieval.run import write_measured

PACKAGES = [pytest.param("lme4", id="lme4"), pytest.param("emmeans", id="emmeans")]

CARD_CONFIGURATION = """\
cache = "~/.cache/json-rag/embeddings"
budget_minutes = 240
rulings = [".implement/_orch/rulings.md"]
ledgers = [".implement/24.md", ".implement/31.md"]

[recheck]
provider = "openrouter"
model = "openai/text-embedding-3-large"
revision = "openrouter-api"
input_limit = 8191
data_collection = "deny"
cap_usd = 2.50
price_per_token = 1.3e-7
keys = "~/.config/json-rag/keys.env"
key = "OPENROUTER_API_KEY"
"""

CONFIGURATIONS = [
    pytest.param(CARD_CONFIGURATION, id="ending-in-a-table"),
    pytest.param('cache = "/tmp/embeddings"\nbudget_minutes = 240', id="no-final-newline"),
    pytest.param('# only a comment\ncache = "/tmp/embeddings"\n', id="top-level-keys-only"),
]

# Binary-exact floats, so the table read back compares by equality.
MEASURED = {
    "window": 224,
    "window_exceeding_share": 0.25,
    "recursive_json_chunks": 22789,
    "recursive_json_over_window": 1068,
    "recheck_projected_usd": 0.5,
    "recheck_projected_usd_no_w_big": 0.375,
    "recheck_w_big": "dropped",
    "R": "R version 4.4.1 (2024-06-14)",
    "lme4": "1.1.35.5",
    "emmeans": "1.10.5",
}


def ask_r(expression):
    return subprocess.run(
        [shutil.which("Rscript"), "-e", expression], capture_output=True, text=True, check=True
    ).stdout


def installed_spellings(package):
    """The package's installed version as packageVersion and as its DESCRIPTION file write it."""
    printed = ask_r(
        f'cat(as.character(packageVersion("{package}")), packageDescription("{package}")$Version, sep = "\\n")'
    )
    return set(printed.split())


def test_r_versions_are_named_r_lme4_and_emmeans():
    assert set(read_r_versions()) == {"R", "lme4", "emmeans"}


def test_r_version_string_holds_the_installed_r_version():
    installed = ask_r("cat(as.character(getRversion()))").strip()
    assert installed in read_r_versions()["R"]


@pytest.mark.parametrize("package", PACKAGES)
def test_r_versions_give_the_installed_version_of_the_package(package):
    assert read_r_versions()[package] in installed_spellings(package)


@pytest.mark.parametrize("text", CONFIGURATIONS)
def test_configuration_as_run_starts_with_the_file_verbatim(text):
    assert write_measured(text, MEASURED).startswith(text)


@pytest.mark.parametrize("text", CONFIGURATIONS)
def test_configuration_as_run_holds_what_the_run_measured_as_its_measured_table(text):
    assert tomllib.loads(write_measured(text, MEASURED))["measured"] == MEASURED


@pytest.mark.parametrize("text", CONFIGURATIONS)
def test_configuration_as_run_keeps_the_files_own_settings(text):
    settings = tomllib.loads(write_measured(text, MEASURED))
    assert {key: value for key, value in settings.items() if key != "measured"} == tomllib.loads(text)
