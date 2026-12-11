"""RFC 6901 JSON Pointers into a parsed document."""

import re
from urllib.parse import unquote

from pydantic import JsonValue

_POINTER = re.compile(r"(/([^/~]|~[01])*)*")
_INDEX = re.compile(r"0|[1-9][0-9]*")


def escape(token: str) -> str:
    return token.replace("~", "~0").replace("/", "~1")


def unescape(token: str) -> str:
    return token.replace("~1", "/").replace("~0", "~")


def is_within(pointer: str, root: str) -> bool:
    """Whether the pointer is the root or names a node inside it."""
    return pointer == root or pointer.startswith(f"{root}/")


def read_pointer(text: str) -> str:
    """The RFC 6901 pointer of an argument: the text itself, or for a `#`-prefixed reference as written its URI-encoded
    fragment decoded."""
    return unquote(text[1:]) if text.startswith("#") else text


def resolve(document: JsonValue, pointer: str) -> JsonValue:
    """The node the pointer names. Raises LookupError when it is not a pointer or names no node."""
    if not _POINTER.fullmatch(pointer):
        raise LookupError(f"{pointer!r} is not a JSON Pointer")
    node = document
    for token in pointer.split("/")[1:]:
        token = unescape(token)
        if isinstance(node, dict) and token in node:
            node = node[token]
        elif isinstance(node, list) and _INDEX.fullmatch(token) and int(token) < len(node):
            node = node[int(token)]
        else:
            raise LookupError(f"{pointer} names no node")
    return node


def has_node(document: JsonValue, pointer: str) -> bool:
    try:
        resolve(document, pointer)
    except LookupError:
        return False
    return True


def read_reference(document: JsonValue, value: dict[str, JsonValue]) -> tuple[str, str, JsonValue] | None:
    """The `$ref` as written, the pointer it names and the node there, for an object that holds a local reference (one
    starting with `#`) that resolves; None for any other object, which is plain data."""
    ref = value.get("$ref")
    if not isinstance(ref, str) or not ref.startswith("#"):
        return None
    target = read_pointer(ref)
    try:
        return ref, target, resolve(document, target)
    except LookupError:
        return None


def follow_references(document: JsonValue, value: JsonValue) -> tuple[str | None, JsonValue] | None:
    """Where the chain of local references that `value` starts ends: the pointer there (None when `value` is not a
    reference) and the node, which is the last object that is no reference that resolves. None for a chain that leads
    back to a reference it has followed."""
    followed: set[str] = set()
    end = None
    while isinstance(value, dict) and (reference := read_reference(document, value)) is not None:
        _, end, value = reference
        if end in followed:
            return None
        followed.add(end)
    return end, value
