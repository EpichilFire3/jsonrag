"""The card's grid as the runner expands it (ticket #31, criterion 1; .spec/p1-retrieval-build.md, Behaviour 1, 9 and 10,
Data flow steps 3 and 6).

An index build is one (partition, embedded text, breadcrumb); the cells sharing it differ only in retriever and filter.
Which levels the card holds (its cell and build counts, the partition, text and breadcrumb levels) is the card's data,
read off the card and the recorded run, and is not pinned here. What expand_grid does is: every cell is its own cell, every
index build runs the same query configurations, the grid never pairs bm25-default with the filter on (R14 a), and no
short-breadcrumb cell is in it until the card's conditional fires.
"""

from collections import defaultdict

from p1_retrieval.run import expand_grid


def build_of(cell):
    return (cell.partition, cell.embedded_text, cell.breadcrumb)


def configurations_by_build(cells):
    """The (retriever, filter) pairs each index build of the cells runs."""
    configurations = defaultdict(set)
    for cell in cells:
        configurations[build_of(cell)].add((cell.retriever, cell.filter))
    return dict(configurations)


def test_card_grid_cells_have_distinct_ids():
    cells = expand_grid()
    assert len({cell.id for cell in cells}) == len(cells)


def test_every_index_build_runs_the_same_query_configurations():
    assert len({frozenset(pairs) for pairs in configurations_by_build(expand_grid()).values()}) == 1


def test_card_grid_never_pairs_bm25_default_with_the_filter_on():
    assert {(cell.retriever, cell.filter) for cell in expand_grid()} >= {("bm25-default", "off")}
    assert [cell.id for cell in expand_grid() if (cell.retriever, cell.filter) == ("bm25-default", "on")] == []


def test_card_grid_holds_no_short_breadcrumb_cell_before_the_conditional():
    assert "short" not in {cell.breadcrumb for cell in expand_grid()}
