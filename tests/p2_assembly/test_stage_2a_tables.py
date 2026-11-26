"""The tables stage 2a writes from what it measured (.spec/p2-assembly-card.md, Behaviour 6, 7 and 8; Failure and
edge behaviour 31; Addendum 3, requirement 55; ticket #58 criteria 1 to 4).

Each table is tab-separated text, a header row first, one record per line. The cells table has one row per
(workload, policy, serialisation): its operations and excluded renders, median, p95 and max tokens under each of
the four tokenizers (o200k_base first), the fractions fitting 1k, 4k and 16k by o200k_base, the round-trip share and
the mean inlined coverage. The shares table has one row per workload: its operations, the token share of `x-` keys,
and the share of operations where once-per-operation and cycles-only inlining give identical text. The excluded
table has one row per render kept out of the token statistics, over the node cap or a library failure, side by side.
Fractions are decimals between 0 and 1, compared to within 0.005, since their rounding is not stated.

The model tokenizers are the external boundary: Measurements gets tests/p2_assembly/conftest.py's fixed counter,
whose counts (50,001 and up) fit no budget, so a fit that read a model's count instead of o200k_base's fits nothing.

The kennels document is built through the real OpenAPI adapter, as tests/p2_assembly/test_stage_2a_cells.py builds
it: getDog reaches Dog and Lineage from its 200 response (Lineage's description is 1,500 words of "hello", 1,500
o200k_base tokens) and Problem from its 404 response, and carries the `x-kennel-club` key. Measured alone for W-BIG,
its coverage is 0 under pointers and 1 under deref-control, inline-stub, budgeted-4k and budgeted-16k. Coverage is
weighted by field count (Addendum 4, requirement 59): Dog has 2 properties and Lineage none, so weighs 1; under
budgeted-1k Lineage is cut, 2 of 3. Over-cap renders and library failures stay out of the coverage mean, and the
shares table counts the inline-stub + minified renders over the cap that its x- share leaves out (requirement 58).

The mix is measured for W-GURU, five operations:
- getDog: under pointers it fits every budget; expanded it holds the long text, over 1k and under 4k.
- getKennelHistory holds the long text in its own description: over 1k and under 4k under every policy.
- listKennels references nothing: under 1k everywhere.
- listTiers, the fan-out of tests/p2_assembly/test_render_node_cap.py: deref-control passes the node cap, pointers
  is tiny. inline-stub marks its right-hand tiers $seen, which cycles-only inlining would expand.
- getManifest, of tests/p2_assembly/test_deref_control_library_failures.py: deref-control is a library failure,
  pointers is tiny. Manifest's property named $ref is a property name, not a reference, so nothing is revisited.
An over-cap render and a library failure count as fitting no budget, so they stay in each fraction's denominator:
pointers fits 1k for 4 of 5 and 4k and 16k for 5 of 5; deref-control fits 1k for 1 of 5 (listKennels) and 4k and
16k for 3 of 5. Inline-stub marks a revisit in listTiers alone, so 4 of 5 give identical text. listKennels is also
measured for W-BIG: one operation with no `x-` key and nothing revisited.
"""

import copy

import pytest

from jsonrag.openapi import OpenApiAdapter
from p2_assembly.stage_2a import Measurements

SIX = ["flat-paths", "minified", "pretty", "ts-like", "unquoted", "yaml"]
LOSSLESS = ["pretty", "minified", "unquoted"]
POLICIES = ["deref-control", "pointers", "inline-stub", "budgeted-1k", "budgeted-4k", "budgeted-16k"]
OTHER_POLICIES = ["pointers", "inline-stub", "budgeted-1k", "budgeted-4k", "budgeted-16k"]
CELL_KEYS = sorted((policy, serialisation) for policy in POLICIES for serialisation in SIX)
MODEL_STATISTICS = [
    "median_deepseek-v4.1-flash",
    "p95_deepseek-v4.1-flash",
    "max_deepseek-v4.1-flash",
    "median_gemma-4-31b",
    "p95_gemma-4-31b",
    "max_gemma-4-31b",
    "median_gpt-oss-20b",
    "p95_gpt-oss-20b",
    "max_gpt-oss-20b",
]
FITS = ["fit_1k", "fit_4k", "fit_16k"]
FRACTION = 0.005

HELLO_1500 = " ".join(["hello"] * 1500)

KENNELS_SHA = "a3f1c0e9b8d7c6b5a4f3e2d1c0b9a8f7e6d5c4b3a2f1e0d9c8b7a6f5e4d3c2b1"
KENNELS_NAME = "kennels.json"
GET_DOG = "kennels.json#/paths/~1dogs~1{dogId}/get"
GET_KENNEL_HISTORY = "kennels.json#/paths/~1kennels~1history/get"
LIST_KENNELS = "kennels.json#/paths/~1kennels/get"

KENNELS = {
    "openapi": "3.0.3",
    "info": {"title": "Kennel Registry Service", "version": "1.2.0"},
    "paths": {
        "/dogs/{dogId}": {
            "get": {
                "operationId": "getDog",
                "parameters": [{"in": "path", "name": "dogId", "required": True, "schema": {"type": "string"}}],
                "responses": {
                    "200": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Dog"}}},
                        "description": "The dog",
                    },
                    "404": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Problem"}}},
                        "description": "No such dog",
                    },
                },
                "x-kennel-club": "fci-group-6",
            },
        },
        "/kennels/history": {
            "get": {
                "description": HELLO_1500,
                "operationId": "getKennelHistory",
                "responses": {"200": {"description": "The history"}},
            },
        },
        "/kennels": {
            "get": {
                "operationId": "listKennels",
                "responses": {"200": {"description": "The kennels"}},
            },
        },
    },
    "components": {
        "schemas": {
            "Dog": {
                "properties": {
                    "lineage": {"$ref": "#/components/schemas/Lineage"},
                    "name": {"description": "Registered call name", "type": "string"},
                },
                "type": "object",
            },
            "Lineage": {"description": HELLO_1500, "type": "string"},
            "Problem": {
                "properties": {"detail": {"description": "Why no dog was found", "type": "string"}},
                "type": "object",
            },
        },
    },
}

FAN_OUT_SHA = "b5bb9d8014a0f9b1d61e21e796d78dccdf1352f23cd32812f4850b878ae4944c"
FAN_OUT_NAME = "fanout.json"
FAN_OUT_TIERS = 22
LIST_TIERS = "fanout.json#/paths/~1tiers/get"

FAN_OUT = {
    "openapi": "3.0.3",
    "info": {"title": "Tier Fan-out Service", "version": "0.9.0"},
    "paths": {
        "/tiers": {
            "get": {
                "operationId": "listTiers",
                "responses": {
                    "200": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Tier0"}}},
                        "description": "The tiers",
                    },
                },
            },
        },
    },
    "components": {
        "schemas": {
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
        },
    },
}

REGISTRY_SHA = "4e07408562bedb8b60ce05c1decfe3ad16b72230967de01f640b7e4729b49fce"
REGISTRY_NAME = "registry.json"
GET_MANIFEST = "registry.json#/paths/~1manifests/get"

REGISTRY = {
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


def build_graph(document, name, sha):
    """The unit graph the OpenAPI adapter builds from a copy of a hand document."""
    return OpenApiAdapter().build(copy.deepcopy(document), name, sha)


@pytest.fixture(scope="module")
def get_dog_cells(model_counter, read_table):
    """The cells table of getDog measured alone for W-BIG, as its header and records."""
    measurements = Measurements(model_counter)
    reported = []
    graph = build_graph(KENNELS, KENNELS_NAME, KENNELS_SHA)
    measurements.measure("w-big", KENNELS_NAME, graph, GET_DOG, reported.append)
    return read_table(measurements.cell_table())


@pytest.fixture(scope="module")
def mix_measurements(model_counter):
    """The five-operation mix measured for W-GURU and listKennels for W-BIG."""
    measurements = Measurements(model_counter)
    reported = []
    kennels = build_graph(KENNELS, KENNELS_NAME, KENNELS_SHA)
    for operation in (GET_DOG, GET_KENNEL_HISTORY, LIST_KENNELS):
        measurements.measure("w-guru", KENNELS_NAME, kennels, operation, reported.append)
    measurements.measure(
        "w-guru", FAN_OUT_NAME, build_graph(FAN_OUT, FAN_OUT_NAME, FAN_OUT_SHA), LIST_TIERS, reported.append
    )
    measurements.measure(
        "w-guru", REGISTRY_NAME, build_graph(REGISTRY, REGISTRY_NAME, REGISTRY_SHA), GET_MANIFEST, reported.append
    )
    measurements.measure("w-big", KENNELS_NAME, kennels, LIST_KENNELS, reported.append)
    return measurements


@pytest.fixture(scope="module")
def mix_cells(mix_measurements, read_table):
    """The mix's cells table: its header and records."""
    return read_table(mix_measurements.cell_table())


@pytest.fixture(scope="module")
def mix_shares(mix_measurements, read_table):
    """The mix's shares table: its header and records."""
    return read_table(mix_measurements.share_table())


@pytest.fixture(scope="module")
def mix_excluded(mix_measurements, read_table):
    """The mix's excluded table: its header and records."""
    return read_table(mix_measurements.excluded_table())


def w_guru_rows(table, policy):
    """The W-GURU records of one policy in a cells table, by serialisation."""
    _, records = table
    return {
        record["serialisation"]: record
        for record in records
        if record["workload"] == "w-guru" and record["policy"] == policy
    }


def test_cell_table_header_names_the_cell_the_token_statistics_the_fits_round_trip_and_coverage(get_dog_cells):
    # Requirements 79 and 84a add the counts apart and the denominators; the tail is compared sorted.
    header, _ = get_dog_cells
    assert (header[:5], header[5:8], sorted(header[8:17]), sorted(header[17:])) == (
        ["workload", "policy", "serialisation", "operations", "excluded"],
        ["median_o200k_base", "p95_o200k_base", "max_o200k_base"],
        sorted(MODEL_STATISTICS),
        sorted(
            [
                "fit_1k",
                "fit_4k",
                "fit_16k",
                "round_trip_share",
                "coverage_mean",
                "coverage_operations",
                "over_the_line",
                "unwritten",
                "sendable",
                "fit_operations",
            ]
        ),
    )


def test_cell_table_has_one_row_per_workload_policy_and_serialisation(get_dog_cells):
    _, records = get_dog_cells
    assert sorted((record["workload"], record["policy"], record["serialisation"]) for record in records) == [
        ("w-big", policy, serialisation) for policy, serialisation in CELL_KEYS
    ]


def test_cell_table_counts_one_operation_and_no_excluded_render_per_cell(get_dog_cells):
    _, records = get_dog_cells
    assert {(float(record["operations"]), float(record["excluded"])) for record in records} == {(1.0, 0.0)}


def test_cell_table_reports_median_p95_and_max_under_each_model_tokenizer(get_dog_cells):
    # One operation per cell, so its median, p95 and max are its one count.
    _, records = get_dog_cells
    assert {tuple(float(record[column]) for column in MODEL_STATISTICS) for record in records} == {
        (50001.0, 50001.0, 50001.0, 50002.0, 50002.0, 50002.0, 50003.0, 50003.0, 50003.0)
    }


@pytest.mark.parametrize(
    ("policy", "coverage"),
    [
        pytest.param("pointers", 0.0, id="pointers-inlines-nothing"),
        pytest.param("deref-control", 1.0, id="deref-control-inlines-both"),
        pytest.param("inline-stub", 1.0, id="inline-stub-inlines-both"),
        pytest.param("budgeted-1k", 2 / 3, id="budgeted-1k-cuts-lineage"),
        pytest.param("budgeted-4k", 1.0, id="budgeted-4k-keeps-the-whole-expansion"),
        pytest.param("budgeted-16k", 1.0, id="budgeted-16k-keeps-the-whole-expansion"),
    ],
)
def test_cell_table_coverage_mean_is_the_inlined_coverage_of_the_cell(policy, coverage, get_dog_cells):
    _, records = get_dog_cells
    assert {
        record["serialisation"]: float(record["coverage_mean"]) for record in records if record["policy"] == policy
    } == pytest.approx(dict.fromkeys(SIX, coverage), abs=FRACTION)


def test_cell_table_round_trip_share_of_every_lossless_cell_is_one(get_dog_cells):
    _, records = get_dog_cells
    assert {
        (record["policy"], record["serialisation"]): float(record["round_trip_share"])
        for record in records
        if record["serialisation"] in LOSSLESS
    } == pytest.approx(
        dict.fromkeys([(policy, serialisation) for policy in POLICIES for serialisation in LOSSLESS], 1.0),
        abs=FRACTION,
    )


@pytest.mark.parametrize(
    ("policy", "fit_1k", "fit_4k", "fit_16k"),
    [
        pytest.param("pointers", 0.8, 1.0, 1.0, id="pointers-only-the-long-description-over-1k"),
        pytest.param("deref-control", 0.2, 0.6, 0.6, id="deref-control-excluded-renders-fit-nothing"),
    ],
)
def test_cell_table_fit_is_the_share_of_operations_within_each_budget_by_o200k_base(
    policy, fit_1k, fit_4k, fit_16k, mix_cells
):
    rows = w_guru_rows(mix_cells, policy)
    assert {
        (serialisation, column): float(record[column]) for serialisation, record in rows.items() for column in FITS
    } == pytest.approx(
        {
            **{(serialisation, "fit_1k"): fit_1k for serialisation in SIX},
            **{(serialisation, "fit_4k"): fit_4k for serialisation in SIX},
            **{(serialisation, "fit_16k"): fit_16k for serialisation in SIX},
        },
        abs=FRACTION,
    )


def test_cell_table_counts_the_excluded_renders_in_their_cells(mix_cells):
    _, records = mix_cells
    assert {
        (record["policy"], record["serialisation"]): float(record["excluded"])
        for record in records
        if record["workload"] == "w-guru"
    } == {
        **dict.fromkeys([(policy, serialisation) for policy in OTHER_POLICIES for serialisation in SIX], 0.0),
        **dict.fromkeys([("deref-control", serialisation) for serialisation in SIX], 2.0),
    }


def test_cell_table_coverage_leaves_over_cap_and_library_failure_renders_out_of_the_mean(mix_cells):
    # Under deref-control listTiers is over the cap and getManifest a library failure; getKennelHistory and
    # listKennels reach nothing. getDog alone enters the mean, fully inlined.
    rows = w_guru_rows(mix_cells, "deref-control")
    columns = ["coverage_mean", "coverage_operations"]
    assert {
        (serialisation, column): float(record[column]) for serialisation, record in rows.items() for column in columns
    } == pytest.approx(
        dict.fromkeys([(serialisation, column) for serialisation in SIX for column in columns], 1.0), abs=FRACTION
    )


def test_cell_table_token_statistics_keep_the_median_below_the_one_long_operation(mix_cells):
    # Under pointers only getKennelHistory holds the long text: four of five counts are small.
    rows = w_guru_rows(mix_cells, "pointers")
    assert {
        serialisation: (float(record["median_o200k_base"]) <= 1000, float(record["max_o200k_base"]) >= 1500)
        for serialisation, record in rows.items()
    } == dict.fromkeys(SIX, (True, True))


def test_share_table_header_names_the_workload_and_the_two_shares(mix_shares):
    # Addendum 4 adds extension_share_over_cap; the bundle does not place it, so the columns after workload are
    # compared sorted.
    header, _ = mix_shares
    assert (header[0], sorted(header[1:])) == (
        "workload",
        sorted(
            [
                "operations",
                "extension_token_share",
                "once_per_operation_equals_cycles_only_share",
                "extension_share_over_cap",
            ]
        ),
    )


def test_share_table_counts_no_over_cap_extension_render_when_only_deref_control_passes_the_cap(mix_shares):
    # listTiers passes the node cap under deref-control only; the x- share reads inline-stub + minified.
    _, records = mix_shares
    assert {record["workload"]: float(record["extension_share_over_cap"]) for record in records} == {
        "w-big": 0.0,
        "w-guru": 0.0,
    }


def test_share_table_has_one_row_per_workload_with_its_operations(mix_shares):
    _, records = mix_shares
    assert {record["workload"]: float(record["operations"]) for record in records} == {"w-big": 1.0, "w-guru": 5.0}


def test_share_table_reports_the_share_of_operations_whose_cycles_only_text_is_identical(mix_shares):
    _, records = mix_shares
    assert {
        record["workload"]: float(record["once_per_operation_equals_cycles_only_share"]) for record in records
    } == pytest.approx({"w-big": 1.0, "w-guru": 0.8}, abs=FRACTION)


def test_share_table_reports_no_extension_token_share_for_a_workload_without_x_keys(mix_shares):
    _, records = mix_shares
    assert [float(record["extension_token_share"]) for record in records if record["workload"] == "w-big"] == [0.0]


def test_share_table_reports_a_partial_extension_token_share_for_a_workload_with_an_x_key(mix_shares):
    _, records = mix_shares
    shares = [float(record["extension_token_share"]) for record in records if record["workload"] == "w-guru"]
    assert [0.0 < share < 1.0 for share in shares] == [True]


def test_excluded_table_header_is_the_excluded_fields(mix_excluded):
    header, _ = mix_excluded
    assert header == ["workload", "document", "operation", "policy", "reason", "error"]


def test_excluded_table_reports_the_over_cap_render_beside_the_library_failure(mix_excluded):
    _, records = mix_excluded
    assert {(record["workload"], record["document"], record["policy"], record["reason"]) for record in records} == {
        ("w-guru", "fanout.json", "deref-control", "over the node cap"),
        ("w-guru", "registry.json", "deref-control", "library failure"),
    }
