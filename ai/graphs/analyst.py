"""The AI Market Analyst: one LangGraph StateGraph (docs/LANGGRAPH_DESIGN.md §2).

    intake -> understand -> resolve_entities -(clarification)-> format_response
                                     |
                                     v
    plan_tools -> execute_tools -> validate_evidence -> generate_answer -> verify_numbers
                                                              ^                 |
                                                              +-- numbers not in tool results (once)
                                                                                v
                                                                         format_response
                                                     (template answer if still unverified or no model)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from functools import partial

from langchain_core.language_models import BaseChatModel
from langgraph.graph import END, START, StateGraph

from ai.llm import configure_tracing
from ai.nodes import answering as A
from ai.nodes import planning as P
from ai.nodes import understanding as U
from ai.prompts import PROMPT_VERSION
from ai.schemas import AnalystAnswer, AnalystState
from ai.tools.gateway import ZariyaDataGateway

log = logging.getLogger(__name__)

MAX_ANSWER_ATTEMPTS = 2


def _after_resolve(state: AnalystState) -> str:
    return "format_response" if state.get("clarification") else "plan_tools"


def _after_verify(state: AnalystState) -> str:
    if state.get("draft_answer") and state.get("unverified_numbers") and state.get("attempts", 0) < MAX_ANSWER_ATTEMPTS:
        return "generate_answer"
    return "format_response"


@dataclass
class Analyst:
    gateway: ZariyaDataGateway
    llm: BaseChatModel | None = None
    model_label: str | None = None
    tracing: bool = field(init=False, default=False)

    def __post_init__(self) -> None:
        self.tracing = configure_tracing()
        gw, llm = self.gateway, self.llm
        cat = lambda: gw.catalog()  # noqa: E731 - catalog per call: the Django gateway caches it

        g = StateGraph(AnalystState)
        g.add_node("intake", U.intake)
        g.add_node("understand", lambda s: U.understand(s, llm, cat()))
        g.add_node("resolve_entities", lambda s: U.resolve_entities(s, cat()))
        g.add_node("plan_tools", partial(P.plan_tools, llm=llm))
        g.add_node("execute_tools", lambda s: P.execute_tools(s, gw, cat()))
        g.add_node("validate_evidence", P.validate_evidence)
        g.add_node("generate_answer", lambda s: A.generate_answer(s, llm, cat()))
        g.add_node("verify_numbers", A.verify_numbers)
        g.add_node("format_response", lambda s: A.format_response(s, cat(), self.model_label))

        g.add_edge(START, "intake")
        g.add_edge("intake", "understand")
        g.add_edge("understand", "resolve_entities")
        g.add_conditional_edges("resolve_entities", _after_resolve, ["plan_tools", "format_response"])
        g.add_edge("plan_tools", "execute_tools")
        g.add_edge("execute_tools", "validate_evidence")
        g.add_edge("validate_evidence", "generate_answer")
        g.add_edge("generate_answer", "verify_numbers")
        g.add_conditional_edges("verify_numbers", _after_verify, ["generate_answer", "format_response"])
        g.add_edge("format_response", END)
        self.graph = g.compile()

    def run(self, query: str, language: str | None = None) -> tuple[AnalystAnswer, AnalystState]:
        """Answer one question. Never raises: an unexpected failure becomes an `error` answer (and is logged)."""
        state: AnalystState = {"query": query, "today": self.gateway.today()}
        if language in ("en", "ur"):
            state["language"] = language
        config = {"run_name": "zariya_analyst", "tags": ["zariya", f"gateway:{self.gateway.kind}"],
                  "metadata": {"gateway": self.gateway.kind, "model": self.model_label or "none",
                               "prompt_version": PROMPT_VERSION}}
        try:
            final = self.graph.invoke(state, config=config)
            return final["answer"], final
        except Exception:  # noqa: BLE001
            log.exception("analyst failed")
            lang = language or U.detect_language(query)
            text = ("Something went wrong while answering. Please try again." if lang == "en"
                    else "جواب دیتے ہوئے مسئلہ پیش آیا۔ دوبارہ کوشش کریں۔")
            return AnalystAnswer(text=text, language=lang, mode="error", model=self.model_label,
                                 prompt_version=PROMPT_VERSION), state
