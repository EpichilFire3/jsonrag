"""A per-query table whose schema_version differs from the code's PerQueryRow version is refused when
the analysis reads it, with both versions named, before its columns are looked at, and the refusal
writes nothing beside it (.spec/p1-retrieval-build.md, requirement 14; .spec/p1-harness-core.md,
requirement 11: another major, or any part while at 0.x; orchestrator ruling R14: version before
columns). A table whose hit_at_10 is not one of the bool's written forms is refused too. A refused
run raises CalledProcessError carrying R's stderr, which is where the versions are named."""

import subprocess

import pytest

from p1_retrieval.analysis import run_analysis
from p1_retrieval.contracts import PerQueryRow


def rows_at_version(rows, version):
    return [{**row, "schema_version": version} for row in rows]


def test_table_at_another_schema_version_is_refused_naming_both(
    version_change, tmp_path, singular_rows, write_per_query_table, read_version, move_version_part
):
    code_version = read_version(PerQueryRow)
    table_version = move_version_part(code_version, *version_change)
    write_per_query_table(tmp_path, "per_query.tsv", rows_at_version(singular_rows, table_version))
    with pytest.raises(subprocess.CalledProcessError) as refusal:
        run_analysis(tmp_path)
    stderr = str(refusal.value.stderr)
    assert table_version in stderr
    assert code_version in stderr


def test_table_at_another_schema_version_with_a_renamed_column_is_refused_for_its_version(
    tmp_path, singular_rows, write_per_query_table, read_version, move_version_part
):
    code_version = read_version(PerQueryRow)
    table_version = move_version_part(code_version, 1, 1)
    table = write_per_query_table(tmp_path, "per_query.tsv", rows_at_version(singular_rows, table_version))
    table.write_text(table.read_text(encoding="utf-8").replace("hit_at_10", "hit_at_ten", 1), encoding="utf-8")
    with pytest.raises(subprocess.CalledProcessError) as refusal:
        run_analysis(tmp_path)
    stderr = str(refusal.value.stderr)
    assert table_version in stderr
    assert code_version in stderr


def test_table_with_a_hit_at_10_outside_the_bool_forms_is_refused(tmp_path, singular_rows, write_per_query_table):
    # PerQueryRow.hit_at_10 is a bool; "yes" is none of its written forms.
    rows = [*singular_rows[:-1], {**singular_rows[-1], "hit_at_10": "yes"}]
    write_per_query_table(tmp_path, "per_query.tsv", rows)
    with pytest.raises(subprocess.CalledProcessError):
        run_analysis(tmp_path)


def test_refused_table_leaves_no_outputs_beside_it(
    tmp_path, singular_rows, write_per_query_table, read_version, move_version_part
):
    table_version = move_version_part(read_version(PerQueryRow), 1, 1)
    write_per_query_table(tmp_path, "per_query.tsv", rows_at_version(singular_rows, table_version))
    with pytest.raises(subprocess.CalledProcessError):
        run_analysis(tmp_path)
    assert sorted(path.name for path in tmp_path.iterdir()) == ["per_query.tsv"]
