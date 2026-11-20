"""The one formatter and the one reader of stage 2a's tab-separated tables."""

import csv
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import NamedTuple, get_args, get_type_hints

from pydantic import TypeAdapter, ValidationError


def format_tsv(header: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    return "\n".join("\t".join(str(field) for field in line) for line in (header, *rows)) + "\n"


def read_tsv[Row: NamedTuple](
    path: Path, row: type[Row], error: type[Exception], check: Callable[[Row], None] | None = None
) -> list[Row]:
    """The rows `format_tsv` wrote, each line validated into the typed `row`. The header must hold every field of the
    row (a table may carry more columns than the row reads). `format_tsv` writes None as "None", and some tables write
    an empty field for a missing number: both read as None where the field's type allows it. `check` raises ValueError
    for a row that is well formed but not acceptable. `error`, naming the path and the line, when the file is
    unreadable, the header lacks a field or a line does not validate; the cause is kept."""
    fields = row._fields
    allows_none = {name: type(None) in get_args(hint) for name, hint in get_type_hints(row).items()}
    adapter = TypeAdapter(row)
    try:
        with path.open(newline="", encoding="utf-8") as table:
            reader = csv.DictReader(table, delimiter="\t", quoting=csv.QUOTE_NONE, restkey="extra")
            if not set(fields) <= set(reader.fieldnames or ()):
                raise error(f"{path} does not start with a header holding {list(fields)}")
            rows = []
            for line in reader:
                try:
                    if None in line.values() or "extra" in line:
                        raise ValueError(f"{len(line)} fields, not {len(reader.fieldnames or ())}")
                    values = {
                        name: None if line[name] == "None" or (line[name] == "" and allows_none[name]) else line[name]
                        for name in fields
                    }
                    parsed = adapter.validate_python(values)
                    if check is not None:
                        check(parsed)
                    rows.append(parsed)
                except (ValueError, ValidationError) as cause:
                    raise error(f"line {reader.line_num} of {path} is unreadable ({cause})") from cause
    except (OSError, UnicodeDecodeError) as cause:
        raise error(f"{path} is unreadable ({cause})") from cause
    return rows
