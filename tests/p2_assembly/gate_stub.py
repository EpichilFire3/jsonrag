"""The pinned models as the gate tests' OpenRouter stand-in reports them (.spec/p2-assembly-card.md, Failure 36 to 38,
Addendum 8 requirement 72).

The provider stub in tests/conftest.py stands in for OpenRouter on 127.0.0.1 (its standing answers per model, its
endpoint listing and its standing credits). For the gates it answers each pinned model's chat requests as the model's
pinned provider names itself, "DeepInfra", "Novita" or "Groq" (tests/remote/test_pinned_request_settings.py), and lists
each pinned endpoint (provider and quantization as jsonrag_eval.pinned.PINS pins them, round 2 N2) second, after a decoy
endpoint of another provider at a far higher price, so a price read from the wrong endpoint shows in a projection.
"""

DEEPSEEK = "deepseek/deepseek-v4.1-flash"
GEMMA = "google/gemma-4-31b-it"
GPT_OSS = "openai/gpt-oss-20b"
REPLY_PROVIDER = {DEEPSEEK: "DeepInfra", GEMMA: "Novita", GPT_OSS: "Groq"}
PIN_LISTING = {DEEPSEEK: ("DeepInfra", "fp8"), GEMMA: ("Novita", "bf16"), GPT_OSS: ("Groq", None)}
DECOY_ENDPOINT = ("Together", "fp16", 0.00002, 0.00002)


def answer_every_pinned_model(stub, **settings):
    """Give each pinned model the standing answer of its pinned provider, with the answer settings given
    (ProviderStub.answer_model's keywords)."""
    for model, provider in REPLY_PROVIDER.items():
        stub.answer_model(model, provider=provider, **settings)


def list_pinned_endpoints(stub, prompt, completion):
    """List each pinned model's endpoints on the stub: the decoy first, then the pinned endpoint at prompt and
    completion USD per token."""
    for model, (provider, quantization) in PIN_LISTING.items():
        stub.list_endpoints(model, DECOY_ENDPOINT, (provider, quantization, prompt, completion))
