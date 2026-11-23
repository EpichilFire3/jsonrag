"""Field reachability over the line (.spec/p2-assembly-card.md, Addendum 9 Behaviour 83, with requirements 9, 41, 69
and 79; ticket #83 criteria 1 and 2).

Field reachability has three outcomes: visible, not visible, and over the line, when the render of the field's gold
operation under that policy and serialisation is over the line (its o200k_base count above 131,072, or a serialisation
requirement 80's bound rules out). A field whose render is over the line is left out of the reachability share and
counted apart per workload and policy, as requirement 69 counts renders with no text. A field whose render is sendable
reads visible or not visible by the existing rules (tests/p2_assembly/test_field_reachability.py).

The stage_2a_fields table writes one row per pointer, policy and serialisation; its `render` column reads "over the
line" for such a render and its `visibility` column reads "visible", "not-visible" or "over the line". The
stage_2a_reachability table is judged on minified, one row per workload and policy: `pointers` counts the pointers
whose render has text and is sendable, `visible_share` is visible over pointers with four decimals (empty when
`pointers` is 0), `no_text` counts the renders with no text and `over_the_line` the renders over the line.

The hand documents are built through the real OpenAPI adapter. Long texts are words of "hello", one o200k_base token
each (tests/p2_assembly/test_budgeted_pass_bound.py relies on the same).
- huge-fields.json. getHuge (GET /huge) and getBulky (GET /bulky) each reference Huge, an object whose description is
  221,264 words, the minified size of the Stripe inline-stub render of requirement 79's example, standing in for the
  Stripe operation of criterion 1, beside one property, code. Under inline-stub and deref-control Huge is inlined, so
  minified and pretty hold at least 221,264 tokens and are over the line, and yaml, ts-like, flat-paths and unquoted
  are ruled out by the bound: every serialisation is over the line. Under pointers Huge stays a $ref, and every
  budgeted policy keeps the unexpanded pass (the pass inlining Huge is over 16,000 tokens): those renders are a few
  dozen tokens, sendable, with Huge behind an unexpanded $ref. getSmall (GET /small) references Small, one property:
  every render is sendable; pointers leaves Small unexpanded and every other policy inlines it.
- registry.json. getManifest reaches Manifest, which holds a property named $ref: deref-control is a library failure
  there, a render with no text; pointers leaves Manifest unexpanded and the other policies inline it.
- mixed.json. getMixed's Mixed is the getMixed component of tests/p2_assembly/test_render_over_the_line.py: under
  inline-stub its minified and pretty renders are over the line, yaml, ts-like and flat-paths are ruled out, and its
  unquoted render is sendable by its own count.

Judged for W-BIG: getHuge's code description, getSmall's name description and getManifest's kind description. Judged
for W-GURU: getBulky's own operationId. Judged apart, for W-BIG: getMixed's description.
"""

import copy

import pytest
from verdict_stub import VERDICT_TOKENS, build_tables, write_stage_2a_tables

from jsonrag.openapi import OpenApiAdapter
from p2_assembly.stage_2a import Document, FieldResult, FieldTarget, Measurements
from p2_assembly.stage_2a_tables import FieldRow, ReachabilityRow, read_stage_2a_tables

SIX = ["flat-paths", "minified", "pretty", "ts-like", "unquoted", "yaml"]
OVER = "over the line"

HUGE_WORDS = 221_264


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


HUGE_NAME = "huge-fields.json"
HUGE_SHA = "8f434346648f6b96df89dda901c5176b10a6d83961dd3c1ac88b59b2dc327aa4"
GET_HUGE = f"{HUGE_NAME}#/paths/~1huge/get"
GET_BULKY = f"{HUGE_NAME}#/paths/~1bulky/get"
GET_SMALL = f"{HUGE_NAME}#/paths/~1small/get"
HUGE_CODE = "/components/schemas/Huge/properties/code/description"
BULKY_OPERATION_ID = "/paths/~1bulky/get/operationId"
SMALL_NAME = "/components/schemas/Small/properties/name/description"

HUGE_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Huge fields", "version": "1.0.0"},
    "paths": {
        "/huge": {"get": get_operation("getHuge", "Huge")},
        "/bulky": {"get": get_operation("getBulky", "Huge")},
        "/small": {"get": get_operation("getSmall", "Small")},
    },
    "components": {
        "schemas": {
            "Huge": {
                "type": "object",
                "description": hello(HUGE_WORDS),
                "properties": {"code": {"type": "string", "description": "Settlement code"}},
            },
            "Small": {"type": "object", "properties": {"name": {"type": "string", "description": "Registered name"}}},
        }
    },
}

REGISTRY_NAME = "registry.json"
REGISTRY_SHA = "4e07408562bedb8b60ce05c1decfe3ad16b72230967de01f640b7e4729b49fce"
GET_MANIFEST = f"{REGISTRY_NAME}#/paths/~1manifests/get"
MANIFEST_KIND = "/components/schemas/Manifest/properties/kind/description"

REGISTRY_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Breed Registry Service", "version": "2.2.0"},
    "paths": {
        "/manifests": {
            "get": {
                "operationId": "getManifest",
                "responses": {
                    "200": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Manifest"}}},
                        "description": "The registry manifest",
                    },
                },
            },
        },
    },
    "components": {
        "schemas": {
            "Manifest": {
                "properties": {
                    "$ref": {"description": "Location the manifest points at, kept as written", "type": "string"},
                    "kind": {"description": "Resource kind", "type": "string"},
                },
                "type": "object",
            },
        },
    },
}

MIXED_NAME = "mixed.json"
MIXED_SHA = "9c56cc51b374c3ba189210d5b6d4bf57790d351c96c47c02190ecf1e430635ab"
GET_MIXED = f"{MIXED_NAME}#/paths/~1mixed/get"
MIXED_DESCRIPTION = "/components/schemas/Mixed/description"
EXAMPLE = {f"k{index}": f"v{index}" for index in range(150)}

MIXED_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Over the line", "version": "1.0.0"},
    "paths": {"/mixed": {"get": get_operation("getMixed", "Mixed")}},
    "components": {
        "schemas": {
            "Mixed": {
                "type": "object",
                "description": hello(70_000),
                "properties": {f"p{index}": {"type": "object", "example": EXAMPLE} for index in range(88)},
            },
        }
    },
}

HUGE_TARGET = FieldTarget(query="q-field-huge-code", operation=GET_HUGE, pointer=HUGE_CODE)
BULKY_TARGET = FieldTarget(query="q-field-bulky-operation-id", operation=GET_BULKY, pointer=BULKY_OPERATION_ID)
SMALL_TARGET = FieldTarget(query="q-field-small-name", operation=GET_SMALL, pointer=SMALL_NAME)
MANIFEST_TARGET = FieldTarget(query="q-field-manifest-kind", operation=GET_MANIFEST, pointer=MANIFEST_KIND)
MIXED_TARGET = FieldTarget(query="q-field-mixed-description", operation=GET_MIXED, pointer=MIXED_DESCRIPTION)


def build_graph(document, name, sha):
    """The unit graph the OpenAPI adapter builds from a copy of a hand document."""
    return OpenApiAdapter().build(copy.deepcopy(document), name, sha)


def measure_and_judge(measurements, workload, document, target):
    """Measure the target's gold operation for the tables, keeping its renders for the gold field, then judge the
    field in them."""
    reported = []
    measurements.measure(
        workload, document.name, document.graph, target.operation, reported.append, has_gold_field=True
    )
    measurements.judge_field(workload, document, target, reported.append)


@pytest.fixture(scope="module")
def judged(model_counter):
    """Measurements after judging getHuge's, getSmall's and getManifest's gold fields for W-BIG and getBulky's for
    W-GURU."""
    measurements = Measurements(model_counter)
    huge = build_graph(HUGE_DOCUMENT, HUGE_NAME, HUGE_SHA)
    registry = build_graph(REGISTRY_DOCUMENT, REGISTRY_NAME, REGISTRY_SHA)
    for workload, document, target in [
        ("w-big", Document(HUGE_NAME, huge, [GET_HUGE], [HUGE_TARGET], []), HUGE_TARGET),
        ("w-big", Document(HUGE_NAME, huge, [GET_SMALL], [SMALL_TARGET], []), SMALL_TARGET),
        ("w-big", Document(REGISTRY_NAME, registry, [GET_MANIFEST], [MANIFEST_TARGET], []), MANIFEST_TARGET),
        ("w-guru", Document(HUGE_NAME, huge, [GET_BULKY], [BULKY_TARGET], []), BULKY_TARGET),
    ]:
        measure_and_judge(measurements, workload, document, target)
    return measurements


@pytest.fixture(scope="module")
def field_records(judged, read_table):
    """The records of the judged fields' stage_2a_fields table."""
    _, records = read_table(judged.field_table())
    return records


@pytest.fixture(scope="module")
def reachability_records(judged, read_table):
    """The records of the judged fields' stage_2a_reachability table."""
    _, records = read_table(judged.reachability_table())
    return records


@pytest.fixture(scope="module")
def mixed(model_counter):
    """Measurements after judging getMixed's gold field for W-BIG."""
    measurements = Measurements(model_counter)
    graph = build_graph(MIXED_DOCUMENT, MIXED_NAME, MIXED_SHA)
    document = Document(MIXED_NAME, graph, [GET_MIXED], [MIXED_TARGET], [])
    measure_and_judge(measurements, "w-big", document, MIXED_TARGET)
    return measurements


def field_rows(records, query, policy):
    """One query's field-table rows under one policy, as (serialisation, render, visibility), sorted."""
    return sorted(
        (record["serialisation"], record["render"], record["visibility"])
        for record in records
        if record["query"] == query and record["policy"] == policy
    )


def six_rows(render, visibility):
    """The field-table rows expected under one policy when every serialisation reads the same."""
    return sorted((serialisation, render, visibility) for serialisation in SIX)


@pytest.mark.parametrize(
    ("query", "policy"),
    [
        pytest.param("q-field-huge-code", "inline-stub", id="huge-code-inline-stub"),
        pytest.param("q-field-huge-code", "deref-control", id="huge-code-deref-control"),
        pytest.param("q-field-bulky-operation-id", "inline-stub", id="bulky-operation-id-inline-stub"),
        pytest.param("q-field-bulky-operation-id", "deref-control", id="bulky-operation-id-deref-control"),
    ],
)
def test_gold_field_reads_over_the_line_in_every_serialisation_of_a_render_over_the_line(query, policy, field_records):
    assert field_rows(field_records, query, policy) == six_rows(OVER, OVER)


@pytest.mark.parametrize("policy", ["inline-stub", "deref-control"])
def test_judge_field_marks_each_result_of_a_render_over_the_line_as_over_the_line(policy, judged):
    assert sorted(
        (result.serialisation, result.render)
        for result in judged.fields
        if result.query == "q-field-huge-code" and result.policy == policy
    ) == [(serialisation, OVER) for serialisation in SIX]


@pytest.mark.parametrize(
    ("query", "policy", "expected"),
    [
        pytest.param(
            "q-field-huge-code",
            "pointers",
            six_rows("rendered", "not-visible"),
            id="huge-code-pointers-unexpanded-ref",
        ),
        pytest.param(
            "q-field-huge-code",
            "budgeted-1k",
            six_rows("rendered", "not-visible"),
            id="huge-code-budgeted-1k-keeps-the-unexpanded-pass",
        ),
        pytest.param(
            "q-field-huge-code",
            "budgeted-16k",
            six_rows("rendered", "not-visible"),
            id="huge-code-budgeted-16k-keeps-the-unexpanded-pass",
        ),
        pytest.param(
            "q-field-bulky-operation-id",
            "pointers",
            six_rows("rendered", "visible"),
            id="bulky-operation-id-pointers-field-of-the-operation",
        ),
        pytest.param(
            "q-field-bulky-operation-id",
            "budgeted-1k",
            six_rows("rendered", "visible"),
            id="bulky-operation-id-budgeted-1k-field-of-the-operation",
        ),
        pytest.param(
            "q-field-small-name",
            "inline-stub",
            six_rows("rendered", "visible"),
            id="small-name-inline-stub-inlined",
        ),
        pytest.param(
            "q-field-small-name",
            "pointers",
            six_rows("rendered", "not-visible"),
            id="small-name-pointers-unexpanded",
        ),
        pytest.param(
            "q-field-small-name",
            "deref-control",
            six_rows("rendered", "visible"),
            id="small-name-deref-control-inlined",
        ),
    ],
)
def test_gold_field_in_a_sendable_render_reads_visible_or_not_visible_by_the_existing_rules(
    query, policy, expected, field_records
):
    assert field_rows(field_records, query, policy) == expected


def test_judge_field_gives_a_field_whose_renders_are_all_sendable_one_result_per_policy_and_serialisation(judged):
    expected = sorted(
        FieldResult(
            workload="w-big",
            document=HUGE_NAME,
            query="q-field-small-name",
            pointer=SMALL_NAME,
            policy=policy,
            serialisation=serialisation,
            render="rendered",
            is_visible=is_visible,
        )
        for policy, is_visible in [
            ("deref-control", True),
            ("pointers", False),
            ("inline-stub", True),
            ("budgeted-1k", True),
            ("budgeted-4k", True),
            ("budgeted-16k", True),
        ]
        for serialisation in SIX
    )
    assert sorted(result for result in judged.fields if result.query == "q-field-small-name") == expected


def test_reachability_table_counts_fields_over_the_line_apart_per_workload_and_policy(reachability_records):
    # W-BIG judged getHuge's code (over the line under deref-control and inline-stub), getSmall's name (sendable
    # everywhere) and getManifest's kind (no text under deref-control); W-GURU judged getBulky's operationId (over the
    # line under deref-control and inline-stub). Values: (pointers, visible, no_text, over_the_line).
    assert {
        (record["workload"], record["policy"]): (
            float(record["pointers"]),
            float(record["visible"]),
            float(record["no_text"]),
            float(record["over_the_line"]),
        )
        for record in reachability_records
    } == {
        ("w-big", "deref-control"): (1.0, 1.0, 1.0, 1.0),
        ("w-big", "pointers"): (3.0, 0.0, 0.0, 0.0),
        ("w-big", "inline-stub"): (2.0, 2.0, 0.0, 1.0),
        ("w-big", "budgeted-1k"): (3.0, 2.0, 0.0, 0.0),
        ("w-big", "budgeted-4k"): (3.0, 2.0, 0.0, 0.0),
        ("w-big", "budgeted-16k"): (3.0, 2.0, 0.0, 0.0),
        ("w-guru", "deref-control"): (0.0, 0.0, 0.0, 1.0),
        ("w-guru", "pointers"): (1.0, 1.0, 0.0, 0.0),
        ("w-guru", "inline-stub"): (0.0, 0.0, 0.0, 1.0),
        ("w-guru", "budgeted-1k"): (1.0, 1.0, 0.0, 0.0),
        ("w-guru", "budgeted-4k"): (1.0, 1.0, 0.0, 0.0),
        ("w-guru", "budgeted-16k"): (1.0, 1.0, 0.0, 0.0),
    }


def test_reachability_share_leaves_fields_over_the_line_out(reachability_records):
    assert {(record["workload"], record["policy"]): record["visible_share"] for record in reachability_records} == {
        ("w-big", "deref-control"): "1.0000",
        ("w-big", "pointers"): "0.0000",
        ("w-big", "inline-stub"): "1.0000",
        ("w-big", "budgeted-1k"): "0.6667",
        ("w-big", "budgeted-4k"): "0.6667",
        ("w-big", "budgeted-16k"): "0.6667",
        ("w-guru", "deref-control"): "",
        ("w-guru", "pointers"): "1.0000",
        ("w-guru", "inline-stub"): "",
        ("w-guru", "budgeted-1k"): "1.0000",
        ("w-guru", "budgeted-4k"): "1.0000",
        ("w-guru", "budgeted-16k"): "1.0000",
    }


def test_gold_field_reads_over_the_line_only_in_the_serialisations_whose_render_is_over_the_line(mixed, read_table):
    _, records = read_table(mixed.field_table())
    assert field_rows(records, "q-field-mixed-description", "inline-stub") == [
        ("flat-paths", OVER, OVER),
        ("minified", OVER, OVER),
        ("pretty", OVER, OVER),
        ("ts-like", OVER, OVER),
        ("unquoted", "rendered", "visible"),
        ("yaml", OVER, OVER),
    ]


def test_reachability_table_counts_a_field_over_the_line_on_minified_when_another_serialisation_is_sendable(
    mixed, read_table
):
    # The share is judged on minified, over the line here, though getMixed's unquoted render is sendable and shows the
    # field.
    _, records = read_table(mixed.reachability_table())
    assert [
        (
            float(record["pointers"]),
            float(record["visible"]),
            record["visible_share"],
            float(record["no_text"]),
            float(record["over_the_line"]),
        )
        for record in records
        if (record["workload"], record["policy"]) == ("w-big", "inline-stub")
    ] == [(0.0, 0.0, "", 0.0, 1.0)]


OVER_THE_LINE_REACHABILITY = [
    ReachabilityRow(
        workload="w-big",
        policy="inline-stub",
        pointers=2,
        visible=2,
        visible_share=1.0,
        no_text=0,
        over_the_line=1,
    ),
    ReachabilityRow(
        workload="w-guru",
        policy="inline-stub",
        pointers=0,
        visible=0,
        visible_share=None,
        no_text=0,
        over_the_line=1,
    ),
]
OVER_THE_LINE_FIELDS = [
    FieldRow("w-big", HUGE_NAME, "q-field-huge-code", HUGE_CODE, "inline-stub", "minified", OVER, OVER),
    FieldRow("w-big", HUGE_NAME, "q-field-huge-code", HUGE_CODE, "inline-stub", "yaml", OVER, OVER),
    FieldRow("w-big", HUGE_NAME, "q-field-huge-code", HUGE_CODE, "pointers", "minified", "rendered", "not-visible"),
]
WRITTEN = build_tables(VERDICT_TOKENS)._replace(reachability=OVER_THE_LINE_REACHABILITY, fields=OVER_THE_LINE_FIELDS)


def test_reachability_row_reads_back_its_over_the_line_count(tmp_path):
    tables = read_stage_2a_tables(write_stage_2a_tables(tmp_path, WRITTEN))
    assert set(tables.reachability) == set(OVER_THE_LINE_REACHABILITY)


def test_field_row_over_the_line_reads_back_as_written(tmp_path):
    tables = read_stage_2a_tables(write_stage_2a_tables(tmp_path, WRITTEN))
    assert set(tables.fields) == set(OVER_THE_LINE_FIELDS)
