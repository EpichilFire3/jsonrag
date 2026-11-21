"""LLM endpoints (OpenRouter, Groq), the on-disk response cache, cost logging and the spend guard.

Keys are read from keys.env into this process only (common.read_key); they are never logged or written.
Cache key: sha256 of (endpoint, the full request body, repeat tag). The A/A repeat uses tag 'rep2', so it is
a cache-bypassing second sample of the same cell; the first sample uses tag 'rep1'.
Transport failures (network errors, 408/409/425/429/5xx) are retried with backoff; a reply that arrives is
never retried, whatever it contains.
"""
import json
import os
import threading
import time

import httpx

from common import CACHE, SUB, read_key, sha

OPENROUTER = "https://openrouter.ai/api/v1/chat/completions"
GROQ = "https://api.groq.com/openai/v1/chat/completions"
SPEND_CAP = 2.00
COSTS = os.path.join(SUB, "costs.tsv")
COST_HDR = "ts\tarm\ttask\trender\trep\trequested_model\tresolved_model\tprovider\tprompt_tokens\t" \
           "completion_tokens\treasoning_tokens\tcost_usd\tcached\n"

_lock = threading.Lock()
_spent = [None]


class SpendCapReached(Exception):
    pass


class DailyLimit(Exception):
    pass


class EndpointError(Exception):
    pass


def spent():
    with _lock:
        if _spent[0] is None:
            total = 0.0
            if os.path.exists(COSTS):
                for i, line in enumerate(open(COSTS)):
                    if i == 0:
                        continue
                    f = line.rstrip("\n").split("\t")
                    if f[12] == "0":
                        total += float(f[11] or 0)
            _spent[0] = total
        return _spent[0]


def log_cost(arm, task, render, rep, req_model, rec, cached):
    u = rec.get("usage") or {}
    rt = ((u.get("completion_tokens_details") or {}).get("reasoning_tokens")) or 0
    cost = float(u.get("cost") or 0.0)
    with _lock:
        new = not os.path.exists(COSTS)
        with open(COSTS, "a") as f:
            if new:
                f.write(COST_HDR)
            f.write("\t".join(str(x) for x in [
                time.strftime("%Y-%m-%dT%H:%M:%S"), arm, task, render, rep, req_model, rec.get("model"),
                rec.get("provider"), u.get("prompt_tokens"), u.get("completion_tokens"), rt,
                f"{cost:.8f}", int(cached)]) + "\n")
        if not cached and _spent[0] is not None:
            _spent[0] += cost


def build_body(arm, messages):
    body = {"model": arm["model"], "messages": messages, "temperature": 0, "seed": arm.get("seed", 20261109)}
    body.update(arm.get("params", {}))
    return body


def _cache_path(endpoint, body, rep):
    return os.path.join(CACHE, sha(json.dumps([endpoint, body, rep], sort_keys=True)) + ".json")


class Client:
    def __init__(self, arm):
        self.arm = arm
        self.endpoint = OPENROUTER if arm["endpoint"] == "openrouter" else GROQ
        key = read_key("OPENROUTER_API_KEY" if arm["endpoint"] == "openrouter" else "GROQ_API_KEY")
        if not key:
            raise EndpointError("key absent")
        self._http = httpx.Client(timeout=httpx.Timeout(180.0, connect=20.0),
                                  headers={"Authorization": "Bearer " + key,
                                           "Content-Type": "application/json"})
        del key
        self.paid = arm["endpoint"] == "openrouter" and not arm["model"].endswith(":free")
        self.rl = {}
        self.rl_lock = threading.Lock()

    def close(self):
        self._http.close()

    def _pace(self, est_tokens):
        """Groq: wait while the per-minute token window cannot take this request."""
        if self.arm["endpoint"] != "groq":
            return
        while True:
            with self.rl_lock:
                rem, reset_at = self.rl.get("tok", (None, 0))
            if rem is None or rem >= est_tokens or time.time() >= reset_at:
                return
            time.sleep(min(5.0, max(0.5, reset_at - time.time())))

    @staticmethod
    def _dur(s):
        """Parse Groq reset durations such as '7.66s', '2m59.56s', '120ms'."""
        if not s:
            return 0.0
        total, num = 0.0, ""
        i = 0
        while i < len(s):
            c = s[i]
            if c.isdigit() or c == ".":
                num += c
            elif s.startswith("ms", i):
                total += float(num or 0) / 1000
                num = ""
                i += 1
            elif c in "hms":
                total += float(num or 0) * {"h": 3600, "m": 60, "s": 1}[c]
                num = ""
            i += 1
        return total

    def call(self, messages, rep, est_tokens=0, bypass=False):
        body = build_body(self.arm, messages)
        path = _cache_path(self.endpoint, body, rep)
        if os.path.exists(path) and not bypass:
            rec = json.load(open(path))
            return rec, True
        if self.paid and spent() >= SPEND_CAP:
            raise SpendCapReached()
        delay = 5.0
        for attempt in range(8):
            self._pace(est_tokens)
            t0 = time.time()
            try:
                r = self._http.post(self.endpoint, json=body)
            except httpx.HTTPError as e:
                err = f"{type(e).__name__}"
                time.sleep(delay)
                delay = min(delay * 2, 120)
                continue
            if self.arm["endpoint"] == "groq":
                h = r.headers
                with self.rl_lock:
                    try:
                        self.rl["tok"] = (int(h.get("x-ratelimit-remaining-tokens")),
                                          time.time() + self._dur(h.get("x-ratelimit-reset-tokens")))
                    except (TypeError, ValueError):
                        pass
                    self.rl["req_remaining"] = h.get("x-ratelimit-remaining-requests")
                    self.rl["req_limit"] = h.get("x-ratelimit-limit-requests")
                    self.rl["tok_limit"] = h.get("x-ratelimit-limit-tokens")
            if r.status_code == 200:
                data = r.json()
                if "choices" not in data:
                    err = f"200 without choices: {str(data.get('error'))[:200]}"
                    time.sleep(delay)
                    delay = min(delay * 2, 120)
                    continue
                ch = data["choices"][0]
                msg = ch.get("message") or {}
                rec = {"model": data.get("model"), "provider": data.get("provider", "groq"),
                       "id": data.get("id"), "content": msg.get("content"),
                       "reasoning_present": bool(msg.get("reasoning") or msg.get("reasoning_details")),
                       "finish_reason": ch.get("finish_reason"),
                       "native_finish_reason": ch.get("native_finish_reason"),
                       "usage": data.get("usage"), "latency_s": round(time.time() - t0, 3),
                       "attempts": attempt + 1, "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}
                os.makedirs(CACHE, exist_ok=True)
                tmp = path + ".tmp"
                json.dump(rec, open(tmp, "w"))
                os.replace(tmp, path)
                return rec, False
            text = r.text[:400]
            if r.status_code == 429:
                if "per day" in text.lower() or "tpd" in text.lower() or "rpd" in text.lower():
                    raise DailyLimit(text[:300])
                ra = r.headers.get("retry-after")
                time.sleep(min(float(ra) if ra and ra.replace(".", "").isdigit() else delay, 120))
                delay = min(delay * 2, 120)
                err = f"429 {text[:200]}"
                continue
            if r.status_code in (408, 409, 425, 500, 502, 503, 504, 520, 522, 524, 529):
                err = f"{r.status_code} {text[:200]}"
                time.sleep(delay)
                delay = min(delay * 2, 120)
                continue
            raise EndpointError(f"{r.status_code} {text}")
        raise EndpointError(f"retries exhausted: {err}")


def credits():
    key = read_key("OPENROUTER_API_KEY")
    with httpx.Client(timeout=30) as c:
        r = c.get("https://openrouter.ai/api/v1/credits", headers={"Authorization": "Bearer " + key})
    del key
    r.raise_for_status()
    return r.json()["data"]
