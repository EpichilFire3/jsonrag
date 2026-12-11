"""Run 1 of the final comparison: the fills of the tuning grid's texts, then one command that goes from the tuning sweep and
check 1 through the dry run and check 2 to the held-out run and the keycloak bonus, with no stop between a passed check and
the next step.

    uv run python -m jsonrag_eval.rerun_run embed-local RECORDS ROOT --cache DIR
    uv run python -m jsonrag_eval.rerun_run kaggle-upload RECORDS ROOT NAME --route open|odbl --cache DIR --work DIR
    uv run python -m jsonrag_eval.rerun_run kaggle-download RECORDS ROOT NAME --route open|odbl --cache DIR --work DIR
    uv run python -m jsonrag_eval.rerun_run tune RECORDS ROOT OUTPUT --cache DIR
    uv run python -m jsonrag_eval.rerun_run sweep-held-out RECORDS ROOT TUNE OUTPUT --cache DIR
    uv run python -m jsonrag_eval.rerun_run run RECORDS ROOT TUNE OUTPUT --cache DIR --cost-log FILE --judge-provider P \\
        --run-zero-rows ROWS --run-zero-choices CHOICES

The fills come first and need no tuning: they embed every text the grid can ask for (each standard pipeline's pieces, the
standard default's chunks and the product's views with the rest-of-document unit), each data class where it may go: open
data and FHIR (under the ODbL notice) to a Kaggle GPU, the other restricted workloads on this machine. Tuning then only
scores, on this machine: `tune` and a `run` that has to tune stop before embedding anything, naming the fill, when the
cache lacks a text the tuning needs.

`tune` writes the tuning rows, both choices (`choices.json` for standard tuned, `product-choices.json` for jsonrag tuned),
`check-1.json`, `recall.json` and `table.md` into OUTPUT; it makes no paid call. `sweep-held-out` writes the held-out rows
of the four retrieved columns' settings at every ranking and their recall.

`run` tunes into TUNE unless TUNE already holds `check-1.json`, and stops before any paid call when check 1 failed. It draws
the dry run (tuning questions numbering 20% of the main sample over five formats, stratified by kind, seeded, FHIR patients
within the size limit), drops every question whose answer key contradicts its wording and logs it, answers it in seven
columns with both models, and writes `check-2.json`; a failed check stops before the next paid call. It then draws the
held-out sample, drops and logs the same way, carries over run 0's reusable rows graded again, and answers the rest. The
keycloak bonus follows while the USD 6.00 cap leaves money, and `bonus.json` says how many ran and why it stopped. Every
stage resumes from its stored rows under the same cap. `--stub` runs a scripted model at no spend.
"""

import argparse
import random
import re
import sys
import tempfile
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from statistics import fmean
from typing import Literal

from jsonrag.contracts import Frozen
from jsonrag.embedding_cache import FileEmbeddingCache, make_cache_key
from jsonrag.local_embedder import LocalEmbedder, default_embedder
from jsonrag.protocols import Embedder
from jsonrag_eval.fhir_transfer import StubEmbedder
from jsonrag_eval.question_gold import FieldGold, UnitGold
from jsonrag_eval.question_sets import Format, Kind, QuestionRecords, SplitQuestion, measured_kinds
from jsonrag_eval.report_tables import judge_rate
from jsonrag_eval.rerun_columns import COLUMNS, Columns
from jsonrag_eval.rerun_product import SHIPPED_SETTING
from jsonrag_eval.rerun_sweep import (
    STANDARD_DEFAULT,
    Check,
    ProductChoices,
    check_one,
    choose_product,
    chosen_rows,
    figure,
    judge_figures,
    recall,
    tune_rows,
    write_tables,
)
from jsonrag_eval.runs import RunEnd, build_manifest, write_manifest
from jsonrag_eval.slice_reply import script_grade
from jsonrag_eval.slice_run import (
    ANSWERING,
    BONUS_WINDOW,
    DEEPSEEK,
    FORMATS,
    RUN_ZERO_FORMATS,
    WHOLE_DOCUMENT,
    Draw,
    Guard,
    Row,
    Slice,
    draw,
    draw_sample,
    main_quota,
    over_limit,
    read_stored,
    real_clients,
    stub_clients,
)
from jsonrag_eval.spend import CostLog
from jsonrag_eval.sweep import STANDARD_PIPELINES, Sweeper
from jsonrag_eval.sweep import Row as SweepRow
from jsonrag_eval.sweep_choice import Choices, choose
from jsonrag_eval.sweep_chunkers import Chunker
from jsonrag_eval.sweep_embedding import embed_restricted, kaggle_filler, kaggle_route, odbl_filler
from jsonrag_eval.sweep_run import (
    Classes,
    make_sweeper,
    read_records,
    record_manifest,
    recording_label,
    recording_permit,
    write_rows,
)
from jsonrag_eval.sweep_rungs import RungUnavailable, shared_cache
from jsonrag_eval.sweep_scoring import score_context

CAP_USD = 6.00
FILLS = {
    "open": "kaggle-upload and kaggle-download --route open",
    "odbl": "kaggle-upload and kaggle-download --route odbl",
    "restricted": "embed-local",
}
CACHE_READ_PART = 2048  # keys looked up at once: a lookup reads the shards its hits sit in
DRY_SHARE = 0.20
DRY_FORMATS: tuple[Format, ...] = ("openapi-small", "openapi-large", "crd", "cyclonedx", "fhir")
CHECK_TWO_NEEDED = 3
KEYCLOAK = "cyclonedx/cdx_keycloak.json"
BONUS_MOST = 17
REUSED_ARMS = ("jq-agent", "whole-document")
REUSED_NOTE = "carried over from run 0, graded again"
# The questions that name one field by its dotted path, as "the field 'a.b.items.kind'" or "the field items.kind".
_NAMED_FIELD = re.compile(r"the field '?([A-Za-z_$][\w$-]*(?:\.[A-Za-z_$][\w$-]*)+)")


class KeyFix(Frozen):
    """A question taken out before any paid call answers it, and why: the same for every column."""

    question: str
    action: Literal["dropped"]
    reason: str


class PaidRun(Frozen):
    """The `run` command's parsed arguments."""

    root: Path
    cache: Path
    tune: Path
    output: Path
    cost_log: Path
    judge_provider: str
    cap: float
    run_zero_rows: Path
    is_stub: bool
    is_scratch: bool


class KaggleFill(Frozen):
    route: Literal["open", "odbl"]
    name: str
    work: Path
    is_upload: bool


class Fill(Frozen):
    """A fill command's parsed arguments: the Kaggle ones, or none for the fill that embeds here."""

    cache: Path
    kaggle: KaggleFill | None


class Bonus(Frozen):
    ran: int
    of: int
    stopped: str


class BonusGuard(Guard):
    """The bonus runs until its next call would pass the cap, so no projection of the questions left stops it early."""

    def before_row(self, rows_left: int, stored: Sequence[Row]) -> None:
        return None


def contradiction(question: SplitQuestion) -> str | None:
    """Why the question's answer key contradicts its wording, or None: it names a field by its dotted path and no gold
    place lies at that field (the key points at `.../items` while the question names `items.kind`)."""
    named = _NAMED_FIELD.search(question.text)
    if named is None or not isinstance(question.gold, UnitGold | FieldGold):
        return None
    field = named.group(1).rsplit(".", 1)[1]
    if any(place.pointer.rsplit("/", 1)[-1] == field for place in question.gold.places):
        return None
    pointers = ", ".join(place.pointer for place in question.gold.places)
    return f"the question names '{named.group(1)}' and the key points at {pointers}, which is not that field"


def fix_keys(questions: Iterable[SplitQuestion]) -> tuple[list[SplitQuestion], list[KeyFix]]:
    kept: list[SplitQuestion] = []
    fixes: list[KeyFix] = []
    for question in questions:
        reason = contradiction(question)
        if reason is None:
            kept.append(question)
        else:
            fixes.append(KeyFix(question=question.id, action="dropped", reason=reason))
    return kept, fixes


def spread(total: int, keys: Sequence[str], seed: str) -> dict[str, int]:
    """`total` shared as evenly as it goes over `keys`, the remainder to keys in a seeded order."""
    order = list(keys)
    random.Random(seed).shuffle(order)
    return {key: total // len(order) + (index < total % len(order)) for index, key in enumerate(order)}


def dry_draw(records: QuestionRecords, sample_size: int, root: Path) -> Draw:
    """Tuning questions numbering 20% of the main sample over the five formats with tuning questions, by kind; a FHIR
    question on a patient document over the sample's size limit is left out, and `left_out` counts those documents."""
    per_format = spread(round(DRY_SHARE * sample_size), DRY_FORMATS, f"{records.seed}:dry")

    def quota(fmt: Format) -> dict[Kind, int]:
        kinds = measured_kinds(fmt)
        shares = spread(per_format[fmt], kinds, f"{records.seed}:{fmt}:dry-kinds")
        return {kind: shares[kind] for kind in kinds}

    too_big = over_limit(records.questions, "tuning", root)
    chosen = draw(records, "tuning", quota, DRY_FORMATS, lambda q: q.document not in too_big)
    return chosen.model_copy(update={"left_out": len(too_big)})


def check_two(rows: Sequence[Row]) -> Check:
    """Per dry format, jsonrag tuned's or tuned with tools' judge right rate, whichever is higher, against standard tuned's."""

    def rate(fmt: Format, arm: str) -> float | None:
        return judge_rate([r for r in rows if r.format == fmt and r.arm == arm])

    figures = []
    for fmt in DRY_FORMATS:
        ours = [each for arm in ("jsonrag-tuned", "jsonrag-tuned-tools") if (each := rate(fmt, arm)) is not None]
        figures.append(figure(fmt, max(ours) if ours else None, rate(fmt, "standard-tuned")))
    return judge_figures("check 2", figures, CHECK_TWO_NEEDED)


def carried_rows(run_zero: Iterable[Row], questions: Iterable[SplitQuestion], unchanged: set[Format]) -> list[Row]:
    """Run 0's rows that nothing changed under, for the sample's questions: the jq agent's and the whole document's, and
    standard tuned's where the format's choice is the same, each graded again by the script grade. A row that ended with no
    reply (the provider refused a tool call it could not parse) is not carried: it is answered again."""
    by_id = {q.id: q for q in questions}
    carried = []
    for row in run_zero:
        question = by_id.get(row.question)
        if question is None:
            continue
        if row.arm in REUSED_ARMS:
            arm = row.arm
        elif row.arm == "standard" and row.format in unchanged:
            arm = "standard-tuned"
        else:
            continue
        if row.outcome in ("right", "wrong") and not row.reply:
            continue
        update: dict[str, object] = {"arm": arm, "note": REUSED_NOTE}
        if row.reply is not None and row.script_grade is not None:
            graded = script_grade(question.gold, row.reply)
            update |= {"script_grade": graded, "outcome": graded}
        carried.append(row.model_copy(update=update))
    return carried


def unchanged_formats(run_zero: Choices, run_one: Choices) -> set[Format]:
    before = {c.format: c.setting for c in run_zero.choices}
    return {c.format for c in run_one.choices if before.get(c.format) == c.setting}


def bonus_questions(questions: Iterable[SplitQuestion], seed: int) -> list[SplitQuestion]:
    """The sample's keycloak questions, at most 17, in a seeded order."""
    found = sorted((q for q in questions if q.document == KEYCLOAK), key=lambda q: q.id)[:BONUS_MOST]
    random.Random(f"{seed}:bonus").shuffle(found)
    return found


def write_json(path: Path, model: Frozen | Sequence[Frozen]) -> None:
    text = (
        model.model_dump_json(indent=1)
        if isinstance(model, Frozen)
        else "[" + ",\n".join(each.model_dump_json() for each in model) + "]"
    )
    path.write_text(text + "\n", encoding="utf-8")


def read_tune(directory: Path) -> tuple[Choices, ProductChoices, Check]:
    return (
        Choices.model_validate_json((directory / "choices.json").read_text(encoding="utf-8")),
        ProductChoices.model_validate_json((directory / "product-choices.json").read_text(encoding="utf-8")),
        Check.model_validate_json((directory / "check-1.json").read_text(encoding="utf-8")),
    )


def require_fills(sweeper: Sweeper, records: QuestionRecords, embedder: Embedder, cache: Path) -> None:
    """Stops a tuning that would embed on this machine a text the cache lacks: a missing open or FHIR text is a Kaggle
    fill's, and a restricted one is `embed-local`'s, so tuning only scores. Only the questions `tune` scores count: those
    with retrieval gold, which FHIR's lack."""
    questions = [
        q
        for q in records.questions
        if q.split == "tuning" and q.format in FORMATS and score_context(q.gold, []) is not None
    ]
    vectors = shared_cache(cache)
    lacking: list[str] = []
    for route, texts in run_texts(sweeper, questions).items():
        keys = [make_cache_key(embedder, "document", text) for text in texts]
        missing = sum(
            hit is None
            for start in range(0, len(keys), CACHE_READ_PART)
            for hit in vectors.get(keys[start : start + CACHE_READ_PART])
        )
        if missing:
            lacking.append(f"{missing} {route} texts (run {FILLS[route]})")
    if lacking:
        raise SystemExit(f"the cache lacks texts the tuning needs, and nothing was embedded here: {'; '.join(lacking)}")


def tune(sweeper: Sweeper, records: QuestionRecords, output: Path) -> Check:
    output.mkdir(parents=True, exist_ok=True)
    if (output / "rows.jsonl").exists():
        raise FileExistsError(f"{output} already holds a tuning")
    questions = [q for q in records.questions if q.split == "tuning" and q.format in FORMATS]
    rows = list(tune_rows(sweeper, questions))
    write_rows(output / "rows.jsonl", rows)
    return decide(rows, output)


def decide(rows: Sequence[SweepRow], output: Path) -> Check:
    """Both choices, check 1, recall and the table from the tuning rows."""
    standard, product = choose(rows), choose_product(rows)
    check = check_one(standard, product)
    write_json(output / "choices.json", standard)
    write_json(output / "product-choices.json", product)
    write_json(output / "check-1.json", check)
    write_json(output / "recall.json", recall(rows, standard, product))
    (output / "table.md").write_text(write_tables(rows, standard, product), encoding="utf-8")
    return check


def run_texts(sweeper: Sweeper, questions: Iterable[SplitQuestion]) -> dict[str, list[str]]:
    """Every text the tuning grid can ask the embedder for, by where it may be embedded: each scope's standard default
    chunks, every standard pipeline cell's pieces, and the product's views with the rest-of-document unit (a lexical build
    embeds nothing; its views are what any ranking embeds, and the setting without the rest unit uses a subset). No
    choice is needed: the grid is embedded whole, before any scoring. A FHIR patient over FHIR_LIMIT_BYTES is never drawn,
    so its texts are left out."""
    cuts: list[tuple[Chunker, int]] = sorted(
        {(each.chunker, each.size) for each in (STANDARD_DEFAULT, *STANDARD_PIPELINES)}
    )
    found: dict[str, dict[str, None]] = {"open": {}, "odbl": {}, "restricted": {}}
    seen: set[tuple[str, ...]] = set()
    lexical = SHIPPED_SETTING.model_copy(update={"ranking": "lexical", "fusion_weight": None})
    questions = list(questions)
    too_big = over_limit(questions, "tuning", sweeper.root) | over_limit(questions, "held_out", sweeper.root)
    for question in questions:
        if question.document in too_big:
            continue
        scope = sweeper.scope_of(question)
        if scope in seen:
            continue
        seen.add(scope)
        documents = sweeper.documents(scope)
        texts = [t for chunker, size in cuts for t in sweeper.pool(documents, chunker, size).view_texts()]
        try:
            # The product has no accessor for its view texts; the recipe pipeline reads them the same way.
            texts += [t for views in sweeper.open_product(documents, lexical)._index.views for t in views]
        except RungUnavailable:
            pass
        found[kaggle_route(question.document)].update(dict.fromkeys(texts))
    return {route: list(texts) for route, texts in found.items()}


def check_one_of(arguments: PaidRun, records: QuestionRecords, sweeper: Sweeper, embedder: Embedder) -> Check:
    """Check 1 as TUNE already holds it, or from tuning into TUNE now: scored on this machine from the filled cache."""
    if (arguments.tune / "check-1.json").exists():
        return read_tune(arguments.tune)[2]
    if not arguments.is_stub:  # the stub embeds nothing and caches nothing
        require_fills(sweeper, records, embedder, arguments.cache)
    return tune(sweeper, records, arguments.tune)


def paid_run(arguments: PaidRun, records: QuestionRecords, run_zero_choices: Choices) -> None:
    repo = Path.cwd()
    permit = recording_permit(arguments.is_scratch, repo, arguments.output)
    directory = arguments.output / recording_label(permit)
    embedder: Embedder = StubEmbedder() if arguments.is_stub else default_embedder()
    sweeper = Sweeper(arguments.root, Classes(Path(tempfile.mkdtemp())), embedder, arguments.cache)
    first = check_one_of(arguments, records, sweeper, embedder)
    if not first.passed:
        raise SystemExit(f"check 1 failed, so no paid call is made: {first.model_dump_json()}")
    standard, product, _ = read_tune(arguments.tune)
    log = CostLog(arguments.cost_log, arguments.cap)
    if arguments.is_stub:
        clients, judge = stub_clients(log)
        credit: Callable[[], float] = lambda: 0.0
    else:
        clients, judge, credit = real_clients(log, arguments.judge_provider)
    before = credit()
    sample = draw_sample(records, arguments.root)
    by_id = {q.id: q for q in records.questions}
    status = "complete"
    with tempfile.TemporaryDirectory() as scratch:
        columns = Columns(sweeper, standard, product, arguments.root, Path(scratch))

        def stage(name: str, chosen: Draw) -> tuple[Path, list[SplitQuestion]]:
            place = directory / name
            place.mkdir(parents=True, exist_ok=True)
            write_json(place / "draw.json", chosen)
            kept, fixes = fix_keys(by_id[i] for i in chosen.ids)
            write_json(place / "key-fixes.json", fixes)
            return place, kept

        dry_place, dry = stage("dry-run", dry_draw(records, len(sample.ids), arguments.root))
        result = Slice(columns, clients, judge, Guard(log, arguments.cap), dry_place).run(dry, COLUMNS, ANSWERING)
        dry_rows = read_stored(dry_place / "rows.jsonl")
        if result.status == "paused":
            status = f"dry run paused: {result.reason}"
        else:
            second = check_two(dry_rows)
            write_json(directory / "check-2.json", second)
            if not second.passed:
                status = f"check 2 failed, so no held-out paid call is made: {second.model_dump_json()}"
        if status == "complete":
            held_place, held = stage("held-out", sample)
            stored = {(r.question, r.arm, r.model) for r in read_stored(held_place / "rows.jsonl")}
            run_zero = read_stored(arguments.run_zero_rows)
            carried = carried_rows(run_zero, held, unchanged_formats(run_zero_choices, standard))
            with (held_place / "rows.jsonl").open("a", encoding="utf-8") as file:
                for row in carried:
                    if (row.question, row.arm, row.model) not in stored:
                        file.write(row.model_dump_json() + "\n")
            seeded = fmean(r.cost + r.judge_cost for r in dry_rows) if dry_rows else None
            guard = Guard(log, arguments.cap, seeded)
            result = Slice(columns, clients, judge, guard, held_place).run(held, COLUMNS, ANSWERING)
            if result.status == "paused":
                status = f"held-out run paused: {result.reason}"
        if status == "complete":
            bonus_place = directory / "bonus"
            ordered = bonus_questions(held, records.seed)
            slicer = Slice(columns, clients, judge, BonusGuard(log, arguments.cap), bonus_place, BONUS_WINDOW)
            result = slicer.run(ordered, WHOLE_DOCUMENT, (DEEPSEEK,))
            stopped = result.reason if result.status == "paused" else "every keycloak question in the sample ran"
            write_json(bonus_place / "bonus.json", Bonus(ran=result.rows, of=len(ordered), stopped=stopped))
    if permit is not None:
        end = RunEnd(
            config=" ".join(sys.argv),
            model_revisions={},
            cost_usd=log.total,
            credit_before=before,
            credit_after=credit(),
            diagnostics=(),
            tables={},
            stopped=status != "complete",
        )
        write_manifest(directory, build_manifest(repo, end, permit))
    print(status)


def fill(request: Fill, records: QuestionRecords, embedder: Embedder, sweeper: Sweeper) -> None:
    texts = run_texts(sweeper, [q for q in records.questions if q.format in FORMATS])
    kaggle = request.kaggle
    if kaggle is None:
        print(
            embed_restricted(embedder, FileEmbeddingCache(request.cache), texts["restricted"]),
            "restricted texts embedded here",
        )
        return
    assert isinstance(embedder, LocalEmbedder)
    if kaggle.route == "odbl":
        filler = odbl_filler(embedder, kaggle.name, kaggle.work)
    else:
        filler = kaggle_filler(embedder, "open", kaggle.name, kaggle.work)
    if kaggle.is_upload:
        filler.upload(texts[kaggle.route], "document")
    else:
        print("lowest cosine", filler.download(FileEmbeddingCache(request.cache), texts[kaggle.route], "document"))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m jsonrag_eval.rerun_run")
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name: str, *positional: str) -> argparse.ArgumentParser:
        each = commands.add_parser(name)
        each.add_argument("records", type=Path, help="the question records")
        each.add_argument("root", type=Path, help="the directory the documents are named from")
        for argument in positional:
            each.add_argument(argument, type=str if argument == "name" else Path)
        each.add_argument("--cache", type=Path, required=True, help="the shared embedding cache")
        each.add_argument("--scratch", action="store_true", help="run from any tree, labelled scratch")
        return each

    command("tune", "output")
    command("sweep-held-out", "tune", "output")
    command("embed-local")
    for name in ("kaggle-upload", "kaggle-download"):
        each = command(name, "name")
        each.add_argument("--work", type=Path, required=True)
        each.add_argument("--route", choices=("open", "odbl"), required=True)
    paid = command("run", "tune", "output")
    paid.add_argument("--cost-log", type=Path, required=True, help="run 1's own cost log")
    paid.add_argument("--judge-provider", required=True, help="the one provider Qwen3.7 Flash is pinned to")
    paid.add_argument("--cap", type=float, default=CAP_USD)
    paid.add_argument("--run-zero-rows", type=Path, required=True, help="run 0's held-out rows.jsonl")
    paid.add_argument("--run-zero-choices", type=Path, required=True, help="run 0's choices.json")
    paid.add_argument("--stub", action="store_true", help="a scripted model at no spend; no key is read")
    arguments = parser.parse_args(argv)
    records = read_records(arguments.records)
    repo = Path.cwd()
    if arguments.command == "run":
        request = PaidRun(
            root=arguments.root,
            cache=arguments.cache,
            tune=arguments.tune,
            output=arguments.output,
            cost_log=arguments.cost_log,
            judge_provider=arguments.judge_provider,
            cap=arguments.cap,
            run_zero_rows=arguments.run_zero_rows,
            is_stub=arguments.stub,
            is_scratch=arguments.scratch,
        )
        paid_run(request, records, Choices.model_validate_json(arguments.run_zero_choices.read_text()))
        return
    embedder: Embedder = default_embedder()
    sweeper = make_sweeper(arguments, embedder)
    if arguments.command == "tune":
        require_fills(sweeper, records, embedder, arguments.cache)
        permit = recording_permit(arguments.scratch, repo, arguments.output)
        print(tune(sweeper, records, arguments.output).model_dump_json())
        record_manifest(repo, arguments.output, permit, sys.argv, {})
    elif arguments.command == "sweep-held-out":
        standard, product, _ = read_tune(arguments.tune)
        permit = recording_permit(arguments.scratch, repo, arguments.output)
        directory = arguments.output / recording_label(permit)
        directory.mkdir(parents=True)
        questions = [q for q in records.questions if q.split == "held_out" and q.format in FORMATS]
        rows = list(chosen_rows(sweeper, questions, standard, product))
        write_rows(directory / "rows.jsonl", rows)
        run_zero = frozenset(draw(records, "held_out", main_quota, RUN_ZERO_FORMATS).ids)
        write_json(directory / "recall.json", recall(rows, standard, product, run_zero))
        record_manifest(repo, directory, permit, sys.argv, {})
        print(directory)
    else:
        is_kaggle = arguments.command != "embed-local"
        kaggle = (
            KaggleFill(
                route=arguments.route,
                name=arguments.name,
                work=arguments.work,
                is_upload=arguments.command == "kaggle-upload",
            )
            if is_kaggle
            else None
        )
        fill(Fill(cache=arguments.cache, kaggle=kaggle), records, embedder, sweeper)


if __name__ == "__main__":
    main()
