"""The OpenAI-compatible HTTP embedder and the one request routine every remote call shares."""
import json
import random
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from typing import Literal, Protocol

import numpy as np
from pydantic import BaseModel, JsonValue

from jsonrag.contracts import Frozen, InputMode
from jsonrag.protocols import Embedder, Vectors

ATTEMPTS = 5
BACKOFF_SECONDS = 1.0
TIMEOUT_SECONDS = 120.0


class ProviderError(Exception):
    """The provider's own answer, kept whole: a failed cell reports it verbatim."""

    def __init__(self, status: int, body: str):
        super().__init__(f"HTTP {status}: {body}")
        self.status = status
        self.body = body


class SpendMeter(Protocol):
    def check(self) -> None:
        """Raises when the spend cap is already reached; called before each call is sent."""
        ...

    def record(self, cost: float | None, tokens: int) -> None:
        """Logs one paid call from its reply: usage.cost, None when the reply has none, and the
        usage's total tokens. Raises when the logged total has reached the cap."""
        ...


class ProviderPreferences(Frozen):
    """OpenRouter's provider routing, sent as the request's "provider" object. An empty one states
    that no preference is given."""

    data_collection: Literal["allow", "deny"] | None = None


class _Usage(BaseModel):
    cost: float | None = None
    total_tokens: int = 0


class _Priced(BaseModel):
    usage: _Usage | None = None


class _Item(BaseModel):
    index: int
    embedding: list[float]


class _Embeddings(BaseModel):
    data: list[_Item]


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


def _send_json(
    url: str,
    api_key: str,
    body: Mapping[str, JsonValue] | None = None,
    meter: SpendMeter | None = None,
    backoff: float = BACKOFF_SECONDS,
) -> dict[str, JsonValue]:
    """POST body as JSON, or GET when body is None. HTTP 429 and 5xx are retried with doubling
    jittered backoff, ATTEMPTS tries in all; any other failure raises at once."""
    if meter:
        meter.check()
    request = urllib.request.Request(
        url,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    attempt = 0
    while True:
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                payload: dict[str, JsonValue] = json.load(response)
        except urllib.error.HTTPError as error:
            attempt += 1
            if (error.code != 429 and error.code < 500) or attempt == ATTEMPTS:
                raise ProviderError(error.code, error.read().decode(errors="replace")) from error
            time.sleep(backoff * 2 ** (attempt - 1) * random.uniform(0.5, 1.5))
        else:
            if meter:
                usage = _Priced.model_validate(payload).usage or _Usage()
                meter.record(usage.cost, usage.total_tokens)
            return payload


class HttpEmbedder(Embedder):
    """An OpenAI-compatible /embeddings endpoint. routing has no default: a caller states where
    the provider may send the content, an empty ProviderPreferences included."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        revision: str,
        input_limit: int,
        prefixes: Mapping[InputMode, str],
        token_counter: Callable[[str], int],
        routing: ProviderPreferences,
        meter: SpendMeter | None = None,
        backoff: float = BACKOFF_SECONDS,
    ):
        """token_counter counts one text in the model's own tokenizer, special tokens included."""
        self._url = f"{base_url.rstrip('/')}/embeddings"
        self._api_key = api_key
        self._model = model
        self._revision = revision
        self._input_limit = input_limit
        self._prefixes = prefixes
        self._token_counter = token_counter
        self._routing = routing
        self._meter = meter
        self._backoff = backoff

    @property
    def model(self) -> str:
        return self._model

    @property
    def revision(self) -> str:
        return self._revision

    @property
    def input_limit(self) -> int:
        return self._input_limit

    def count_tokens(self, texts: Sequence[str], mode: InputMode) -> list[int]:
        return [self._token_counter(f"{self._prefixes[mode]}{text}") for text in texts]

    def embed(self, texts: Sequence[str], mode: InputMode) -> Vectors:
        body: dict[str, JsonValue] = {
            "model": self._model,
            "input": [f"{self._prefixes[mode]}{text}" for text in texts],
        }
        if self._routing.model_fields_set:
            body["provider"] = self._routing.model_dump(mode="json", exclude_none=True)
        payload = _send_json(self._url, self._api_key, body, self._meter, self._backoff)
        items = sorted(_Embeddings.model_validate(payload).data, key=lambda item: item.index)
        return np.array([item.embedding for item in items], dtype=np.float32)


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
    reply = _CreditReply.model_validate(_send_json(f"{base_url.rstrip('/')}/credits", api_key))
    return reply.data.total_credits - reply.data.total_usage
