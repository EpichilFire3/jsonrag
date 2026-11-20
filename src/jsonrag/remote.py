"""The OpenAI-compatible HTTP embedder and the one request routine every remote call shares."""
import http.client
import json
import math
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


class RetriesExhausted(ProviderError):
    """A transient failure that used all its attempts, as opposed to one that failed the call at once."""


class SpendMeter(Protocol):
    def check(self) -> None:
        """Raises when the spend cap is already reached; called before each call is sent."""
        ...

    def record(self, cost: float | None, tokens: int, model: str | None = None, provider: str | None = None) -> None:
        """Logs one paid call from its reply: usage.cost, None when the reply has none, the usage's
        total tokens, and the model and provider the reply reports, None when it names none. Raises
        when the logged total has reached the cap."""
        ...


class ProviderPreferences(Frozen):
    """OpenRouter's provider routing, sent as the request's "provider" object. An empty one states
    that no preference is given."""

    data_collection: Literal["allow", "deny"] | None = None
    order: tuple[str, ...] | None = None
    allow_fallbacks: bool | None = None
    require_parameters: bool | None = None
    quantizations: tuple[str, ...] | None = None


class _Usage(BaseModel):
    cost: float | None = None
    total_tokens: int = 0


class _Priced(BaseModel):
    usage: _Usage | None = None
    model: str | None = None
    provider: str | None = None


class _Item(BaseModel):
    index: int
    embedding: list[float]


class _Embeddings(BaseModel):
    data: list[_Item]


Attempt = Literal["start", "end"]


def _read_before(response: http.client.HTTPResponse, expires: float) -> str:
    """The body, read in chunks: a reply that trickles in must not hold an attempt open past its deadline, which a
    single read would let it. A body that ends short of its declared length is an IncompleteRead, as a whole read
    makes it. The deadline is a TimeoutError, an OSError, so a transport error."""
    chunks: list[bytes] = []
    # read1 returns after one receive, so a drip of bytes is seen between chunks; read waits to fill the chunk. The
    # tests' stand-in for urlopen's response offers read alone.
    read = getattr(response, "read1", response.read)
    while chunk := read(65536):
        chunks.append(chunk)
        if time.monotonic() > expires:
            raise TimeoutError("the reply did not finish before the attempt's deadline")
    if response.length:
        raise http.client.IncompleteRead(b"".join(chunks), response.length)
    return b"".join(chunks).decode()


def _send_json(
    url: str,
    api_key: str,
    body: Mapping[str, JsonValue] | None = None,
    meter: SpendMeter | None = None,
    backoff: float = BACKOFF_SECONDS,
    required: str | None = None,
    attempts: int = ATTEMPTS,
    also_retried: frozenset[int] = frozenset(),
    is_reply: Callable[[dict[str, JsonValue]], bool] = lambda payload: True,
    max_backoff: float = math.inf,
    jitter: bool = True,
    deadline: float = math.inf,
    on_attempt: Callable[[Attempt], None] = lambda event: None,
) -> dict[str, JsonValue]:
    """POST body as JSON, or GET when body is None. HTTP 429, 5xx and the statuses in also_retried, a connection that
    drops, times out or is refused, a reply cut short or not JSON, a 200 reply whose required key is missing or empty,
    and a 200 reply is_reply refuses are retried with doubling backoff, jittered unless jitter is False, each wait at most max_backoff,
    `attempts` tries in all, the last failure raising RetriesExhausted; any other 4xx raises ProviderError at once.
    A failure with no HTTP status raises with status 0; a reply that came with a status keeps it.
    Each attempt has `deadline` seconds of wall clock, and one that overruns is a transport error. on_attempt is
    called as each attempt starts and as it ends, the backoff wait after it not included.
    Every reply that carries the required key is metered, one is_reply refuses included, since the provider
    billed it: one without usage raises MissingCost.
    A deferred stop is raised before the next attempt, not after the attempt that reached the cap."""
    if meter:
        meter.check()
    request = urllib.request.Request(
        url,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    attempt = 0
    while True:
        attempt += 1
        on_attempt("start")
        cause: Exception | None = None
        status, text = 0, ""
        try:
            expires = time.monotonic() + deadline
            with urllib.request.urlopen(request, timeout=min(TIMEOUT_SECONDS, deadline)) as response:
                status = response.status
                try:
                    text = _read_before(response, expires)
                except http.client.IncompleteRead as cut:
                    text = cut.partial.decode(errors="replace")
                    raise
            payload = json.loads(text)
            if not isinstance(payload, dict):
                raise TypeError("reply is not a JSON object")
        except urllib.error.HTTPError as error:
            status, cause = error.code, error
            try:
                text = error.read().decode(errors="replace")
            except http.client.IncompleteRead as cut:
                sent = cut.partial.decode(errors="replace")
                text = f"{sent}\n{cut}" if sent else str(cut)
            except (OSError, http.client.HTTPException):
                text = str(error)
            if status != 429 and status < 500 and status not in also_retried:
                on_attempt("end")
                raise ProviderError(status, text) from error
        except (OSError, http.client.HTTPException, ValueError, TypeError) as error:
            text = f"{text}\n{error}" if text else str(error)
            cause = error
        else:
            if not required or payload.get(required):
                if meter:
                    priced = _Priced.model_validate(payload)
                    usage = priced.usage or _Usage()
                    meter.record(usage.cost, usage.total_tokens, priced.model, priced.provider)
                if is_reply(payload):
                    on_attempt("end")
                    return payload
        on_attempt("end")
        if meter:
            meter.check()
        if attempt == attempts:
            raise RetriesExhausted(status, text) from cause
        wait = backoff * 2 ** (attempt - 1) * (random.uniform(0.5, 1.5) if jitter else 1)
        time.sleep(min(wait, max_backoff))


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
        payload = _send_json(self._url, self._api_key, body, self._meter, self._backoff, required="data")
        items = sorted(_Embeddings.model_validate(payload).data, key=lambda item: item.index)
        return np.array([item.embedding for item in items], dtype=np.float32)
