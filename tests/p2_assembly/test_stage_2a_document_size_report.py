"""Stage 2a's per-document size report (.spec/p2-assembly-card.md, Addendum 9 Behaviour 84, with requirements 31, 77, 79
and 84a for its terms; ticket #84 criteria 1 to 3).

The report is judged on pretty and gives, for each W-BIG document under deref-control and inline-stub: the operation
count; the share of the document's operations whose pretty render is sendable (at most 131,072 o200k_base tokens) and
the share whose pretty render is over the line, both over every operation of the document, over-cap and
library-failure operations included; the over-cap and library-failure counts; and the median, p95 and maximum pretty
o200k_base tokens over every render that has a size, renders over the line included, over-cap renders counted and not
included. Measurements.document_rows() gives it as DocumentP95 rows, Measurements.document_table() writes it and
stage_2a_tables.read_document_p95 reads the written table back. The row order is not specified, so rows are found by
(document, policy).

The hand documents are built through the real OpenAPI adapter. Long texts are words of "hello", one o200k_base token
each (tests/p2_assembly/test_budgeted_pass_bound.py and test_stage_2a_over_the_line.py rely on the same), held in an
`x-notes` key of a string schema, so the pretty render of an operation that inlines one counts its words plus some
dozens of tokens of structure.

sizes.json, measured for W-BIG, has five operations:
- listTiers references Tier0 of the fan-out of tests/p2_assembly/test_stage_2a_excluded_renders.py: each of Tier0 to
  Tier21 references the next tier twice, so deref-control passes the node cap, while inline-stub marks every revisit
  $seen and stays small (well under 20,000 tokens).
- getManifest references Manifest, which has a property named $ref: a deref-control library failure
  (tests/p2_assembly/test_deref_control_library_failures.py); inline-stub renders it small.
- getSmall references Small, one property: a few dozen tokens under both policies.
- getMedium references Medium, 20,000 words: pretty in [20,000, 20,500], sendable.
- getHuge references Huge, 140,000 words: pretty in [140,000, 141,000], over the line.
By hand: under deref-control 5 operations, 1 over the cap, 1 library failure, a sendable share of 2/5 = 0.4 (getSmall,
getMedium) and an over-the-line share of 1/5 = 0.2 (getHuge); the statistics are over getSmall, getMedium and getHuge,
so the median is getMedium's count and the maximum getHuge's. Under inline-stub 5 operations, none over the cap or
failed, sendable 4/5 = 0.8, over the line 0.2; the statistics are over five renders of which three are small, so the
median is the third smallest, a small render (under 20,000), and the maximum getHuge's. An over-cap or failed render
entered as 0 would move the
deref-control median to about 10,000, entered as a large value to about 80,000; leaving getHuge out would move the
maximum to about 20,000. The spec does not define the median of an even count, so every case asserted on a median has
an odd count of sized renders. The p95 method is not stated, so p95 is asserted only between the median render and the
largest render, which holds under every method.

pets.json (one small operation, listPets) and manifest.json (getManifest alone) are also measured for W-BIG: one sized
render, whose count is every statistic, and, under deref-control, no sized render at all, whose statistics are None
(DocumentP95's `float | None`). guru-pets.json is measured for W-GURU and has no row.

The model tokenizers are the external boundary: Measurements gets the shared FixedModelCounter (model_counter).

The run: stage 2a over a hand-written corpus (tests/p2_assembly/conftest.py, hand_stage_2a) of one W-BIG document,
big-sizes.json: getHuge as above and listPets padded with 300 words of hello, so neither stops the run on a ratio or a
round-trip rule (getHuge's shape is the one test_stage_2a_over_the_line.py's run completes on). Its recorded report
holds 2 operations under each policy, sendable 0.5 and over the line 0.5. The run counts tokens under the real model
tokenizers, so it needs the network or a populated Hugging Face cache, as that file's runs do.

Stripe (criterion 2): a recorded per-operation report of a document named as W-BIG's stripe_spec3.json, made up and
small, no corpus data: DocumentRender entries (pretty render of one operation under one policy) with invented o200k_base
counts are given to Measurements, which writes the table and read_document_p95 reads it back. Under inline-stub the five
sized renders are 10,000, 20,000, 140,000, 150,000 and 160,000 tokens, the last three over the line, and a sixth
operation is over the cap with no size; the median over every render that has a size, those over the line included, is
the third of five, 140,000, above 131,072 (Addendum 9 Verification: the report's pretty median for Stripe under
inline-stub is above 131,072). Leaving the renders over the line out would give 15,000. It runs in milliseconds.
"""

import copy

import pytest

from jsonrag.openapi import OpenApiAdapter
from p2_assembly.stage_2a import DocumentRender, Measurements
from p2_assembly.stage_2a_tables import DOCUMENT_P95, read_document_p95

FRACTION = 0.005
DOCUMENT_P95_TABLE = "stage_2a_document_p95"

SIZES = "sizes.json"
PETS = "pets.json"
MANIFEST_ONLY = "manifest.json"
GURU_PETS = "guru-pets.json"
STRIPE = "stripe_spec3.json"

FAN_OUT_TIERS = 22


def hello(words):
    """A text of the given number of words of "hello", one o200k_base token each."""
    return " ".join(["hello"] * words)


def get_operation(operation_id, component):
    """A GET operation whose 200 response references the component named."""
    return {
        "operationId": operation_id,
        "responses": {
            "200": {
                "description": "ok",
                "content": {"application/json": {"schema": {"$ref": f"#/components/schemas/{component}"}}},
            }
        },
    }


TIERS = {
    **{
        f"Tier{tier}": {
            "properties": {
                "left": {"$ref": f"#/components/schemas/Tier{tier + 1}"},
                "right": {"$ref": f"#/components/schemas/Tier{tier + 1}"},
            },
            "type": "object",
        }
        for tier in range(FAN_OUT_TIERS)
    },
    f"Tier{FAN_OUT_TIERS}": {"type": "string"},
}
MANIFEST = {
    "properties": {
        "$ref": {"description": "Location the manifest points at, kept as written", "type": "string"},
        "kind": {"description": "Resource kind", "type": "string"},
    },
    "type": "object",
}
SMALL = {"type": "object", "properties": {"name": {"type": "string", "description": "Registered name"}}}

SIZES_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Hand sizes", "version": "1.0.0"},
    "paths": {
        "/tiers": {"get": get_operation("listTiers", "Tier0")},
        "/manifests": {"get": get_operation("getManifest", "Manifest")},
        "/small": {"get": get_operation("getSmall", "Small")},
        "/medium": {"get": get_operation("getMedium", "Medium")},
        "/huge": {"get": get_operation("getHuge", "Huge")},
    },
    "components": {
        "schemas": {
            **TIERS,
            "Manifest": MANIFEST,
            "Small": SMALL,
            "Medium": {"type": "string", "x-notes": hello(20_000)},
            "Huge": {"type": "string", "x-notes": hello(140_000)},
        }
    },
}
SIZES_OPERATIONS = [
    f"{SIZES}#/paths/~1tiers/get",
    f"{SIZES}#/paths/~1manifests/get",
    f"{SIZES}#/paths/~1small/get",
    f"{SIZES}#/paths/~1medium/get",
    f"{SIZES}#/paths/~1huge/get",
]


def pets_document(description=None):
    """A document of one small operation, listPets (GET /pets), with the operation description given, if any."""
    operation = {
        "operationId": "listPets",
        "summary": "List pets",
        "responses": {
            "200": {
                "description": "The pets",
                "content": {"application/json": {"schema": {"type": "array", "items": {"type": "string"}}}},
            }
        },
    }
    described = {**operation, "description": description} if description is not None else operation
    return {
        "openapi": "3.0.3",
        "info": {"title": "Hand pets", "version": "1.0.0"},
        "paths": {"/pets": {"get": described}},
    }


MANIFEST_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Hand manifest", "version": "1.0.0"},
    "paths": {"/manifests": {"get": get_operation("getManifest", "Manifest")}},
    "components": {"schemas": {"Manifest": MANIFEST}},
}


def build_graph(document, name, sha):
    """The unit graph the OpenAPI adapter builds from a copy of the document."""
    return OpenApiAdapter().build(copy.deepcopy(document), name, sha)


@pytest.fixture(scope="module")
def size_measurements(model_counter):
    """sizes.json's five operations, pets.json and manifest.json measured for W-BIG, guru-pets.json for W-GURU."""
    measurements = Measurements(model_counter)
    reported = []
    sizes_graph = build_graph(SIZES_DOCUMENT, SIZES, "1" * 64)
    for operation in SIZES_OPERATIONS:
        measurements.measure("w-big", SIZES, sizes_graph, operation, reported.append)
    measurements.measure(
        "w-big", PETS, build_graph(pets_document(), PETS, "2" * 64), f"{PETS}#/paths/~1pets/get", reported.append
    )
    measurements.measure(
        "w-big",
        MANIFEST_ONLY,
        build_graph(MANIFEST_DOCUMENT, MANIFEST_ONLY, "3" * 64),
        f"{MANIFEST_ONLY}#/paths/~1manifests/get",
        reported.append,
    )
    measurements.measure(
        "w-guru",
        GURU_PETS,
        build_graph(pets_document(), GURU_PETS, "4" * 64),
        f"{GURU_PETS}#/paths/~1pets/get",
        reported.append,
    )
    return measurements


@pytest.fixture(scope="module")
def size_rows(size_measurements):
    """The size report's rows."""
    return size_measurements.document_rows()


def rows_of(rows, document, policy):
    """The rows of one document under one policy."""
    return [row for row in rows if row.document == document and row.policy == policy]


def test_size_report_has_one_row_per_w_big_document_under_deref_control_and_inline_stub(size_rows):
    assert sorted((row.document, row.policy) for row in size_rows) == [
        (MANIFEST_ONLY, "deref-control"),
        (MANIFEST_ONLY, "inline-stub"),
        (PETS, "deref-control"),
        (PETS, "inline-stub"),
        (SIZES, "deref-control"),
        (SIZES, "inline-stub"),
    ]


# (operations, library_failures, over_cap) by hand.
COUNTS = [
    pytest.param(SIZES, "deref-control", (5, 1, 1), id="sizes-deref-control-over-cap-and-library-failure-counted"),
    pytest.param(SIZES, "inline-stub", (5, 0, 0), id="sizes-inline-stub"),
    pytest.param(PETS, "deref-control", (1, 0, 0), id="pets-deref-control"),
    pytest.param(PETS, "inline-stub", (1, 0, 0), id="pets-inline-stub"),
    pytest.param(MANIFEST_ONLY, "deref-control", (1, 1, 0), id="manifest-deref-control-library-failure"),
    pytest.param(MANIFEST_ONLY, "inline-stub", (1, 0, 0), id="manifest-inline-stub"),
]


@pytest.mark.parametrize(("document", "policy", "counts"), COUNTS)
def test_size_report_counts_operations_library_failures_and_over_cap_renders(document, policy, counts, size_rows):
    assert [(row.operations, row.library_failures, row.over_cap) for row in rows_of(size_rows, document, policy)] == [
        counts
    ]


# (sendable_share, over_the_line_share) by hand, each over every operation of the document.
SHARES = [
    pytest.param(
        SIZES, "deref-control", (0.4, 0.2), id="sizes-deref-control-over-cap-and-library-failure-in-the-denominator"
    ),
    pytest.param(SIZES, "inline-stub", (0.8, 0.2), id="sizes-inline-stub"),
    pytest.param(PETS, "deref-control", (1.0, 0.0), id="pets-deref-control"),
    pytest.param(PETS, "inline-stub", (1.0, 0.0), id="pets-inline-stub"),
    pytest.param(
        MANIFEST_ONLY, "deref-control", (0.0, 0.0), id="manifest-deref-control-library-failure-no-sendable-render"
    ),
    pytest.param(MANIFEST_ONLY, "inline-stub", (1.0, 0.0), id="manifest-inline-stub"),
]


@pytest.mark.parametrize(("document", "policy", "shares"), SHARES)
def test_size_report_shares_are_over_every_operation_of_the_document(document, policy, shares, size_rows):
    assert [(row.sendable_share, row.over_the_line_share) for row in rows_of(size_rows, document, policy)] == [
        pytest.approx(shares)
    ]


SIZES_POLICIES = [
    pytest.param("deref-control", id="sizes-deref-control-over-cap-and-library-failure-left-out"),
    pytest.param("inline-stub", id="sizes-inline-stub"),
]

# (policy, lowest, highest) the median may be. Deref-control sizes three renders (getSmall, getMedium, getHuge), so the
# median is getMedium's pretty render: 20,000 words of hello and some dozens of tokens of structure. Inline-stub sizes
# all five, three of them small (listTiers, getManifest, getSmall), so the median is the third smallest, the largest of
# the three small renders: positive and well under getMedium's 20,000 words. Taking a mean (about 32,000) or the median
# of the large renders alone would leave that range.
MEDIAN_RANGES = [
    pytest.param("deref-control", 20_000, 20_500, id="sizes-deref-control-over-cap-and-library-failure-left-out"),
    pytest.param("inline-stub", 1, 19_999, id="sizes-inline-stub"),
]


@pytest.mark.parametrize(("policy", "lowest", "highest"), MEDIAN_RANGES)
def test_size_report_median_is_over_every_render_with_a_size(policy, lowest, highest, size_rows):
    assert [lowest <= row.median_o200k_base <= highest for row in rows_of(size_rows, SIZES, policy)] == [True]


@pytest.mark.parametrize("policy", SIZES_POLICIES)
def test_size_report_maximum_includes_the_render_over_the_line(policy, size_rows):
    # getHuge's pretty render, over the line: 140,000 words of hello and some dozens of tokens of structure.
    assert [140_000 <= row.max_o200k_base <= 141_000 for row in rows_of(size_rows, SIZES, policy)] == [True]


@pytest.mark.parametrize("policy", SIZES_POLICIES)
def test_size_report_p95_lies_between_the_median_render_and_the_largest_render(policy, size_rows):
    assert [20_000 <= row.p95_o200k_base <= 141_000 for row in rows_of(size_rows, SIZES, policy)] == [True]


ONE_SIZED_RENDER = [
    pytest.param(PETS, "deref-control", id="pets-deref-control"),
    pytest.param(PETS, "inline-stub", id="pets-inline-stub"),
    pytest.param(MANIFEST_ONLY, "inline-stub", id="manifest-inline-stub"),
]


@pytest.mark.parametrize(("document", "policy"), ONE_SIZED_RENDER)
def test_size_report_of_a_document_with_one_sized_render_has_it_as_every_statistic(document, policy, size_rows):
    assert [
        (
            row.median_o200k_base - row.max_o200k_base,
            row.p95_o200k_base - row.max_o200k_base,
            10 <= row.max_o200k_base <= 1_000,
        )
        for row in rows_of(size_rows, document, policy)
    ] == [(pytest.approx(0.0), pytest.approx(0.0), True)]


def test_size_report_of_a_document_with_no_sized_render_has_no_token_statistics(size_rows):
    assert [
        (row.median_o200k_base, row.p95_o200k_base, row.max_o200k_base)
        for row in rows_of(size_rows, MANIFEST_ONLY, "deref-control")
    ] == [(None, None, None)]


def test_size_report_of_no_measured_operation_has_no_rows(model_counter):
    assert Measurements(model_counter).document_rows() == []


@pytest.fixture
def read_back_rows(size_measurements, tmp_path):
    """The size report as Measurements writes it, read back from a file by read_document_p95."""
    path = tmp_path / DOCUMENT_P95
    path.write_text(size_measurements.document_table(), encoding="utf-8")
    return read_document_p95(path)


def test_size_report_table_reads_back_each_documents_counts(read_back_rows):
    assert sorted(
        (row.document, row.policy, row.operations, row.library_failures, row.over_cap) for row in read_back_rows
    ) == [
        (MANIFEST_ONLY, "deref-control", 1, 1, 0),
        (MANIFEST_ONLY, "inline-stub", 1, 0, 0),
        (PETS, "deref-control", 1, 0, 0),
        (PETS, "inline-stub", 1, 0, 0),
        (SIZES, "deref-control", 5, 1, 1),
        (SIZES, "inline-stub", 5, 0, 0),
    ]


def test_size_report_table_reads_back_each_documents_shares(read_back_rows):
    shares = {
        (MANIFEST_ONLY, "deref-control"): (0.0, 0.0),
        (MANIFEST_ONLY, "inline-stub"): (1.0, 0.0),
        (PETS, "deref-control"): (1.0, 0.0),
        (PETS, "inline-stub"): (1.0, 0.0),
        (SIZES, "deref-control"): (0.4, 0.2),
        (SIZES, "inline-stub"): (0.8, 0.2),
    }
    assert {(row.document, row.policy): (row.sendable_share, row.over_the_line_share) for row in read_back_rows} == {
        key: (pytest.approx(sendable, abs=FRACTION), pytest.approx(over, abs=FRACTION))
        for key, (sendable, over) in shares.items()
    }


def test_size_report_table_reads_back_the_token_statistics(read_back_rows):
    assert [
        (20_000 <= row.median_o200k_base <= 20_500, 140_000 <= row.max_o200k_base <= 141_000)
        for row in rows_of(read_back_rows, SIZES, "deref-control")
    ] == [(True, True)]


RUN_BIG = "big-sizes.json"
RUN_GURU = "guru-pets.json"
RUN_BIG_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Hand big sizes", "version": "1.0.0"},
    "paths": {
        "/huge": {"get": get_operation("getHuge", "Huge")},
        "/pets": pets_document(hello(300))["paths"]["/pets"],
    },
    "components": {"schemas": {"Huge": {"type": "string", "x-notes": hello(140_000)}}},
}


@pytest.fixture(scope="module")
def size_report_run(tmp_path_factory, hand_stage_2a):
    """Stage 2a over the one W-BIG document of a hand corpus: its result."""
    corpus = hand_stage_2a.build_corpus(
        tmp_path_factory.mktemp("size-report-corpus"),
        [(RUN_GURU, pets_document(), "GET", "/pets", "list the pets")],
        [(RUN_BIG, RUN_BIG_DOCUMENT, "GET", "/pets", "list the pets")],
    )
    result, _ = hand_stage_2a.run(corpus, [RUN_BIG])
    return result


def test_stage_2a_run_records_the_shares_of_a_w_big_document_with_a_render_over_the_line(size_report_run, tmp_path):
    path = tmp_path / DOCUMENT_P95
    path.write_text(size_report_run.tables[DOCUMENT_P95_TABLE], encoding="utf-8")
    assert sorted(
        (
            row.document,
            row.policy,
            row.operations,
            row.library_failures,
            row.over_cap,
            row.sendable_share,
            row.over_the_line_share,
        )
        for row in read_document_p95(path)
    ) == [
        (RUN_BIG, "deref-control", 2, 0, 0, pytest.approx(0.5, abs=FRACTION), pytest.approx(0.5, abs=FRACTION)),
        (RUN_BIG, "inline-stub", 2, 0, 0, pytest.approx(0.5, abs=FRACTION), pytest.approx(0.5, abs=FRACTION)),
    ]


def stripe_renders():
    """Made-up pretty renders of a document named as Stripe: under inline-stub six operations, two sendable (10,000
    and 20,000 tokens), three over the line (140,000, 150,000 and 160,000) and one over the cap with no size; under
    deref-control one sendable render. The five sized inline-stub renders have the median 140,000."""
    sized = [
        (10_000, "rendered", False),
        (20_000, "rendered", False),
        (140_000, "over the line", True),
        (150_000, "over the line", True),
        (160_000, "over the line", True),
    ]
    renders = [
        DocumentRender(STRIPE, "inline-stub", tokens, outcome, is_over_the_line=is_over_the_line)
        for tokens, outcome, is_over_the_line in sized
    ]
    renders.append(DocumentRender(STRIPE, "inline-stub", None, "over the node cap", is_over_the_line=False))
    renders.append(DocumentRender(STRIPE, "deref-control", 5_000, "rendered", is_over_the_line=False))
    return renders


def test_stripe_pretty_median_under_inline_stub_is_over_the_line(model_counter, tmp_path):
    measurements = Measurements(model_counter)
    measurements.document_renders.extend(stripe_renders())
    path = tmp_path / DOCUMENT_P95
    path.write_text(measurements.document_table(), encoding="utf-8")
    medians = [row.median_o200k_base for row in rows_of(read_document_p95(path), STRIPE, "inline-stub")]
    assert [median is not None and median > 131_072 for median in medians] == [True]
    assert medians == [pytest.approx(140_000.0)]
