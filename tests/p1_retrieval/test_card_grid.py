"""The card's grid as the runner expands it: 22 index builds, each under the 7 query configurations, 154
cells, and no short-breadcrumb cell until the card's conditional fires (ticket #31, criterion 1;
.spec/p1-retrieval-build.md, Behaviour 1, 9 and 10, Data flow steps 3 and 6).

An index build is one (partition, embedded text, breadcrumb); the cells sharing it differ only in
retriever and filter. The levels are the card's as the orchestrator's rulings spell them: the
operation and operation+component partitions take the four embedded-text levels terse, descriptive,
full and multi-view (R24 a); the leaf, window-512 and recursive-json partitions embed their own text,
so their embedded text is null (R1, R18, R22 f; the Cell contract leaves a null embedded text out of
the id); the breadcrumb levels are none and long, with short only in the conditional cells (R14 a).
4 x 2 x 2 + 3 x 2 = 22 builds. The query configurations are the four retrievers under the filter off,
and dense, hybrid and bm25-ident under the filter on: the grid never pairs bm25-default with the filter
on (R14 a). 22 x 7 = 154.
"""

from collections import defaultdict

from p1_retrieval.run import expand_grid

CARD_BUILDS = {
    ("operation", "terse", "none"),
    ("operation", "terse", "long"),
    ("operation", "descriptive", "none"),
    ("operation", "descriptive", "long"),
    ("operation", "full", "none"),
    ("operation", "full", "long"),
    ("operation", "multi-view", "none"),
    ("operation", "multi-view", "long"),
    ("operation+component", "terse", "none"),
    ("operation+component", "terse", "long"),
    ("operation+component", "descriptive", "none"),
    ("operation+component", "descriptive", "long"),
    ("operation+component", "full", "none"),
    ("operation+component", "full", "long"),
    ("operation+component", "multi-view", "none"),
    ("operation+component", "multi-view", "long"),
    ("leaf", None, "none"),
    ("leaf", None, "long"),
    ("window-512", None, "none"),
    ("window-512", None, "long"),
    ("recursive-json", None, "none"),
    ("recursive-json", None, "long"),
}

QUERY_CONFIGURATIONS = {
    ("dense", "off"),
    ("dense", "on"),
    ("hybrid", "off"),
    ("hybrid", "on"),
    ("bm25-ident", "off"),
    ("bm25-ident", "on"),
    ("bm25-default", "off"),
}


def build_of(cell):
    return (cell.partition, cell.embedded_text, cell.breadcrumb)


def configurations_by_build(cells):
    """The (retriever, filter) pairs each index build of the cells runs."""
    configurations = defaultdict(set)
    for cell in cells:
        configurations[build_of(cell)].add((cell.retriever, cell.filter))
    return dict(configurations)


def test_card_grid_holds_154_cells():
    assert len(expand_grid()) == 154


def test_card_grid_cells_are_154_distinct_cells():
    assert len({cell.id for cell in expand_grid()}) == 154


def test_card_grid_holds_22_index_builds():
    assert len({build_of(cell) for cell in expand_grid()}) == 22


def test_card_grid_index_builds_are_the_cards_partition_text_and_breadcrumb_levels():
    assert {build_of(cell) for cell in expand_grid()} == CARD_BUILDS


def test_every_index_build_runs_the_7_query_configurations():
    assert configurations_by_build(expand_grid()) == dict.fromkeys(CARD_BUILDS, QUERY_CONFIGURATIONS)


def test_card_grid_holds_no_short_breadcrumb_cell_before_the_conditional():
    assert {cell.breadcrumb for cell in expand_grid()} == {"none", "long"}
