"""The product's run-time settings and its tools preset as run 1 of the final comparison reads them, in one place.

The names are the retriever's own constructor arguments: `result_cap`, `whole_document` and `rest_unit` (FCR-01, #182) and
`fusion_weight` (FCR-02, #183). Run 1 searches 64 of their combinations per format (spec Behaviour 14) and leaves the
division rule to the shipped size rule, so it is never passed. The tools column offers the preset's seven tools
(spec Behaviour 9): `Retriever.tool_specs()` and `call_tool()` at their defaults, which are that preset.
"""

from itertools import product
from typing import Literal, TypedDict

from jsonrag.contracts import Frozen
from jsonrag.matching import Ranking
from jsonrag.retriever import Retriever
from jsonrag.tools import ToolAnswer
from jsonrag_eval.clients import ToolSpec

ResultCap = Literal[10, 20, 40, "until_full"]
SHIPPED_FUSION_WEIGHT = 0.75


class ProductSetting(Frozen):
    """One cell of jsonrag's tuning grid. `fusion_weight` is hybrid ranking's only; null under dense or lexical."""

    ranking: Ranking
    fusion_weight: float | None
    result_cap: ResultCap
    whole_document: bool
    rest_unit: bool

    @property
    def ranking_label(self) -> str:
        return f"{self.ranking} {self.fusion_weight}" if self.fusion_weight is not None else self.ranking

    @property
    def label(self) -> str:
        whole = "whole" if self.whole_document else "no whole"
        rest = "rest" if self.rest_unit else "no rest"
        return f"{self.ranking_label}, cap {self.result_cap}, {whole}, {rest}"

    @property
    def beside_ranking(self) -> tuple[ResultCap, bool, bool]:
        """What a change of ranking leaves alone, to find a setting's neighbours at the other rankings."""
        return self.result_cap, self.whole_document, self.rest_unit

    def at_rankings(self) -> tuple["ProductSetting", ...]:
        """This setting at each of the four rankings."""
        return tuple(self.model_copy(update={"ranking": r, "fusion_weight": w}) for r, w in RANKINGS)


RANKINGS: tuple[tuple[Ranking, float | None], ...] = (
    ("dense", None),
    ("lexical", None),
    ("hybrid", 0.5),
    ("hybrid", 0.75),
)
RESULT_CAPS: tuple[ResultCap, ...] = (10, 20, 40, "until_full")
PRODUCT_GRID: tuple[ProductSetting, ...] = tuple(
    ProductSetting(ranking=ranking, fusion_weight=weight, result_cap=cap, whole_document=whole, rest_unit=rest)
    for (ranking, weight), cap, whole, rest in product(RANKINGS, RESULT_CAPS, (True, False), (True, False))
)
SHIPPED_SETTING = ProductSetting(
    ranking="hybrid", fusion_weight=SHIPPED_FUSION_WEIGHT, result_cap="until_full", whole_document=True, rest_unit=True
)


class RetrieverOptions(TypedDict, total=False):
    """The retriever constructor's keyword arguments for a setting, the ranking apart; none given is the shipped one."""

    result_cap: ResultCap
    whole_document: bool
    rest_unit: bool
    fusion_weight: float


def retriever_options(setting: ProductSetting) -> RetrieverOptions:
    options = RetrieverOptions(
        result_cap=setting.result_cap, whole_document=setting.whole_document, rest_unit=setting.rest_unit
    )
    if setting.fusion_weight is not None:
        options["fusion_weight"] = setting.fusion_weight
    return options


class SevenTools:
    """The product's tools preset of a built retriever, its answers uncut: the column measures what users get."""

    def __init__(self, retriever: Retriever) -> None:
        self._retriever = retriever
        specs = retriever.tool_specs()
        self.specs = tuple(
            ToolSpec(name=tool.name, description=tool.description, parameters=tool.parameters)
            for tool in (*specs.measured, *specs.schema)
        )

    def call(self, name: str, arguments: str) -> ToolAnswer:
        return self._retriever.call_tool(name, arguments)
