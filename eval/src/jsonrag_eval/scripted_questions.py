"""The scripted run of the generalization spec (requirement 31): a script turns each question into a call of the
retriever, runs it with a stub embedder, and compares the answer with the gold. Nothing here ranks and no model is called.

What turns a question into a call is the caller's `translate`, one per benchmark. It raises `NotExpressed` with a reason
for a question the retriever cannot ask, and `require_fields` raises it for the fields a derived mapping never writes
(requirement 49), so that the reason names the field. The report gives the share of the questions expressed and
answered right, and one reason for each template that was not expressed.
"""

from collections.abc import Callable, Mapping, Sequence
from typing import Literal

from pydantic import JsonValue

from jsonrag.contracts import Frozen
from jsonrag.mapping import Mapping as AdapterMapping

# The mapping fields the derive command never writes (requirements 2 and 10).
Unwritten = Literal["links", "inherited_context", "component_schemas"]


class NotExpressed(Exception):
    """A question the retriever cannot ask, and why."""


class Case(Frozen):
    id: str
    template: str
    gold: JsonValue


class Call(Frozen):
    name: str
    arguments: Mapping[str, JsonValue]


class Outcome(Frozen):
    case: str
    template: str
    reason: str | None
    is_right: bool


class ScriptedReport(Frozen):
    total: int
    expressed: int
    right: int
    reasons: Mapping[str, str]
    outcomes: tuple[Outcome, ...]

    @property
    def share_right(self) -> float:
        return self.right / self.total if self.total else 0.0

    @property
    def share_expressed(self) -> float:
        return self.expressed / self.total if self.total else 0.0


def require_fields(mapping: AdapterMapping, *fields: Unwritten) -> None:
    """Raises NotExpressed for the first field a question needs and the mapping does not hold, naming it."""
    for field in fields:
        if not getattr(mapping, field):
            raise NotExpressed(f"needs {field}, which the derive command never writes")


def run_scripted(
    cases: Sequence[Case],
    translate: Callable[[Case], Call],
    answer: Callable[[Call], JsonValue],
    compare: Callable[[JsonValue, JsonValue], bool],
) -> ScriptedReport:
    """Each case translated, answered and compared. A template's reason is the first one a question of it gave."""
    reasons: dict[str, str] = {}
    outcomes = []
    for case in cases:
        try:
            call = translate(case)
        except NotExpressed as refusal:
            reasons.setdefault(case.template, str(refusal))
            outcomes.append(Outcome(case=case.id, template=case.template, reason=str(refusal), is_right=False))
            continue
        outcomes.append(
            Outcome(case=case.id, template=case.template, reason=None, is_right=compare(answer(call), case.gold))
        )
    expressed = [outcome for outcome in outcomes if outcome.reason is None]
    return ScriptedReport(
        total=len(cases),
        expressed=len(expressed),
        right=sum(outcome.is_right for outcome in expressed),
        reasons=dict(sorted(reasons.items())),
        outcomes=tuple(outcomes),
    )
