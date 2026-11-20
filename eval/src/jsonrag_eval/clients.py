"""The one place a remote embedder or LLM client is constructed for a run (spec requirement 22): every
client passes the routing guard and writes to the run's cost log."""

from collections.abc import Callable, Mapping, Sequence
from typing import Literal

from pydantic import BaseModel, JsonValue, ValidationError

from jsonrag.contracts import Frozen, InputMode
from jsonrag.remote import (
    BACKOFF_SECONDS,
    HttpEmbedder,
    ProviderPreferences,
    RetriesExhausted,
    SpendMeter,
    _send_json,
)
from jsonrag_eval import pinned
from jsonrag_eval.pinned import PINS, Completion, Pin, ResponseCache, RunPaused, Usage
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
    content: str | None = None


class _Choice(BaseModel):
    message: _Reply


class _CompletionDetails(BaseModel):
    reasoning_tokens: int | None = None


class _Usage(BaseModel):
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    completion_tokens_details: _CompletionDetails | None = None
    cost: float | None = None


class _Completion(BaseModel):
    choices: list[_Choice]
    model: str | None = None
    provider: str | None = None
    usage: _Usage | None = None


def _has_message(payload: dict[str, JsonValue]) -> bool:
    try:
        _Completion.model_validate(payload)
    except ValidationError:
        return False
    return True


class _Credits(BaseModel):
    total_credits: float
    total_usage: float


class _CreditReply(BaseModel):
    data: _Credits


class ChatClient:
    """An OpenAI-compatible /chat/completions endpoint. A pinned client sends stage 2b's fixed settings,
    retries a transient failure up to 8 attempts, fails any other error status at once, answers a repeated
    request from its cache, and raises RunPaused when a call uses all its attempts."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        routing: ProviderPreferences,
        meter: SpendMeter | None,
        pin: Pin | None = None,
        cache: ResponseCache | None = None,
        backoff: float = BACKOFF_SECONDS,
    ):
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self._api_key = api_key
        self._model = model
        self._routing = routing
        self._meter = meter
        self._pin = pin
        self._cache = cache
        self._backoff = backoff
        # Output tokens the last call's reply billed, reasoning included; None for a reply answered from the cache.
        self.output_tokens: int | None = None

    def complete(self, messages: Sequence[ChatMessage]) -> Completion:
        """The reply's content with the model and provider that served it, whether sent now or answered from the cache."""
        self.output_tokens = None
        body: dict[str, JsonValue] = {
            "model": self._model,
            "messages": [message.model_dump(mode="json") for message in messages],
        }
        if self._pin:
            body |= pinned.SETTINGS | {"reasoning": dict(self._pin.reasoning)}
        if self._routing.model_fields_set:
            body["provider"] = self._routing.model_dump(mode="json", exclude_none=True)
        if self._cache and (cached := self._cache.get(self._url, body)) is not None:
            return cached
        try:
            if self._pin:
                payload = _send_json(
                    self._url,
                    self._api_key,
                    body,
                    self._meter,
                    self._backoff,
                    required="choices",
                    attempts=pinned.ATTEMPTS,
                    also_retried=pinned.ALSO_RETRIED_STATUSES,
                    is_reply=_has_message,
                    max_backoff=pinned.MAX_BACKOFF_SECONDS,
                    jitter=False,
                )
            else:
                payload = _send_json(self._url, self._api_key, body, self._meter)
        except RetriesExhausted as error:
            if not self._pin:
                raise
            raise RunPaused(self._model, self._pin.provider, error) from error
        reply = _Completion.model_validate(payload)
        self.output_tokens = reply.usage.completion_tokens if reply.usage else None
        usage = reply.usage
        completion = Completion(
            content=reply.choices[0].message.content or "",
            model=reply.model,
            provider=reply.provider,
            usage=None
            if usage is None
            else Usage(
                prompt_tokens=usage.prompt_tokens,
                output_tokens=usage.completion_tokens,
                reasoning_tokens=usage.completion_tokens_details.reasoning_tokens
                if usage.completion_tokens_details
                else None,
                cost=usage.cost,
            ),
        )
        if self._cache:
            self._cache.put(self._url, body, completion)
        return completion


def read_credit(base_url: str, api_key: str) -> float:
    """The OpenRouter credit still unspent."""
    reply = _CreditReply.model_validate(_send_json(f"{base_url.rstrip('/')}/credits", api_key, required="data"))
    return reply.data.total_credits - reply.data.total_usage


class ListedPrices(Frozen):
    """What OpenRouter lists for one endpoint, in USD per token."""

    prompt: float
    completion: float


class PinNotListed(Exception):
    """OpenRouter lists no endpoint of the model that matches its pin."""


class _Pricing(BaseModel):
    prompt: float
    completion: float


class _ListedEndpoint(BaseModel):
    provider_name: str
    quantization: str | None = None
    pricing: _Pricing


class _Endpoints(BaseModel):
    endpoints: list[_ListedEndpoint]


class _EndpointReply(BaseModel):
    data: _Endpoints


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

    def _meter(
        self, provider: Provider, model: str, price_per_token: float | None, is_stop_deferred: bool = False
    ) -> SpendMeter:
        """Every reply reporting usage.cost is logged, whatever the provider. A reply without one is
        estimated when a price is configured; with none, only a hosted provider's non-free model
        fails, and a local or free call logs nothing."""
        is_paid = provider not in ("local", "groq") and not model.endswith(":free")
        return ModelMeter(self._cost_log, price_per_token, is_paid, model, provider, is_stop_deferred)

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

    def pinned_llm(
        self,
        *,
        api_key: str,
        model: str,
        cache: ResponseCache,
        base_url: str | None = None,
        backoff: float = pinned.BACKOFF_SECONDS,
    ) -> ChatClient:
        """A stage 2b client for one of the pinned models, reached through OpenRouter."""
        pin = PINS[model]
        routing = pin.routing()
        return ChatClient(
            base_url=self._route("openrouter", base_url, routing),
            api_key=api_key,
            model=model,
            routing=routing,
            meter=self._meter("openrouter", model, None, is_stop_deferred=True),
            pin=pin,
            cache=cache,
            backoff=backoff,
        )

    def listed_prices(self, api_key: str, model: str, base_url: str | None = None) -> ListedPrices:
        """The input and output price OpenRouter lists for the endpoint the model is pinned to; PinNotListed when it
        lists none (a different provider, or a different quantization)."""
        pin = PINS[model]
        url = f"{(base_url or DEFAULT_URLS['openrouter']).rstrip('/')}/models/{model}/endpoints"
        listed = _EndpointReply.model_validate(_send_json(url, api_key, required="data")).data.endpoints
        for endpoint in listed:
            if endpoint.provider_name == pin.provider and pin.quantization in (None, endpoint.quantization):
                return ListedPrices(prompt=endpoint.pricing.prompt, completion=endpoint.pricing.completion)
        raise PinNotListed(
            f"{model} has no listed endpoint on {pin.provider} ({pin.quantization or 'any quantization'})"
        )

    def credit(self, api_key: str, base_url: str | None = None) -> float:
        """The OpenRouter credit balance, read before and after a run for its record."""
        return read_credit(base_url or DEFAULT_URLS["openrouter"], api_key)
