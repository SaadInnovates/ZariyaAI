"""A scripted stand-in for a chat model, so the LLM nodes can be tested without a network or an API key.

It supports exactly the three calls the analyst makes: `with_structured_output(Understanding).invoke`,
`bind_tools(...).invoke` and `invoke` (the answer). Each returns the next scripted value; an Exception instance in
a script is raised instead.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from langchain_core.messages import AIMessage


def _next(script: list, what: str) -> Any:
    if not script:
        raise AssertionError(f"stub LLM: no scripted {what} left")
    v = script.pop(0)
    if isinstance(v, Exception):
        raise v
    return v


@dataclass
class StubLLM:
    understandings: list = field(default_factory=list)   # Understanding objects (or Exceptions)
    tool_plans: list = field(default_factory=list)       # lists of {"name", "args"} (or Exceptions)
    answers: list = field(default_factory=list)          # answer strings (or Exceptions)
    calls: list[str] = field(default_factory=list)
    seen_messages: list = field(default_factory=list)

    def with_structured_output(self, schema, **_):
        stub = self

        class _S:
            def invoke(self, messages, *a, **k):
                stub.calls.append("understand")
                return _next(stub.understandings, "understanding")
        return _S()

    def bind_tools(self, tools, **_):
        stub = self

        class _T:
            def invoke(self, messages, *a, **k):
                stub.calls.append("plan")
                plan = _next(stub.tool_plans, "tool plan")
                return AIMessage(content="", tool_calls=[{"name": c["name"], "args": c["args"], "id": f"call_{i}"}
                                                         for i, c in enumerate(plan)])
        return _T()

    def invoke(self, messages, *a, **k):
        self.calls.append("answer")
        self.seen_messages.append(messages)
        return AIMessage(content=_next(self.answers, "answer"))
