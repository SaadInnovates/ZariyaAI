"""`POST /api/v1/assistant/query/` (rate-limited) and `GET /api/v1/assistant/status/` (ARCHITECTURE §5.1)."""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import TYPE_CHECKING

from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle, ScopedRateThrottle
from rest_framework.views import APIView

if TYPE_CHECKING:
    from ai.graphs.analyst import Analyst

# The assistant (LangGraph + LangChain, ~3 s of imports) is loaded on the first assistant request, not when Django
# starts: every other API call on a cold serverless instance would otherwise pay for it (cold start, 2026-12-13).

log = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_analyst() -> Analyst:
    """One analyst per process: the compiled graph, the chat model (None without a key) and the gateway."""
    from ai.graphs.analyst import Analyst
    from ai.llm import chat_model, llm_config
    from apps.assistant.gateway import DjangoServiceGateway

    cfg = llm_config()
    return Analyst(DjangoServiceGateway(), chat_model(cfg), cfg.label if cfg else None)


class QueryIn(serializers.Serializer):
    query = serializers.CharField(min_length=2, max_length=500, trim_whitespace=True)
    language = serializers.ChoiceField(choices=["en", "ur"], required=False)


class AssistantQueryView(APIView):
    throttle_classes = [AnonRateThrottle, ScopedRateThrottle]
    throttle_scope = "assistant"

    def post(self, request):
        p = QueryIn(data=request.data)
        p.is_valid(raise_exception=True)
        answer, _ = get_analyst().run(p.validated_data["query"], p.validated_data.get("language"))
        return Response({**answer.model_dump(mode="json"), "gateway": "django"})


class AssistantStatusView(APIView):
    def get(self, request):
        from ai.prompts import PROMPT_VERSION

        a = get_analyst()
        return Response({"llm_configured": a.llm is not None, "model": a.model_label, "tracing": a.tracing,
                         "prompt_version": PROMPT_VERSION,
                         "mode": "llm" if a.llm is not None else "template"})
