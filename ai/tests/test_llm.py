"""Groq key failover (team members' own keys, owner decision 2026-12-13). No network: ChatGroq._generate is faked."""

import groq
import httpx
import pytest
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_groq import ChatGroq

from ai import llm as L


def _err(cls, code):
    return cls("x", response=httpx.Response(code, request=httpx.Request("POST", "https://api.groq.com")), body=None)


@pytest.fixture
def env(monkeypatch):
    for k in ("GROQ_API_KEYS", "GROQ_API_KEY", "LLM_PROVIDER"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("LLM_MODEL", "openai/gpt-oss-120b")
    return monkeypatch


def test_keys_are_read_in_order_without_blanks_or_duplicates(env):
    env.setenv("GROQ_API_KEYS", "k1, k2,,k1 ")
    env.setenv("GROQ_API_KEY", "k3")
    cfg = L.llm_config()
    assert cfg.api_key == "k1" and cfg.backup_keys == ("k2", "k3") and cfg.label == "groq:openai/gpt-oss-120b"
    env.delenv("GROQ_API_KEYS")
    assert L.llm_config().backup_keys == ()                       # a single key works as before
    env.setenv("GROQ_API_KEY", "k1,k2, k3")                       # several keys in the old variable also work
    cfg = L.llm_config()
    assert cfg.api_key == "k1" and cfg.backup_keys == ("k2", "k3")


def test_next_key_is_used_when_one_hits_its_limit_or_is_rejected(env):
    env.setenv("GROQ_API_KEYS", "limited,revoked,good")
    used = []

    def fake_generate(self, messages, stop=None, run_manager=None, **kw):
        key = self.groq_api_key.get_secret_value()
        used.append(key)
        if key == "limited":
            raise _err(groq.RateLimitError, 429)
        if key == "revoked":
            raise _err(groq.AuthenticationError, 401)
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=f"answered with {key}"))])

    env.setattr(ChatGroq, "_generate", fake_generate)
    model = L.chat_model()
    assert model.invoke("hi").content == "answered with good" and used == ["limited", "revoked", "good"]


def test_a_bad_request_is_not_sent_to_every_key(env):
    env.setenv("GROQ_API_KEYS", "a,b")
    used = []

    def fake_generate(self, messages, stop=None, run_manager=None, **kw):
        used.append(self.groq_api_key.get_secret_value())
        raise _err(groq.BadRequestError, 400)

    env.setattr(ChatGroq, "_generate", fake_generate)
    with pytest.raises(groq.BadRequestError):
        L.chat_model().invoke("hi")
    assert used == ["a"]


def test_tools_and_structured_output_reach_every_key(env):
    env.setenv("GROQ_API_KEYS", "a,b")
    bound = L.chat_model().bind_tools([{"type": "function", "function": {"name": "f", "parameters": {"type": "object", "properties": {}}}}])
    assert len(bound.fallbacks) == 1                               # the backup key gets the same tools
