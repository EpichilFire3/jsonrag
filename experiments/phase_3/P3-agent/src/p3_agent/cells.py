"""The seven agent cells (P3-agent spec, requirements 8 and 10): what each injects and which tools it has. A system
prompt neither explains the serialisation nor states a tool-call limit, which would change how the model plans."""

from jsonrag.contracts import Frozen

PLAN_FORM = (
    '{"requests": [{"method": ..., "path": ..., "params": {"path_params": {...}, "query": {...}, "headers": {...}, '
    '"cookies": {...}}, "body": {...}}, ...]}'
)
PLAN_SHAPE = (
    "You turn a task about an API into the HTTP requests that carry it out. When you are done, reply with only a "
    f"JSON object of the form {PLAN_FORM}, "
    "one request for each operation the task needs, with every parameter and body field the task gives a value for."
)
EXPLICIT_TOOLS = ("find_operations", "get_operation", "expand_ref", "search_text")


class AgentCell(Frozen):
    name: str
    system: str
    has_card: bool = False
    has_list: bool = False
    has_spec: bool = False
    tools: tuple[str, ...] = ()
    is_pointers: bool = False


def _cell(name: str, hint: str, **fields: object) -> AgentCell:
    return AgentCell(name=name, system=f"{PLAN_SHAPE} {hint}", **fields)


_LOOKUP = "You have tools to look up the API's operations."
CELLS: dict[str, AgentCell] = {
    cell.name: cell
    for cell in (
        _cell(
            "implicit",
            "The API's summary and the operations most likely to matter for the task are given with the task.",
            has_card=True,
            has_list=True,
        ),
        _cell("explicit", _LOOKUP, tools=EXPLICIT_TOOLS),
        _cell(
            "card+tools", f"The API's summary is given with the task. {_LOOKUP}", has_card=True, tools=EXPLICIT_TOOLS
        ),
        _cell(
            "hybrid",
            f"The API's summary and the operations most likely to matter for the task are given with the task. {_LOOKUP}",
            has_card=True,
            has_list=True,
            tools=EXPLICIT_TOOLS,
        ),
        _cell("retriever-tool", "You have a tool that searches the API's operations.", tools=("retrieve",)),
        _cell("whole-spec", "The API's whole specification follows.", has_spec=True),
        _cell("explicit-pointers", _LOOKUP, tools=EXPLICIT_TOOLS, is_pointers=True),
    )
}
