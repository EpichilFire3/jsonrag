"""The bounded no-spend preflight (.epf3/spec/p3-agent-card.md, requirements 40 and 51; ticket #99 criteria 3 and 4).

Before any paid call an offline preflight runs every step with network refused and no spend. Each step has a fixed
bound, 60 seconds unless the card names another; a step over its bound fails the preflight by name, and a failed
step prevents the first paid call. A step that opens a connection off this machine's loopback is refused and fails.

A step is the test's own work: it sets the test's clock to the time it takes and reports progress, or reports none
and takes one long step, which the watchdog ends. One second either side of a bound is tested, not the bound itself:
"over its bound" does not say whether equality fails. The off-machine cases dial documentation addresses (192.0.2.1,
2001:db8::1) as P2's preflight tests do, so a guard that let the connection through would send one packet to an
address no host answers and fail on a socket error or the two-second timeout, never reach a provider.
"""

import re
import socket

import pytest

from jsonrag.preflight import PreflightFailed, PreflightStep, is_loopback, run_preflight

# Long enough that only the watchdog ends it early, at its default poll: an unbroken step of pure-Python work.
LONG_STEP = 300_000_000


def take(clock, seconds, stage):
    """The work of a step that takes `seconds` on the clock and then reports progress."""

    def work(progress):
        clock.now += seconds
        progress(stage)

    return work


def take_a_long_step(clock, seconds):
    """The work of a step that moves the clock by `seconds` and then takes one long step, reporting nothing."""

    def work(progress):
        clock.now += seconds
        total = 0
        for step in range(LONG_STEP):
            total += step

    return work


def connect_to(family, host, port):
    """The work of a step that opens one connection to host and port."""

    def work(progress):
        with socket.socket(family, socket.SOCK_STREAM) as sock:
            sock.settimeout(2.0)
            sock.connect((host, port))

    return work


@pytest.mark.parametrize(
    ("seconds", "bound"),
    [
        pytest.param(59.0, {}, id="default-bound-at-59-seconds"),
        pytest.param(100.0, {"bound_seconds": 120.0}, id="named-bound-120-at-100-seconds"),
    ],
)
def test_preflight_step_within_its_bound_passes(clock, seconds, bound):
    step = PreflightStep(name="worst-case render", work=take(clock, seconds, "worst-case render"), **bound)
    times = run_preflight([step], clock=clock)
    assert [time.step for time in times] == ["worst-case render"]


@pytest.mark.parametrize(
    ("seconds", "bound"),
    [
        pytest.param(61.0, {}, id="default-bound-at-61-seconds"),
        pytest.param(121.0, {"bound_seconds": 120.0}, id="named-bound-120-at-121-seconds"),
    ],
)
def test_preflight_step_over_its_bound_fails_naming_the_step(clock, seconds, bound):
    step = PreflightStep(name="worst-case render", work=take(clock, seconds, "worst-case render"), **bound)
    with pytest.raises(PreflightFailed, match=re.escape("worst-case render")):
        run_preflight([step], clock=clock)


def test_preflight_step_that_makes_no_progress_call_fails_over_its_bound(clock):
    step = PreflightStep(name="largest list build", work=take_a_long_step(clock, 61.0))
    with pytest.raises(PreflightFailed, match=re.escape("largest list build")):
        run_preflight([step], clock=clock)


def test_preflight_runs_no_step_after_one_over_its_bound(clock):
    ran = []

    def later_step(progress):
        ran.append("token count")
        progress("token count")

    steps = [
        PreflightStep(name="worst-case render", work=take(clock, 61.0, "worst-case render")),
        PreflightStep(name="token count", work=later_step),
    ]
    with pytest.raises(PreflightFailed, match=re.escape("worst-case render")):
        run_preflight(steps, clock=clock)
    assert ran == []


def test_preflight_returns_the_steps_it_timed_in_order(clock):
    steps = [
        PreflightStep(name="worst-case render", work=take(clock, 10.0, "worst-case render")),
        PreflightStep(name="token count", work=take(clock, 20.0, "token count")),
        PreflightStep(name="largest list build", work=take(clock, 30.0, "largest list build")),
    ]
    times = run_preflight(steps, clock=clock)
    assert [time.step for time in times] == ["worst-case render", "token count", "largest list build"]


@pytest.mark.parametrize(
    ("family", "host"),
    [
        pytest.param(socket.AF_INET, "192.0.2.1", id="ipv4-documentation-address"),
        pytest.param(socket.AF_INET6, "2001:db8::1", id="ipv6-documentation-address"),
    ],
)
def test_preflight_step_that_connects_off_the_machine_fails_naming_the_step(clock, family, host):
    step = PreflightStep(name="price read", work=connect_to(family, host, 443))
    with pytest.raises(PreflightFailed, match=re.escape("price read")):
        run_preflight([step], clock=clock)


def test_preflight_step_that_connects_to_loopback_passes(clock):
    with socket.create_server(("127.0.0.1", 0)) as listener:
        host, port = listener.getsockname()
        step = PreflightStep(name="local index read", work=connect_to(socket.AF_INET, host, port))
        times = run_preflight([step], clock=clock)
    assert [time.step for time in times] == ["local index read"]


@pytest.mark.parametrize(
    ("host", "loopback"),
    [
        pytest.param("127.0.0.1", True, id="ipv4-loopback"),
        pytest.param("127.255.255.254", True, id="top-of-127-slash-8"),
        pytest.param("::1", True, id="ipv6-loopback"),
        pytest.param("128.0.0.1", False, id="just-above-127-slash-8"),
        pytest.param("192.0.2.1", False, id="ipv4-documentation-address"),
        pytest.param("2001:db8::1", False, id="ipv6-documentation-address"),
    ],
)
def test_is_loopback_tells_loopback_from_other_addresses(host, loopback):
    assert is_loopback(host) is loopback
