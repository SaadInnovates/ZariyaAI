"""Groq key failover (team members' own keys, owner decision 2026-12-13). No network: ChatGroq._generate is faked."""

import groq
import httpx
import openai
import pytest
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI

from ai import llm as L


def _err(cls, code):
    return cls("x", response=httpx.Response(code, request=httpx.Request("POST", "https://api.groq.com")), body=None)


@pytest.fixture
def env(monkeypatch):
    for k in ("GROQ_API_KEYS", "GROQ_API_KEY", "LLM_PROVIDER", "GEMINI_API_KEY", "GEMINI_MODEL",
              "COHERE_API_KEY", "COHERE_MODEL"):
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


def _answer(text):
    return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text))])


def _restricted():
    return groq.BadRequestError("x", response=httpx.Response(400, request=httpx.Request("POST", "https://api.groq.com")),
                                body={"error": {"code": "organization_restricted"}})


def test_gemini_answers_when_groq_is_limited_and_restricted(env):
    env.setenv("GROQ_API_KEYS", "limited,restricted")
    env.setenv("GEMINI_API_KEY", "g")
    used = []

    def fake_groq(self, messages, stop=None, run_manager=None, **kw):
        key = self.groq_api_key.get_secret_value()
        used.append(key)
        raise _err(groq.RateLimitError, 429) if key == "limited" else _restricted()

    def fake_gemini(self, messages, stop=None, run_manager=None, **kw):
        used.append(self.openai_api_key.get_secret_value())
        assert "generativelanguage.googleapis.com" in self.openai_api_base
        return _answer("from gemini")

    env.setattr(ChatGroq, "_generate", fake_groq)
    env.setattr(ChatOpenAI, "_generate", fake_gemini)
    assert L.chat_model().invoke("hi").content == "from gemini" and used == ["limited", "restricted", "g"]


def test_cohere_models_are_tried_after_gemini(env):
    env.setenv("GROQ_API_KEY", "a")
    env.setenv("GEMINI_API_KEY", "g")
    env.setenv("COHERE_API_KEY", "n")
    env.setenv("COHERE_MODEL", "busy, good")
    used = []

    def fake_groq(self, *a, **kw):
        raise _err(groq.RateLimitError, 429)

    def fake_openai(self, *a, **kw):
        used.append((self.openai_api_key.get_secret_value(), self.model_name))
        if self.model_name != "good":
            raise _err(openai.RateLimitError, 429)
        return _answer("from cohere")

    env.setattr(ChatGroq, "_generate", fake_groq)
    env.setattr(ChatOpenAI, "_generate", fake_openai)
    assert L.chat_model().invoke("hi").content == "from cohere"
    assert used == [("g", L.GEMINI_DEFAULT_MODEL), ("n", "busy"), ("n", "good")]


def test_cohere_without_a_model_is_skipped(env):
    env.setenv("GROQ_API_KEY", "a")
    env.setenv("COHERE_API_KEY", "n")
    assert L.llm_config().backups == ()


def test_gemini_is_not_called_while_groq_works_or_for_a_bad_request(env):
    env.setenv("GROQ_API_KEY", "a")
    env.setenv("GEMINI_API_KEY", "g")
    gemini = []
    env.setattr(ChatOpenAI, "_generate", lambda self, *a, **kw: gemini.append(1) or _answer("no"))
    env.setattr(ChatGroq, "_generate", lambda self, *a, **kw: _answer("from groq"))
    assert L.chat_model().invoke("hi").content == "from groq"

    def bad(self, *a, **kw):
        raise _err(groq.BadRequestError, 400)

    env.setattr(ChatGroq, "_generate", bad)
    with pytest.raises(groq.BadRequestError):
        L.chat_model().invoke("hi")
    assert gemini == []


def test_gemini_gets_the_same_tools(env):
    env.setenv("GROQ_API_KEY", "a")
    env.setenv("GEMINI_API_KEY", "g")
    env.setenv("GEMINI_MODEL", "some-model")
    bound = L.chat_model().bind_tools([{"type": "function", "function": {"name": "f", "parameters": {"type": "object", "properties": {}}}}])
    assert bound.fallbacks[0].bound.model_name == "some-model" and bound.fallbacks[0].kwargs["tools"]
