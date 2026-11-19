"""The one formatter of stage 2a's tab-separated tables."""

from collections.abc import Sequence


def format_tsv(header: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    return "\n".join("\t".join(str(field) for field in line) for line in (header, *rows)) + "\n"
