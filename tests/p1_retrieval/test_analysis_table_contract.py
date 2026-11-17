"""A per-query table whose schema_version differs from the code's PerQueryRow version is refused when
the analysis reads it, with both versions named, before its columns are looked at, and the refusal
writes nothing beside it (.spec/p1-retrieval-build.md, requirement 14; .spec/p1-harness-core.md,
requirement 11: another major, or any part while at 0.x; orchestrator ruling R14: version before
columns). A table whose hit_at_10 is not one of the bool's written forms is refused too. A refused
run raises CalledProcessError carrying R's stderr, which is where the versions are named.

Since R26 (ticket #31) PerQueryRow is at 1.0.0, so the refused versions are the 1.0 rule's: another
major, or any 0.x version (tests/contracts/test_schema_versions.py holds the same cases for the frozen
tier)."""

import subprocess

import pytest

from p1_retrieval.analysis import run_analysis
from p1_retrieval.contracts import PerQueryRow

CODE_VERSION = "1.0.0"
MAJOR_NEWER = "2.0.0"

REFUSED_VERSIONS = [
    pytest.param(MAJOR_NEWER, id="major-newer"),
    pytest.param("0.1.0", id="the-0x-version-before-the-freeze"),
    pytest.param("0.9.0", id="any-0x-minor"),
    pytest.param("0.0.0", id="0.0.0"),
]


def rows_at_version(rows, version):
    return [{**row, "schema_version": version} for row in rows]


def test_per_query_row_is_frozen_at_version_1_0(read_version):
    assert read_version(PerQueryRow) == CODE_VERSION


@pytest.mark.parametrize("refused_version", REFUSED_VERSIONS)
def test_table_at_another_major_or_at_0x_is_refused_naming_both(
    refused_version, tmp_path, singular_rows, write_per_query_table
):
    write_per_query_table(tmp_path, "per_query.tsv", rows_at_version(singular_rows, refused_version))
    with pytest.raises(subprocess.CalledProcessError) as refusal:
        run_analysis(tmp_path)
    stderr = str(refusal.value.stderr)
    assert refused_version in stderr
    assert CODE_VERSION in stderr


def test_table_at_another_schema_version_with_a_renamed_column_is_refused_for_its_version(
    tmp_path, singular_rows, write_per_query_table
):
    code_version = CODE_VERSION
    table_version = MAJOR_NEWER
    table = write_per_query_table(tmp_path, "per_query.tsv", rows_at_version(singular_rows, table_version))
    table.write_text(table.read_text(encoding="utf-8").replace("hit_at_10", "hit_at_ten", 1), encoding="utf-8")
    with pytest.raises(subprocess.CalledProcessError) as refusal:
        run_analysis(tmp_path)
    stderr = str(refusal.value.stderr)
    assert table_version in stderr
    assert code_version in stderr


ANALYSIS_OUTPUTS = {
    "analysis_effects.tsv",
    "analysis_pairs.tsv",
    "analysis_simple_effects.tsv",
    "analysis_models.tsv",
    "analysis_run.tsv",
}


def test_table_at_a_newer_minor_of_the_same_major_is_analysed(tmp_path, singular_rows, write_per_query_table):
    write_per_query_table(tmp_path, "per_query.tsv", rows_at_version(singular_rows, "1.1.0"))
    run_analysis(tmp_path)
    written = {path.name for path in tmp_path.iterdir()}
    assert ANALYSIS_OUTPUTS - written == set()


def test_table_with_a_hit_at_10_outside_the_bool_forms_is_refused(tmp_path, singular_rows, write_per_query_table):
    # PerQueryRow.hit_at_10 is a bool; "yes" is none of its written forms.
    rows = [*singular_rows[:-1], {**singular_rows[-1], "hit_at_10": "yes"}]
    write_per_query_table(tmp_path, "per_query.tsv", rows)
    with pytest.raises(subprocess.CalledProcessError):
        run_analysis(tmp_path)


def test_refused_table_leaves_no_outputs_beside_it(tmp_path, singular_rows, write_per_query_table):
    write_per_query_table(tmp_path, "per_query.tsv", rows_at_version(singular_rows, MAJOR_NEWER))
    with pytest.raises(subprocess.CalledProcessError):
        run_analysis(tmp_path)
    assert sorted(path.name for path in tmp_path.iterdir()) == ["per_query.tsv"]
