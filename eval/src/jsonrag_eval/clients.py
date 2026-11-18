"""The one place a remote embedder or LLM client is constructed for a run (spec requirement 22): every
client passes the routing guard and writes to the run's cost log."""
from collections.abc import Callable, Mapping, Sequence
from typing import Literal

from pydantic import BaseModel, JsonValue

from jsonrag.contracts import Frozen, InputMode
from jsonrag.remote import BACKOFF_SECONDS, HttpEmbedder, ProviderPreferences, SpendMeter, _send_json
from jsonrag_eval.routing import (
    DATA_CLASSES,
    DEFAULT_URLS,
    DataClass,
    Provider,
    Workload,
    check_route,
)
from jsonrag_eval.spend import CostLog, ModelMeter


class ChatMessage(Frozen):
    role: Literal["system", "user", "assistant"]
    content: str


class _Reply(BaseModel):
    content: str


class _Choice(BaseModel):
    message: _Reply


class _Completion(BaseModel):
    choices: list[_Choice]


class _Credits(BaseModel):
    total_credits: float
    total_usage: float


class _CreditReply(BaseModel):
    data: _Credits


class ChatClient:
    """An OpenAI-compatible /chat/completions endpoint."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        routing: ProviderPreferences,
        meter: SpendMeter | None,
    ):
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self._api_key = api_key
        self._model = model
        self._routing = routing
        self._meter = meter

    def complete(self, messages: Sequence[ChatMessage]) -> str:
        body: dict[str, JsonValue] = {
            "model": self._model,
            "messages": [message.model_dump(mode="json") for message in messages],
        }
        if self._routing.model_fields_set:
            body["provider"] = self._routing.model_dump(mode="json", exclude_none=True)
        reply = _Completion.model_validate(_send_json(self._url, self._api_key, body, self._meter))
        return reply.choices[0].message.content


def read_credit(base_url: str, api_key: str) -> float:
    """The OpenRouter credit still unspent."""
    reply = _CreditReply.model_validate(_send_json(f"{base_url.rstrip('/')}/credits", api_key, required="data"))
    return reply.data.total_credits - reply.data.total_usage


class ClientFactory:
    """Built from a workload, whose declared data class decides what the guard allows, and the run's
    cost log. A client the guard refuses is never constructed, so nothing is sent."""

    def __init__(self, workload: Workload, cost_log: CostLog):
        self._data_class: DataClass = DATA_CLASSES[workload]
        self._cost_log = cost_log

    def _route(self, provider: Provider, base_url: str | None, routing: ProviderPreferences) -> str:
        url = base_url or DEFAULT_URLS.get(provider)
        if url is None:
            raise ValueError(f"a {provider} endpoint needs a base_url")
        check_route(self._data_class, provider, url, routing)
        return url

    def _meter(self, provider: Provider, model: str, price_per_token: float | None) -> SpendMeter:
        """Every reply reporting usage.cost is logged, whatever the provider. A reply without one is
        estimated when a price is configured; with none, only a hosted provider's non-free model
        fails, and a local or free call logs nothing."""
        is_paid = provider not in ("local", "groq") and not model.endswith(":free")
        return ModelMeter(self._cost_log, price_per_token, is_paid)

    def embedder(
        self,
        *,
        provider: Provider,
        api_key: str,
        model: str,
        revision: str,
        input_limit: int,
        prefixes: Mapping[InputMode, str],
        token_counter: Callable[[str], int],
        routing: ProviderPreferences,
        base_url: str | None = None,
        price_per_token: float | None = None,
        backoff: float = BACKOFF_SECONDS,
    ) -> HttpEmbedder:
        return HttpEmbedder(
            base_url=self._route(provider, base_url, routing),
            api_key=api_key,
            model=model,
            revision=revision,
            input_limit=input_limit,
            prefixes=prefixes,
            token_counter=token_counter,
            routing=routing,
            meter=self._meter(provider, model, price_per_token),
            backoff=backoff,
        )

    def llm(
        self,
        *,
        provider: Provider,
        api_key: str,
        model: str,
        routing: ProviderPreferences,
        base_url: str | None = None,
        price_per_token: float | None = None,
    ) -> ChatClient:
        return ChatClient(
            base_url=self._route(provider, base_url, routing),
            api_key=api_key,
            model=model,
            routing=routing,
            meter=self._meter(provider, model, price_per_token),
        )

    def credit(self, api_key: str, base_url: str | None = None) -> float:
        """The OpenRouter credit balance, read before and after a run for its record."""
        return read_credit(base_url or DEFAULT_URLS["openrouter"], api_key)
