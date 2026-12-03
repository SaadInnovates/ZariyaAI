"""Forecast endpoints (read-only; stored forecasts only — they work while the ML service is down)."""

from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analytics.views import AnalyticsView, _params
from apps.forecasts import services as F


class ForecastParams(serializers.Serializer):
    commodity = serializers.SlugField()
    market = serializers.SlugField()


class SeriesForecastView(AnalyticsView):
    def get(self, request):
        d = _params(ForecastParams, request).validated_data
        return Response(F.series_forecast(d["commodity"], d["market"]))


class ForecastOverviewView(APIView):
    def get(self, request):
        return Response(F.overview())


class ModelListView(APIView):
    def get(self, request):
        return Response({"models": F.models_list()})
