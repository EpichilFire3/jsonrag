"""Renders of one operation unit, per experiments.md 2.1 (P2-assembly definitions).

Reference policy (X):
  pointers     no expansion: local $refs stay as {"$ref": "#/..."}.
  inline-stub  full inline of every local $ref; a ref already on the current expansion path (a revisit
               on a cycle) becomes {"$circular": "<pointer>"}.
Serialisation (T):
  minified     json.dumps, separators (",", ":"), ensure_ascii False.
  pretty       json.dumps, indent 2, ensure_ascii False.
  compact      lossless compact text (see compact_dumps); round-trips to the same data via compact_loads.

The four renders of the card: pointers-minified, stub-minified, stub-pretty, stub-compact.
"""
import json
import re

from common import ptr_get

RENDERS = ("pointers-minified", "stub-minified", "stub-pretty", "stub-compact")
MAX_NODES = 2_000_000


class TooLarge(Exception):
    pass


def inline_stub(doc, node):
    count = [0]

    def walk(n, stack):
        count[0] += 1
        if count[0] > MAX_NODES:
            raise TooLarge()
        if isinstance(n, dict):
            ref = n.get("$ref")
            if isinstance(ref, str) and ref.startswith("#"):
                if ref in stack:
                    return {"$circular": ref}
                target = ptr_get(doc, ref)
                out = walk(target, stack + (ref,))
                siblings = {k: v for k, v in n.items() if k != "$ref"}
                if siblings and isinstance(out, dict):
                    out = dict(out)
                    for k, v in siblings.items():
                        if k not in out:
                            out[k] = walk(v, stack)
                return out
            return {k: walk(v, stack) for k, v in n.items()}
        if isinstance(n, list):
            return [walk(v, stack) for v in n]
        return n

    return walk(node, ())


# ---- compact -------------------------------------------------------------------------------------------------
# A TSCG-inspired lossless notation: JSON structure without the quotes. Keys and string values are written
# bare when that is unambiguous (no structural character, no quote or backslash, no leading or trailing
# space, no newline, and not readable as a number, true, false or null); otherwise they are JSON-quoted.

_STRUCT = set('{}[],:"\\\n\r\t')
_NUM = re.compile(r"^-?(0|[1-9]\d*)(\.\d+)?([eE][+-]?\d+)?$")


def _bare_ok(s):
    if not s or s != s.strip():
        return False
    if any(c in _STRUCT for c in s):
        return False
    if s in ("true", "false", "null") or _NUM.match(s):
        return False
    return True


def _cstr(s):
    return s if _bare_ok(s) else json.dumps(s, ensure_ascii=False)


def compact_dumps(v):
    if isinstance(v, dict):
        return "{" + ",".join(_cstr(str(k)) + ":" + compact_dumps(x) for k, x in v.items()) + "}"
    if isinstance(v, list):
        return "[" + ",".join(compact_dumps(x) for x in v) + "]"
    if isinstance(v, str):
        return _cstr(v)
    return json.dumps(v, ensure_ascii=False)


def compact_loads(text):
    pos = [0]
    dec = json.JSONDecoder()

    def peek():
        return text[pos[0]] if pos[0] < len(text) else ""

    def scalar(as_key):
        if peek() == '"':
            val, end = dec.raw_decode(text, pos[0])
            pos[0] = end
            return val
        start = pos[0]
        while pos[0] < len(text) and text[pos[0]] not in "{}[],:":
            pos[0] += 1
        tok = text[start:pos[0]]
        if as_key:
            return tok
        if tok == "true":
            return True
        if tok == "false":
            return False
        if tok == "null":
            return None
        if _NUM.match(tok):
            return json.loads(tok)
        return tok

    def value():
        c = peek()
        if c == "{":
            pos[0] += 1
            out = {}
            if peek() == "}":
                pos[0] += 1
                return out
            while True:
                k = scalar(True)
                assert peek() == ":", f"expected ':' at {pos[0]}"
                pos[0] += 1
                out[k] = value()
                c = peek()
                pos[0] += 1
                if c == "}":
                    return out
                assert c == ",", f"expected ',' at {pos[0]}"
        if c == "[":
            pos[0] += 1
            out = []
            if peek() == "]":
                pos[0] += 1
                return out
            while True:
                out.append(value())
                c = peek()
                pos[0] += 1
                if c == "]":
                    return out
                assert c == ",", f"expected ',' at {pos[0]}"
        return scalar(False)

    v = value()
    assert pos[0] == len(text), "trailing data"
    return v


def _num_normalise(v):
    """Compare data modulo int/float identity (json round-trips 1.0 as 1.0, compact likewise)."""
    if isinstance(v, dict):
        return {str(k): _num_normalise(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_num_normalise(x) for x in v]
    return v


def render(doc, unit, name):
    policy, fmt = name.split("-")
    data = unit if policy == "pointers" else inline_stub(doc, unit)
    if fmt == "minified":
        return json.dumps(data, separators=(",", ":"), ensure_ascii=False, default=str)
    if fmt == "pretty":
        return json.dumps(data, indent=2, ensure_ascii=False, default=str)
    if fmt == "compact":
        return compact_dumps(json.loads(json.dumps(data, default=str)))
    raise ValueError(name)


def roundtrip_ok(doc, unit, name, text):
    """Correctness of a render: parses back to the same data as the policy's output."""
    policy, fmt = name.split("-")
    data = unit if policy == "pointers" else inline_stub(doc, unit)
    data = json.loads(json.dumps(data, default=str))
    back = compact_loads(text) if fmt == "compact" else json.loads(text)
    return _num_normalise(back) == _num_normalise(data)


def leftover_refs(node):
    """Local $refs remaining in an inline-stub render (must be zero) and $circular markers."""
    refs, circ = [], []

    def walk(n):
        if isinstance(n, dict):
            if isinstance(n.get("$ref"), str) and n["$ref"].startswith("#"):
                refs.append(n["$ref"])
            if "$circular" in n:
                circ.append(n["$circular"])
            for v in n.values():
                walk(v)
        elif isinstance(n, list):
            for v in n:
                walk(v)

    walk(node)
    return refs, circ
