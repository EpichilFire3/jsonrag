"""The analysis run on its own over a directory of committed tables: it reads every per_query table
there, writes its outputs beside them with the R, lme4 and emmeans versions and the seed, runs no
retrieval, never brings R into the harness, and writes the same outputs each time it runs over the
same tables. Past its time limit it fails as a whole, raising TimeoutExpired and leaving nothing
beside the tables; a timeout never selects step 4 (.spec/p1-retrieval-build.md, requirement 14 and
Technical constraints; card Addendum 1, item C; orchestrator ruling R19 b)."""

import shutil
import subprocess
import sys

import pytest

from p1_retrieval.analysis import DEFAULT_SEED, run_analysis
from p1_retrieval.contracts import PerQueryRow

# Under xdist every worker rebuilds a module's R fits; one group keeps the tests that share the
# session's regular_run (and this module's own runs) on one worker, which pays for them once (#78).
pytestmark = pytest.mark.xdist_group("p1-regular-run")

OUTPUTS = (
    "analysis_effects.tsv",
    "analysis_pairs.tsv",
    "analysis_simple_effects.tsv",
    "analysis_models.tsv",
    "analysis_run.tsv",
)
R_BRIDGES = {"rpy2", "pymer4"}
REPEATED_SEED = 47

# A limit no Rscript run can finish inside: starting R alone takes longer.
TOO_SHORT_SECONDS = 0.01

# R code printing, one per line, the R version string and the installed lme4 and emmeans versions.
INSTALLED_VERSIONS = (
    'cat(R.version.string, as.character(packageVersion("lme4")), '
    'as.character(packageVersion("emmeans")), sep = "\\n")'
)


@pytest.fixture(scope="module")
def installed_r_versions():
    """The versions R itself reports on this machine."""
    listed = subprocess.run(
        [shutil.which("Rscript"), "-e", INSTALLED_VERSIONS],
        capture_output=True,
        text=True,
        check=True,
    )
    r, lme4, emmeans = listed.stdout.splitlines()
    return {"r": r, "lme4": lme4, "emmeans": emmeans}


@pytest.fixture(scope="module")
def repeated_outputs(tmp_path_factory, bootstrap_rows, write_per_query_table):
    """Table B run twice in one directory with one seed, each run's outputs read as bytes. The second
    run also finds the first run's outputs beside the table."""
    directory = tmp_path_factory.mktemp("repeated")
    write_per_query_table(directory, "per_query.tsv", bootstrap_rows)
    run_analysis(directory, seed=REPEATED_SEED)
    first = {name: (directory / name).read_bytes() for name in OUTPUTS}
    run_analysis(directory, seed=REPEATED_SEED)
    second = {name: (directory / name).read_bytes() for name in OUTPUTS}
    return first, second


def test_analysis_writes_its_outputs_beside_the_tables(regular_run):
    assert set(OUTPUTS) <= regular_run.files


def test_analysis_adds_nothing_beside_the_tables_but_its_outputs(regular_run):
    assert regular_run.files == {"per_query_a.tsv", "per_query_b.tsv", *OUTPUTS}


def test_analysis_reads_every_per_query_table_in_the_directory(regular_run):
    model_a = regular_run.models["A"]
    assert (int(model_a["rows"]), int(model_a["queries"])) == (4800, 120)


def test_run_record_holds_the_r_lme4_and_emmeans_versions(regular_run, installed_r_versions):
    recorded = {key: regular_run.run[key] for key in ("r", "lme4", "emmeans")}
    assert recorded == installed_r_versions


def test_run_record_holds_the_default_seed_when_none_is_given(regular_run):
    assert int(float(regular_run.run["seed"])) == DEFAULT_SEED


@pytest.mark.parametrize(
    ("key", "value"),
    [
        pytest.param("margin", 0.03, id="margin-3-points"),
        pytest.param("resamples", 10000, id="resamples-10000"),
    ],
)
def test_run_record_holds_the_card_settings(key, value, regular_run):
    assert float(regular_run.run[key]) == pytest.approx(value)


def test_run_record_holds_the_table_schema_version(regular_run, read_version):
    assert regular_run.run["schema_version"] == read_version(PerQueryRow)


@pytest.mark.usefixtures("regular_run")
def test_analysis_brings_no_r_bridge_into_the_harness():
    loaded = {name.partition(".")[0] for name in sys.modules}
    assert loaded & R_BRIDGES == set()


def test_two_runs_over_the_same_tables_write_identical_outputs(repeated_outputs):
    first, second = repeated_outputs
    assert first == second


def test_analysis_past_its_time_limit_fails_as_a_whole(tmp_path, singular_rows, write_per_query_table):
    write_per_query_table(tmp_path, "per_query.tsv", singular_rows)
    with pytest.raises(subprocess.TimeoutExpired):
        run_analysis(tmp_path, timeout=TOO_SHORT_SECONDS)


def test_analysis_past_its_time_limit_leaves_nothing_beside_the_tables(tmp_path, singular_rows, write_per_query_table):
    write_per_query_table(tmp_path, "per_query.tsv", singular_rows)
    with pytest.raises(subprocess.TimeoutExpired):
        run_analysis(tmp_path, timeout=TOO_SHORT_SECONDS)
    assert sorted(path.name for path in tmp_path.iterdir()) == ["per_query.tsv"]


def test_analysis_runs_over_a_directory_named_with_a_space_and_an_accent(
    tmp_path, singular_rows, write_per_query_table, read_analysis_outputs
):
    directory = tmp_path / "tables dir é"
    write_per_query_table(directory, "per_query.tsv", singular_rows)
    run_analysis(directory)
    fitted = {model: int(row["rows"]) for model, row in read_analysis_outputs(directory).models.items()}
    assert fitted == {"A": 1280, "B": 1024}
