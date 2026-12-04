"""The one place a remote embedder or LLM client is constructed for a run: every
client passes the routing guard and writes to the run's cost log."""

import time
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, JsonValue, ValidationError

from jsonrag.contracts import Frozen, InputMode
from jsonrag.remote import (
    BACKOFF_SECONDS,
    Attempt,
    HttpEmbedder,
    ProviderError,
    ProviderPreferences,
    RetriesExhausted,
    SpendMeter,
    _send_json,
)
from jsonrag.stage_limits import paid_call
from jsonrag_eval import pinned
from jsonrag_eval.pinned import (
    PINS,
    Completion,
    OffPinProvider,
    Pin,
    ResponseCache,
    RunPaused,
    ToolCall,
    ToolCallRejected,
    Usage,
)
from jsonrag_eval.routing import (
    DATA_CLASSES,
    DEFAULT_URLS,
    DataClass,
    Provider,
    Workload,
    check_route,
)
from jsonrag_eval.spend import CostLog, ModelMeter, SpendCapReached


class ChatMessage(Frozen):
    """One turn. An assistant turn that called tools carries them, and a tool turn answers one by its call id."""

    role: Literal["system", "user", "assistant", "tool"]
    content: str
    tool_calls: tuple[ToolCall, ...] | None = None
    tool_call_id: str | None = None

    def to_wire(self) -> dict[str, JsonValue]:
        wire: dict[str, JsonValue] = {"role": self.role, "content": self.content}
        if self.tool_calls:
            wire["tool_calls"] = [
                {"id": call.id, "type": "function", "function": {"name": call.name, "arguments": call.arguments}}
                for call in self.tool_calls
            ]
        if self.tool_call_id is not None:
            wire["tool_call_id"] = self.tool_call_id
        return wire


class ToolSpec(Frozen):
    """One function the model may call, its parameters a JSON Schema object."""

    name: str
    description: str
    parameters: Mapping[str, JsonValue]

    def to_wire(self) -> dict[str, JsonValue]:
        function = {"name": self.name, "description": self.description, "parameters": dict(self.parameters)}
        return {"type": "function", "function": function}


class _WireFunction(BaseModel):
    name: str
    arguments: str


class _WireCall(BaseModel):
    id: str
    function: _WireFunction


class _Reply(BaseModel):
    content: str | None = None
    tool_calls: list[_WireCall] | None = None


class _Choice(BaseModel):
    message: _Reply
    finish_reason: str | None = None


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
        on_attempt: Callable[[Attempt], None] = lambda event: None,
        settings: Mapping[str, JsonValue] = pinned.SETTINGS,
        is_provider_strict: bool = False,
    ):
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self._api_key = api_key
        self._model = model
        self._routing = routing
        self._meter = meter
        self._pin = pin
        self._cache = cache
        self._backoff = backoff
        self._on_attempt = on_attempt
        self._settings = settings
        self._is_provider_strict = is_provider_strict
        # Output tokens the last call's reply billed, reasoning included; None for a reply answered from the cache.
        self.output_tokens: int | None = None

    def complete(self, messages: Sequence[ChatMessage]) -> Completion:
        """The reply's content with the model and provider that served it, whether sent now or answered from the
        cache, and its usage."""
        reply = self.call(messages)
        return Completion(content=reply.content, model=reply.model, provider=reply.provider, usage=reply.usage)

    def call(self, messages: Sequence[ChatMessage], tag: str = "", tools: Sequence[ToolSpec] = ()) -> Completion:
        """The call's whole record, sent now or answered from the cache. A tag keeps a call that repeats another's
        request apart in the cache; it is not sent. A strict client raises OffPinProvider for a reply served by
        another provider than the pin's, before the reply is cached."""
        self.output_tokens = None
        body: dict[str, JsonValue] = {
            "model": self._model,
            "messages": [message.to_wire() for message in messages],
        }
        if tools:
            body["tools"] = [tool.to_wire() for tool in tools]
        if self._pin:
            body |= self._settings | {"reasoning": dict(self._pin.reasoning)}
        if self._routing.model_fields_set:
            body["provider"] = self._routing.model_dump(mode="json", exclude_none=True)
        if self._cache and (cached := self._cache.get(self._url, body, tag)) is not None:
            return cached.model_copy(update={"from_cache": True})
        with paid_call():  # a stage limit never interrupts between the provider billing the request and the cache
            return self._send(body, tag)

    def _send(self, body: dict[str, JsonValue], tag: str) -> Completion:
        """Sends the request and caches the reply (the second half of `call`)."""
        sent_at = datetime.now(UTC).isoformat(timespec="seconds")
        started = time.monotonic()
        attempts = 0
        held: Exception | None = None  # a stop the callback raised as an attempt ended, raised once the reply is cached

        def count_attempt(event: Attempt) -> None:
            nonlocal attempts, held
            if event == "start":
                if held is not None:
                    raise held
                attempts += 1
                self._on_attempt(event)
                return
            try:
                self._on_attempt(event)
            except Exception as stop:  # noqa: BLE001 - any stop the caller raises, held and re-raised below
                held = stop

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
                    deadline=pinned.ATTEMPT_DEADLINE_SECONDS,
                    on_attempt=count_attempt,
                )
            else:
                payload = _send_json(self._url, self._api_key, body, self._meter, on_attempt=count_attempt)
        except (RetriesExhausted, ProviderError, SpendCapReached) as error:
            if error is held:
                raise
            if held is not None:
                raise held from error  # a held stop wins over whatever else ended the call
            if (
                self._is_provider_strict
                and isinstance(error, ProviderError)
                and any(words in error.body for words in pinned.TOOL_CALL_REJECTIONS)
            ):
                raise ToolCallRejected(self._model, self._pin.provider if self._pin else "", error) from error
            if isinstance(error, RetriesExhausted) and self._pin:
                raise RunPaused(self._model, self._pin.provider, error) from error
            raise
        reply = _Completion.model_validate(payload)
        if self._pin and self._is_provider_strict and reply.provider != self._pin.provider:
            raise OffPinProvider(self._model, self._pin.provider, reply.provider)
        self.output_tokens = reply.usage.completion_tokens if reply.usage else None
        completion = _write_completion(reply, sent_at, time.monotonic() - started, attempts)
        if self._cache:
            self._cache.put(self._url, body, completion, tag)
        if held is not None:
            raise held
        return completion


def _write_completion(reply: _Completion, sent_at: str, duration_seconds: float, attempts: int) -> Completion:
    """The reply's first choice, with its usage and when and how long it took to get."""
    usage = reply.usage
    return Completion(
        content=reply.choices[0].message.content or "",
        tool_calls=tuple(
            ToolCall(id=call.id, name=call.function.name, arguments=call.function.arguments)
            for call in reply.choices[0].message.tool_calls or ()
        ),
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
        finish_reason=reply.choices[0].finish_reason,
        sent_at=sent_at,
        duration_seconds=duration_seconds,
        attempts=attempts,
    )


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
        on_attempt: Callable[[Attempt], None] = lambda event: None,
        is_agent: bool = False,
        pin: Pin | None = None,
    ) -> ChatClient:
        """A stage 2b client for one of the pinned models, reached through OpenRouter. on_attempt is called as each
        attempt of a call starts and ends. An agent client sends max_tokens 4,096 and refuses a reply from any other
        provider than the pin's. `pin` overrides the model's entry in PINS for a phase that pins it elsewhere."""
        pin = pin or PINS[model]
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
            on_attempt=on_attempt,
            settings=pinned.AGENT_SETTINGS if is_agent else pinned.SETTINGS,
            is_provider_strict=is_agent,
        )

    def listed_prices(
        self, api_key: str, model: str, base_url: str | None = None, pin: Pin | None = None
    ) -> ListedPrices:
        """The input and output price OpenRouter lists for the endpoint the model is pinned to (`pin`, else its entry
        in PINS); PinNotListed when it lists none (a different provider, or a different quantization)."""
        pin = pin or PINS[model]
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
