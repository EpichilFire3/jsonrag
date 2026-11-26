"""Hugging Face offline for the length of a MonkeyPatch, for the tests that build a card run's local embedder.

huggingface_hub reads HF_HUB_OFFLINE once, at import (tests/conftest.py imports it), so setting the variable alone
leaves the hub online: every hf_hub_download then builds its headers, which fetch the Hub's agent registry once its
cached copy is a day old (#95). The constant is set with the variables, as p2_assembly.preflight.refuse_hub_downloads
does.
"""

HUB_OFFLINE = ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")


def take_hub_offline(patch):
    """Hugging Face offline for as long as patch holds: both variables set to 1 and the hub's frozen constant True."""
    for name in HUB_OFFLINE:
        patch.setenv(name, "1")
    patch.setattr("huggingface_hub.constants.HF_HUB_OFFLINE", True)
