"""The verdict reports which provider served the stage 2b rows and how many differ from their pin (.spec/p2-assembly-card.md,
Verification: "Every 2b row names the model and provider that served it, and no provider differs from its pin"; ticket #79
criterion 7: "any row whose provider differs from its pin counted in the manifest and the verdict").

recorded_run.describe_served gives the VERDICT.md section from the run's Served counts: per model, its pinned provider,
the provider that served the rows and how many rows. The wording of the section is not specified, so a test asserts only
that the section names the provider that was not the pin and the number of rows it served.
"""

import re

from gate_stub import DEEPSEEK, GEMMA, GPT_OSS

from p2_assembly.recorded_run import Served, describe_served

OFF_PIN_ROWS = 13
SERVED_WITH_ONE_PROVIDER_OFF_PIN = [
    Served(model=DEEPSEEK, pinned_provider="DeepInfra", provider="DeepInfra", rows=200),
    Served(model=GEMMA, pinned_provider="Novita", provider="Novita", rows=187),
    Served(model=GEMMA, pinned_provider="Novita", provider="Together", rows=OFF_PIN_ROWS),
    Served(model=GPT_OSS, pinned_provider="Groq", provider="Groq", rows=200),
]


def test_verdict_section_names_the_provider_that_served_rows_off_its_pin():
    text = "\n".join(describe_served(SERVED_WITH_ONE_PROVIDER_OFF_PIN))
    assert "Together" in text


def test_verdict_section_counts_the_rows_served_off_their_pin():
    text = "\n".join(describe_served(SERVED_WITH_ONE_PROVIDER_OFF_PIN))
    assert re.search(rf"\b{OFF_PIN_ROWS}\b", text) is not None
