"""The tests call no hosted endpoint (ticket criterion 10). conftest.py's no_hosted_endpoint guard
runs around every test in this directory and refuses each IPv4 and IPv6 connection, so a retriever or
embedder that reached a hosted endpoint fails the test that made it reach. This test shows the guard
refuses. 192.0.2.1 is a documentation address, routed nowhere; the timeout bounds the test if the
guard were absent.
"""

import socket

import pytest


def test_network_guard_refuses_a_connection_off_this_machine(no_hosted_endpoint):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(1.0)
        with pytest.raises(no_hosted_endpoint, match="hosted endpoint"):
            sock.connect(("192.0.2.1", 443))
