"""The User-Agent of the requests a client of the client factory makes.

Groq's API refuses urllib's default one with HTTP 403 before it reads the key. The header is read at the provider stub
of tests/conftest.py.
"""

from jsonrag.remote import ProviderPreferences
from jsonrag_eval.clients import ChatMessage, ClientFactory
from jsonrag_eval.spend import CostLog


def test_chat_request_names_a_user_agent_other_than_the_default_of_urllib(
    tmp_path, provider_stub, llm_arguments, refuse_off_loopback
):
    factory = ClientFactory("w-guru", CostLog(tmp_path / "costs.tsv", hard_cap=10.0))
    client = factory.llm(**llm_arguments, provider="local", routing=ProviderPreferences())
    provider_stub.answer_completion("Hello.", cost=0.0)
    client.call([ChatMessage(role="user", content="Hello.", tool_calls=None, tool_call_id=None)])
    (user_agent,) = provider_stub.user_agents
    assert user_agent
    assert not user_agent.startswith("Python-urllib")
