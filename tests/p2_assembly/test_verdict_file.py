"""The verdict written from the records (.spec/p2-assembly-card.md, Behaviour 28 to 30a; write_verdict's documented
contract in the surface bundle).

write_verdict(directory, plan_path, stage_2a, ceiling_path, corpus) writes directory/VERDICT.md from the run
directory's rows and status, the frozen plan, stage 2a's output and the ceiling record, reading the run's records as
decision_run reads them: stage_2b.RunRecordError when the directory holds no run status, so no VERDICT.md is
written.

Every other input is in place, so the run's missing status is the only thing wrong: the frozen plan is the two-task
plan's file (build_stage_inputs), stage 2a's directory holds its six tables (verdict_stub.write_stage_2a_tables), its
per-operation rows of the plan's task operations (operation_rows.OPERATION_ROWS) and its per-document p95 rows
(stage_2a_tables.DOCUMENT_P95), each written with tsv.format_tsv, the ceiling record is written with
ceiling.write_record, and the corpus is the stage corpus. The run directory exists and is empty.
"""

from types import SimpleNamespace

import pytest
from verdict_stub import CEILING, VERDICT_TOKENS, build_documents, build_tables, write_stage_2a_tables

from p2_assembly.ceiling import write_record
from p2_assembly.operation_rows import OPERATION_ROWS, OperationRow
from p2_assembly.stage_2a_tables import DOCUMENT_P95, DocumentP95
from p2_assembly.stage_2b import RunRecordError
from p2_assembly.tsv import format_tsv
from p2_assembly.verdict import write_verdict


@pytest.fixture
def verdict_sources(tmp_path, build_stage_inputs, operation_row_grid):
    """An empty run directory beside a complete set of the verdict's other inputs: the two-task plan's file, stage 2a's
    output directory and the ceiling record."""
    stage = build_stage_inputs(0)
    run = tmp_path / "run"
    run.mkdir()
    stage_2a = tmp_path / "stage_2a"
    stage_2a.mkdir()
    write_stage_2a_tables(stage_2a, build_tables(VERDICT_TOKENS))
    rows = operation_row_grid.build_operation_rows(stage.plan, VERDICT_TOKENS)
    (stage_2a / OPERATION_ROWS).write_text(format_tsv(OperationRow._fields, rows), encoding="utf-8")
    (stage_2a / DOCUMENT_P95).write_text(format_tsv(DocumentP95._fields, build_documents(16001)), encoding="utf-8")
    ceiling_path = tmp_path / "ceiling.json"
    write_record(CEILING, ceiling_path)
    return SimpleNamespace(run=run, plan_path=stage.path, stage_2a=stage_2a, ceiling_path=ceiling_path)


def test_write_verdict_on_a_run_with_no_status_raises_run_record_error(verdict_sources, stage_corpus):
    sources = verdict_sources
    with pytest.raises(RunRecordError):
        write_verdict(sources.run, sources.plan_path, sources.stage_2a, sources.ceiling_path, stage_corpus)


def test_write_verdict_on_a_run_with_no_status_writes_no_verdict(verdict_sources, stage_corpus):
    sources = verdict_sources
    with pytest.raises(RunRecordError):
        write_verdict(sources.run, sources.plan_path, sources.stage_2a, sources.ceiling_path, stage_corpus)
    assert (sources.run / "VERDICT.md").exists() is False
