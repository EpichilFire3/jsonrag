"""The repair parser: the JSON object a model's reply holds, read in five steps, each tried only when the reading before
it fails to parse.

A copy of the experiment record's (p3_agent.second_reading.read_reply, with p2_assembly's append_closers and phase 0's
parse) with one change: the key step 2 looks for is the caller's argument, where P3's was `requests`. The product never
imports an experiment.
"""

import json
import re
from typing import Literal

Reading = Literal[
    "as sent", "extracted", "closed", "closer inserted", "quoted", "unparseable", "prose only", "no reply"
]

PAIRS = {"{": "}", "[": "]"}
DECODER = json.JSONDecoder()
# An object opener: a brace in prose ("/render/{renderId}") is not one.
JSON_START = re.compile(r'\{\s*["}]')
FENCE = re.compile(r"^```[A-Za-z0-9_-]*\s*\n(.*)\n```$", re.DOTALL)
# A bare placeholder in a value position (after ":", "[" or ","), up to the next ",", "}" or "]".
BARE = re.compile(r'([:\[,]\s*)(<[^<>"\n]+>|\{[A-Za-z_][\w.\-]*\}|[A-Za-z_][\w.\-]*)(?=\s*[,}\]])')


def _is_object(text: str) -> bool:
    try:
        return isinstance(json.loads(text), dict)
    except (ValueError, RecursionError):
        return False


def _is_sent_object(reply: str) -> bool:
    """The whole reply is one JSON object, one surrounding fence stripped."""
    text = reply.strip()
    if fenced := FENCE.match(text):
        text = fenced.group(1).strip()
    return _is_object(text)


def append_closers(text: str) -> str:
    """The text with the brackets it leaves open closed at its very end, nothing else added. A text that is cut inside a
    string, or whose brackets do not nest, is returned as it is: closing them would be a guess."""
    open_closers: list[str] = []
    in_string = is_escaped = False
    for char in text:
        if in_string:
            if is_escaped:
                is_escaped = False
            elif char == "\\":
                is_escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char in PAIRS:
            open_closers.append(PAIRS[char])
        elif char in "}]" and (not open_closers or open_closers.pop() != char):
            return text
    return text if in_string else text + "".join(reversed(open_closers))


def insert_closers(text: str) -> str:
    """The text from its first bracket to where that bracket closes, each missing closer inserted before a closer that
    does not match the open bracket, and what is still open closed at the end; strings are respected."""
    out: list[str] = []
    stack: list[str] = []
    in_string = escaped = False
    for ch in text:
        if in_string:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch in PAIRS:
            stack.append(PAIRS[ch])
        elif ch in "}]":
            while stack and stack[-1] != ch:
                out.append(stack.pop())
            if not stack:
                break  # a closer with nothing open: the object ended
            stack.pop()
        out.append(ch)
        if not stack and ch in "}]":
            break
    return "".join(out) + "".join(reversed(stack))


def quote_bare(text: str) -> str:
    """The text with each bare placeholder in a value position quoted; strings are left as they are."""
    out, start, in_string, escaped = [], 0, False, False
    pieces: list[tuple[bool, str]] = []  # (inside a string, text)
    for i, ch in enumerate(text):
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                pieces.append((True, text[start : i + 1]))
                start, in_string = i + 1, False
        elif ch == '"':
            pieces.append((False, text[start:i]))
            start, in_string = i, True
    pieces.append((in_string, text[start:]))

    def quote(match: re.Match[str]) -> str:
        token = match.group(2)
        return match.group(0) if token in ("true", "false", "null") else match.group(1) + json.dumps(token)

    for is_string, piece in pieces:
        out.append(piece if is_string else BARE.sub(quote, piece))
    return "".join(out)


def _find_holding(reply: str, starts: list[int], key: str) -> str | None:
    """The first object of the reply, from an object opener, that holds the key, written as JSON."""
    for start in starts:
        try:
            value, _ = DECODER.raw_decode(reply[start:])
            if isinstance(value, dict) and key in value:
                return json.dumps(value)
        except (ValueError, RecursionError):
            continue
    return None


def read_reply(reply: str | None, key: str | None = None) -> tuple[str | None, Reading]:
    """The text read from a reply, and how it was read. Never raises. The text is None for no reply, the reply as sent
    for as sent, prose only and unparseable, and otherwise the reading that parsed. `key` is what step 2 looks for when
    the text from the first object opener to the last `}` does not parse: the first object holding it."""
    if reply is None:
        return None, "no reply"
    if _is_sent_object(reply):
        return reply, "as sent"
    starts = [match.start() for match in JSON_START.finditer(reply)]
    if not starts:
        return reply, "prose only"
    end = reply.rfind("}")
    text = reply[starts[0] : end + 1] if end > starts[0] else reply[starts[0] :]
    if _is_object(text):
        return text, "extracted"
    if key is not None and (found := _find_holding(reply, starts, key)) is not None:
        return found, "extracted"
    if _is_object(closed := append_closers(text)):
        return closed, "closed"
    if _is_object(inserted := insert_closers(text)):
        return inserted, "closer inserted"
    quoted = quote_bare(text)
    for candidate in (quoted, append_closers(quoted), insert_closers(quoted)):
        if _is_object(candidate):
            return candidate, "quoted"
    return reply, "unparseable"
