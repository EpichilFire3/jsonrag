"""Queries and gold labels from the built corpus (eval/corpus/README.md), every file named by its path relative
to the workload directory, as the corpus annotations name them."""

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Literal, NamedTuple

from pydantic import Field, ValidationError

from jsonrag.contracts import Frozen, Pointer

CORPUS = Path(__file__).parents[2] / "corpus" / "data"
Workload = Literal["w-rest", "w-soc", "w-big", "w-guru", "w-pm"]
Style = Literal["benchmark", "llm", "human"]


class CorpusNotBuiltError(FileNotFoundError):
    pass


class Operation(NamedTuple):
    """Identified by file as well as method and path: W-SOC repeats a method and path across the services of
    one domain."""

    file: str
    method: str
    path: str


class GoldOp(Frozen):
    method: str = Field(description="Upper case; REQUEST for a W-PM request, whose path is its gold key.")
    path: str
    files: tuple[str, ...] = Field(
        min_length=1,
        description="The files it may belong to: W-SOC labels method and path only, so some name two or three.",
    )
    equivalents: tuple[tuple[str, str], ...] = Field(
        default=(), description="(METHOD, path) of other operations that answer the query as well."
    )

    @property
    def operations(self) -> tuple[Operation, ...]:
        """Each operation whose retrieval retrieves this gold label: it or an equivalent, in any of its files."""
        return tuple(
            Operation(file, method, path)
            for file in self.files
            for method, path in ((self.method, self.path), *self.equivalents)
        )


class Query(Frozen):
    id: str
    workload: Workload
    doc: str = Field(description="As in queries.jsonl: a file, or for W-SOC a domain directory.")
    style: Style
    text: str
    gold: tuple[GoldOp, ...] = Field(min_length=1)
    gold_pointer: Pointer | None = Field(description="Into the file doc names.")
    author: str
    scope: tuple[str, ...] = Field(
        description="The files retrieval searches. A pooled condition replaces it with its own set; the gold "
        "files stay, so a hit from any other file still never counts."
    )
    quartile: int | None = Field(description="W-GURU's operation-count quartile of doc; null elsewhere.")
    kind: str | None = Field(default=None, description="query_meta.jsonl's kind; null where a workload has none.")


class _Row(Frozen):
    id: str


class _QueryRow(_Row):
    workload: Workload
    doc: str
    style: Style
    query: str
    gold_ops: tuple[tuple[str, str], ...]
    gold_pointer: Pointer | None


class _MetaRow(_Row):
    kind: str
    persona: str | None
    author: str | None = None


class _EquivRow(_Row):
    equiv: tuple[tuple[tuple[str, str], ...], ...]


class _ResolvedOp(Frozen):
    op: tuple[str, str]
    service_files: tuple[str, ...]


class _ResolvedRow(_Row):
    gold: tuple[_ResolvedOp, ...]


def _read_rows[R: _Row](path: Path, model: type[R], required: Iterable[str] = ()) -> dict[str, R]:
    """Every row of a corpus JSONL file, by id. A row that does not parse, or a required id with no row, fails
    naming the file and the row."""
    rows: dict[str, R] = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        try:
            row = model.model_validate_json(line)
        except ValidationError as error:
            raise ValueError(f"{path}, line {number}: not a valid row") from error
        rows[row.id] = row
    missing = [qid for qid in required if qid not in rows]
    if missing:
        raise ValueError(f"{path} has no row for {missing[0]} ({len(missing)} queries in all)")
    return rows


def load_queries(workload: Workload, root: Path = CORPUS) -> list[Query]:
    directory = root / workload
    if not (directory / "queries.jsonl").is_file():
        raise CorpusNotBuiltError(
            f"no {workload} queries under {root}: build the corpus with eval/corpus/fetch.py, build.py and verify.py"
        )
    rows = _read_rows(directory / "queries.jsonl", _QueryRow)
    with_meta = workload in ("w-guru", "w-big", "w-pm")
    meta = _read_rows(directory / "query_meta.jsonl", _MetaRow, rows) if with_meta else {}
    equiv = _read_rows(directory / "gold_equiv.jsonl", _EquivRow) if workload in ("w-guru", "w-big") else {}
    resolved = _read_rows(directory / "gold_ops_resolved.jsonl", _ResolvedRow, rows) if workload == "w-soc" else {}
    quartiles: dict[str, int] = {}
    if workload == "w-guru":
        sample = json.loads((directory / "sample.json").read_text(encoding="utf-8"))
        quartiles = {d["doc"]: d["quartile"] for d in (*sample["docs"], *sample["expansion_2026_11_11"]["docs"])}
    queries = []
    for qid, row in rows.items():
        if workload == "w-guru" and row.doc not in quartiles:
            raise ValueError(f"{directory / 'sample.json'} records no quartile for {row.doc}, which {qid} names")
        if workload == "w-soc":
            services = (directory / row.doc).glob("*/openapi.json")
            scope = tuple(sorted(service.relative_to(directory).as_posix() for service in services))
            if not scope:
                raise CorpusNotBuiltError(f"{qid}: no service files under {directory / row.doc}")
            gold = tuple(GoldOp(method=g.op[0], path=g.op[1], files=g.service_files) for g in resolved[qid].gold)
        else:
            scope = (row.doc,)
            alternatives = equiv[qid].equiv if qid in equiv else ((),) * len(row.gold_ops)
            gold = tuple(
                GoldOp(method=method, path=path, files=scope, equivalents=same)
                for (method, path), same in zip(row.gold_ops, alternatives, strict=True)
            )
        # query_meta.jsonl names an author only where a second author wrote some of a workload's queries (the
        # corpus README: Claude wrote every other llm and human query); the benchmark workloads have no
        # query_meta.jsonl, their queries being RestBench's and SOCBench-D's, two upstream author groups.
        author = (meta[qid].author or "claude") if with_meta else {"w-rest": "restbench", "w-soc": "socbench"}[workload]
        queries.append(
            Query(
                id=qid,
                workload=workload,
                doc=row.doc,
                style=row.style,
                text=row.query,
                gold=gold,
                gold_pointer=row.gold_pointer,
                author=author,
                scope=scope,
                quartile=quartiles.get(row.doc),
                kind=meta[qid].kind if with_meta else None,
            )
        )
    return queries
