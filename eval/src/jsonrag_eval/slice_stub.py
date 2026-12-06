"""A scripted model for the end-to-end slice's dry run and tests: it answers at no spend, as the pinned client would
account for it. It writes each reply's cost to the cost log the way the real client's meter does, and raises OffPinProvider
for a reply from another provider before the reply is used, as the strict client does.
"""

from collections.abc import Sequence

from jsonrag_eval.clients import ChatMessage, ToolSpec
from jsonrag_eval.pinned import Completion, OffPinProvider, ToolCall, Usage
from jsonrag_eval.spend import CostLog


class ScriptedModel:
    """Asks the first tool it is offered `tool_calls` times (forever with None), then gives `final`."""

    def __init__(
        self,
        name: str,
        provider: str,
        log: CostLog,
        final: str,
        *,
        cost: float = 0.001,
        tool_calls: int | None = 1,
        served_by: str | None = None,
    ) -> None:
        self.name = name
        self.provider = provider
        self.served_by = served_by or provider
        self._log = log
        self._final = final
        self._cost = cost
        self._tool_calls = tool_calls
        self.calls = 0

    def call(self, messages: Sequence[ChatMessage], tag: str = "", tools: Sequence[ToolSpec] = ()) -> Completion:
        self.calls += 1
        self._log.append(self._cost, False, self.name, self.served_by)
        if self.served_by != self.provider:
            raise OffPinProvider(self.name, self.provider, self.served_by)
        usage = Usage(prompt_tokens=sum(len(m.content.split()) for m in messages), output_tokens=20, cost=self._cost)
        asked = sum(m.role == "tool" for m in messages)
        if tools and (self._tool_calls is None or asked < self._tool_calls):
            call = ToolCall(id=f"scripted-{self.calls}", name=tools[0].name, arguments="{}")
            return Completion(content="", model=self.name, provider=self.served_by, usage=usage, tool_calls=(call,))
        return Completion(content=self._final, model=self.name, provider=self.served_by, usage=usage)
