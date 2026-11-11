"""The one place a remote embedder or LLM client is constructed for a run (spec requirement 22): every
client passes the routing guard and writes to the run's cost log."""
from collections.abc import Callable, Mapping, Sequence

from pydantic import BaseModel, JsonValue

from jsonrag.contracts import InputMode
from jsonrag.remote import HttpEmbedder, ProviderPreferences, SpendMeter, send_json
from jsonrag_eval.routing import (
    DATA_CLASSES,
    DEFAULT_URLS,
    DataClass,
    Provider,
    Workload,
    check_route,
)
from jsonrag_eval.spend import CostLog


class _Message(BaseModel):
    content: str


class _Choice(BaseModel):
    message: _Message


class _Completion(BaseModel):
    choices: list[_Choice]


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

    def complete(self, messages: Sequence[Mapping[str, str]]) -> str:
        body: dict[str, JsonValue] = {"model": self._model, "messages": [dict(m) for m in messages]}
        if self._routing.model_fields_set:
            body["provider"] = self._routing.model_dump(mode="json", exclude_none=True)
        reply = _Completion.model_validate(send_json(self._url, self._api_key, body, self._meter))
        return reply.choices[0].message.content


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
        """Every reply reporting usage.cost is logged, whatever the provider; a missing cost is
        estimated only for a hosted provider's paid model."""
        is_paid = provider not in ("local", "groq") and not model.endswith(":free")
        return self._cost_log.meter(price_per_token, is_paid)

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
