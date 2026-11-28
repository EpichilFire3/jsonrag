"""The spec card holds at most 800 o200k_base tokens without exception (.epf3/spec/p3-agent-card.md, Behaviour 7; ticket
#101 criterion 4; ledger ruling "spec card").

The cuts run in order: tags with the fewest operations first; with every tag gone, the servers beyond the first; and
when the card is still over 800, it is truncated with a marker.

- The servers document holds 100 servers, each a long URL of about twenty tokens, and one tag. With every tag cut the
  card is still over 800, and with only its first server it is far under: dropping the servers beyond the first is
  enough, so the card is not truncated.
- The title document holds a title of 1,000 words of "hello", one o200k_base token each, and one server. With every tag
  cut and no server beyond the first, the card is still over 800: it is truncated, marker and all.
"""

import copy

import pytest
import tiktoken

from jsonrag.openapi import OpenApiAdapter
from p3_agent.spec_card import TRUNCATION_MARKER, build_spec_card

O200K_BASE = tiktoken.get_encoding("o200k_base")


def hello(words):
    """A text of the given number of words of "hello", one o200k_base token each."""
    return " ".join(["hello"] * words)


def read_operation(operation_id):
    """A tagged GET operation."""
    return {"operationId": operation_id, "tags": ["grooming-appointments"], "responses": {"200": {"description": "ok"}}}


def server_url(number):
    """The URL of server number."""
    return f"https://region-{number:03d}.shelter.example.org/api/v1/kennel-registry"


SERVERS_NAME = "shelter-regions.json"
SERVERS_SHA = "7b8c9d0e1f2a3b4c7b8c9d0e1f2a3b4c7b8c9d0e1f2a3b4c7b8c9d0e1f2a3b4c"
SERVERS = {
    "openapi": "3.0.3",
    "info": {"title": "Shelter Regions", "version": "2.1.0"},
    "servers": [{"url": server_url(number)} for number in range(100)],
    "paths": {"/appointments": {"get": read_operation("listAppointments")}},
}

TITLE_NAME = "shelter-long-title.json"
TITLE_SHA = "8c9d0e1f2a3b4c5d8c9d0e1f2a3b4c5d8c9d0e1f2a3b4c5d8c9d0e1f2a3b4c5d"
LONG_TITLE = {
    "openapi": "3.0.3",
    "info": {"title": hello(1000), "version": "2.1.0"},
    "servers": [{"url": server_url(0)}],
    "paths": {"/appointments": {"get": read_operation("listAppointments")}},
}


@pytest.fixture(scope="module")
def servers_card():
    """The spec card of the servers document, built through the real OpenAPI adapter."""
    return build_spec_card(OpenApiAdapter().build(copy.deepcopy(SERVERS), SERVERS_NAME, SERVERS_SHA))


@pytest.fixture(scope="module")
def title_card():
    """The spec card of the long title document, built through the real OpenAPI adapter."""
    return build_spec_card(OpenApiAdapter().build(copy.deepcopy(LONG_TITLE), TITLE_NAME, TITLE_SHA))


def test_card_over_800_with_every_tag_cut_is_cut_to_at_most_800_tokens(servers_card):
    assert len(O200K_BASE.encode_ordinary(servers_card)) <= 800


def test_card_over_800_with_every_tag_cut_drops_the_servers_beyond_the_first(servers_card):
    assert (server_url(0) in servers_card, server_url(1) in servers_card, server_url(99) in servers_card) == (
        True,
        False,
        False,
    )


def test_card_over_800_cuts_its_tag_before_its_servers_and_keeps_the_rest(servers_card):
    assert ("grooming-appointments" in servers_card, "Shelter Regions" in servers_card, "2.1.0" in servers_card) == (
        False,
        True,
        True,
    )


def test_card_whose_servers_beyond_the_first_were_enough_is_not_truncated(servers_card):
    assert TRUNCATION_MARKER not in servers_card


def test_card_still_over_800_after_the_servers_are_cut_is_truncated_to_at_most_800_with_the_marker(title_card):
    assert (len(O200K_BASE.encode_ordinary(title_card)) <= 800, TRUNCATION_MARKER in title_card) == (True, True)


def test_truncated_card_no_longer_holds_the_whole_text(title_card):
    assert hello(1000) not in title_card
