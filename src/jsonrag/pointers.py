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
