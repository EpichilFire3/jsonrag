"""Reading back a stage 2b run's files (.spec/p2-assembly-card.md, Addendum 1 requirement 45: rerunning the same command
resumes a paused run from what it wrote).

A rerun reads run_status.json and measured_rows.jsonl from the run directory. A file it cannot read as the stage wrote
it, whether its text is not JSON or its JSON is not a run status or a measured row, is refused with an error of the
stage's own that names the file, not with the validation error of the schema underneath (fix wave 2 of #66, a ruling of
the orchestrator; the error's name is not yet in the surface, so the tests assert what it must not be and what it must
say).
"""

import re

import pytest
from pydantic import ValidationError
from stage_stub import ROWS_FILE, STATUS_FILE

from p2_assembly.stage_2b import RunRecordError, read_rows, read_status

MALFORMED_STATUSES = [
    pytest.param('{"state": "paused", "reason": ', id="json-cut-short"),
    pytest.param('{"state": "paused"}', id="status-missing-its-fields"),
    pytest.param("[]", id="json-array-not-a-status"),
]

MALFORMED_ROWS = [
    pytest.param("not json\n", id="line-not-json"),
    pytest.param('{"task": "t-1", "cell": "pretty"}\n', id="row-missing-its-fields"),
]


@pytest.mark.parametrize("text", MALFORMED_STATUSES)
def test_malformed_run_status_is_refused_naming_the_file(text, tmp_path):
    (tmp_path / STATUS_FILE).write_text(text, encoding="utf-8")
    with pytest.raises(Exception, match=re.escape(STATUS_FILE)) as refused:
        read_status(tmp_path)
    assert not isinstance(refused.value, ValidationError)


@pytest.mark.parametrize("text", MALFORMED_ROWS)
def test_malformed_measured_rows_are_refused_naming_the_file(text, tmp_path):
    (tmp_path / ROWS_FILE).write_text(text, encoding="utf-8")
    with pytest.raises(Exception, match=re.escape(ROWS_FILE)) as refused:
        read_rows(tmp_path)
    assert not isinstance(refused.value, ValidationError)


def test_measured_rows_that_are_not_utf_8_are_refused_naming_the_file(tmp_path):
    (tmp_path / ROWS_FILE).write_bytes(b'{"task": "\xff\xfe"}\n')
    with pytest.raises(RunRecordError, match=re.escape(ROWS_FILE)):
        read_rows(tmp_path)
