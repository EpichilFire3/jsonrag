"""Shared by the tests of the benchmark script: the script as a module, a query scope over small documents, and the report
over figures given by hand, with a reader of its tables.

scripts/ is not a package, so the script is loaded by its path. Nothing here measures a build or reads the corpus: a test
gives the report its figures by hand, or opens a scope over documents it wrote itself.

No test depends on a heading, column or number format of the report, so the reader returns every row of every table with
its header, and a test looks for the rows that name what it asks about.
"""

import importlib.util
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "scripts" / "benchmark.py"
GITHUB = "github_api.github.com.json"
STRIPE = "stripe_spec3.json"
# 15 minutes, 3 minutes, 250 ms, 1 s and 3 GB, a GB being 1024^3 bytes.
AT_EVERY_BUDGET = {"cold": 900.0, "warm": 180.0, "ranking": 0.25, "retrieve": 1.0, "peak": 3_221_225_472}
# Four queries each. Direct search's mean is 0.625 and every other figure's is 0.5.
SOC_RECALLS = {
    "direct": [1.0, 0.5, 0.0, 1.0],
    "base-hybrid": [1.0, 1.0, 0.0, 0.0],
    "base-dense": [1.0, 1.0, 0.0, 0.0],
    "small-hybrid": [1.0, 1.0, 0.0, 0.0],
    "small-dense": [1.0, 1.0, 0.0, 0.0],
    "bm25-default": [1.0, 1.0, 0.0, 0.0],
}


@pytest.fixture(scope="session")
def benchmark_script():
    """scripts/benchmark.py, loaded and not run."""
    spec = importlib.util.spec_from_file_location("benchmark_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    with pytest.MonkeyPatch.context() as patch:
        # A dataclass looks its module up by name while it is being defined.
        patch.setitem(sys.modules, spec.name, module)
        spec.loader.exec_module(module)
        yield module


@pytest.fixture
def open_documents(benchmark_script, tmp_path):
    """Open one scope over the documents given by file name, in the order given."""

    def open_all(documents):
        for name, document in documents.items():
            (tmp_path / name).write_text(json.dumps(document), encoding="utf-8")
        return benchmark_script.open_scope(tuple(documents), tmp_path)

    return open_all


@pytest.fixture
def measure(benchmark_script):
    """A document's figures: each at its budget, but for the ones given."""

    def build(document, **changes):
        figures = {**AT_EVERY_BUDGET, **changes}
        phases = (benchmark_script.Phase(name="graph", seconds=1.5),)
        return benchmark_script.Measured(
            document=document,
            operations=1272,
            cold=benchmark_script.Build(seconds=figures["cold"], phases=phases),
            warm=benchmark_script.Build(seconds=figures["warm"], phases=phases),
            ranking_queries=100,
            ranking_p95_seconds=figures["ranking"],
            retrieve_queries=100,
            retrieve_p95_seconds=figures["retrieve"],
            peak_bytes=figures["peak"],
            loaded=benchmark_script.Build(seconds=4.5, phases=phases),
            save_seconds=2.5,
            saved_bytes=250_000_000,
        )

    return build


@pytest.fixture
def count(benchmark_script):
    """A workload's counts, each ranking given as (pruned results, lists that hold one). W-SOC has its recalls too."""

    def build(workload, dense=(0, 0), hybrid=(0, 0)):
        counted = benchmark_script.Counted(workload=workload, queries=4)
        for ranking, (pruned_results, lists_with_one) in {"dense": dense, "hybrid": hybrid}.items():
            counted.pruned[ranking] = benchmark_script.Pruned(
                lists=100, results=900, pruned_results=pruned_results, lists_with_one=lists_with_one
            )
        if workload == "w-soc":
            counted.recalls.update(SOC_RECALLS)
        return counted

    return build


@pytest.fixture
def report_on(benchmark_script, measure, count, tmp_path):
    """Write the report on the results and counts given: by default both documents at their budgets, and the three
    workloads with nothing pruned."""

    def write(results=None, counted=None):
        return benchmark_script.write_report(
            results or [measure(GITHUB), measure(STRIPE)],
            counted or [count("w-soc"), count("w-guru"), count("w-big")],
            tmp_path,
            datetime(2026, 12, 1, 9, 30, tzinfo=UTC),
        )

    return write


def read_table_rows(report):
    """Every row of every markdown table in the report, as (header cells, cells)."""
    rows = []
    header = None
    for line in report.splitlines():
        if not line.startswith("|"):
            header = None
            continue
        cells = [cell.strip() for cell in line.strip()[1:-1].split("|")]
        if header is None:
            header = cells
        elif not set(line) <= set("|-: "):
            rows.append((header, cells))
    return rows


@pytest.fixture(name="read_table_rows", scope="session")
def read_table_rows_fixture():
    """read_table_rows, for tests."""
    return read_table_rows
