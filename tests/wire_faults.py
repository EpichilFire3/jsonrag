"""The loopback wire-fault endpoint shared by the remote-client tests: the embedder's transport-fault retries
(tests/remote/test_transport_fault_retries.py) and the pinned stage 2b calls (tests/remote/test_pinned_call_retries.py).

The provider stub in tests/conftest.py always answers whole, so a test that needs a fault on the wire scripts this
endpoint instead. It takes the next scripted action for each connection it accepts, counts each connection as one
attempt, and answers an unscripted attempt 418 so that an attempt no test planned for shows up in the assertion.

tests/conftest.py builds started endpoints through its `faulty_endpoint` fixture. A test file imports the actions
below by name for its parametrize tables, which are built before any fixture runs.
"""

import http
import re
import socket
import socketserver
import struct
import threading
from collections import deque


def reply(status, body, *, declared=None):
    """The bytes of one HTTP reply; declared states a Content-Length other than the body's own."""
    length = len(body) if declared is None else declared
    head = (
        f"HTTP/1.1 {status} {http.HTTPStatus(status).phrase}\r\n"
        "Content-Type: application/json\r\n"
        f"Content-Length: {length}\r\n"
        "Connection: close\r\n\r\n"
    )
    return head.encode() + body


def read_request(connection):
    """Read one whole HTTP request, so that what follows is seen as a reply to it."""
    received = b""
    while b"\r\n\r\n" not in received:
        chunk = connection.recv(65536)
        if not chunk:
            return
        received += chunk
    head, _, body = received.partition(b"\r\n\r\n")
    match = re.search(rb"(?i)content-length:\s*(\d+)", head)
    length = int(match[1]) if match else 0
    while len(body) < length:
        chunk = connection.recv(65536)
        if not chunk:
            return
        body += chunk


def drop_on_accept(connection):
    connection.close()


def drop_after_request(connection):
    read_request(connection)
    connection.close()


def reset_after_request(connection):
    read_request(connection)
    connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
    connection.close()


def send(raw):
    """Answer the request with raw bytes, then close the connection."""

    def action(connection):
        read_request(connection)
        connection.sendall(raw)

    return action


UNSCRIPTED = send(reply(418, b'{"error": "no answer scripted for this attempt"}'))


class _Listener(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True
    block_on_close = False


class _Handler(socketserver.BaseRequestHandler):
    def handle(self):
        self.server.endpoint.serve(self.request)


class FaultyEndpoint:
    """A loopback endpoint that takes the next scripted action for each connection it accepts."""

    def __init__(self, script):
        self.attempts = 0
        self._script = deque(script)
        self._lock = threading.Lock()
        self._server = _Listener(("127.0.0.1", 0), _Handler)
        self._server.endpoint = self
        self._thread = threading.Thread(target=lambda: self._server.serve_forever(poll_interval=0.01), daemon=True)
        self.base_url = f"http://127.0.0.1:{self._server.server_address[1]}/api/v1"

    def start(self):
        self._thread.start()

    def stop(self):
        self._server.shutdown()
        self._server.server_close()
        self._thread.join()

    def serve(self, connection):
        with self._lock:
            self.attempts += 1
            action = self._script.popleft() if self._script else UNSCRIPTED
        connection.settimeout(10.0)
        try:
            action(connection)
        except OSError:
            return


def closed_port_url():
    """A loopback address nothing listens on: a provider that is down."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    return f"http://127.0.0.1:{port}/api/v1"
