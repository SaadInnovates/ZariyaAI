"""Read-only public API (`/api/v1`): prices, analytics, catalog and data health. Contract in docs/ARCHITECTURE.md §5.1."""

from __future__ import annotations

from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analytics import ops
from apps.analytics import services as S
from apps.catalog.models import City, Commodity, Market
from apps.sources.freshness_service import series_freshness, source_freshness
from apps.sources.models import DataSource
from pipelines.forecasting import config as C


# ------------------------------------------------------------------ query parameters

class SeriesParams(serializers.Serializer):
    commodity = serializers.SlugField()
    market = serializers.SlugField()
    price_type = serializers.ChoiceField(choices=["wholesale", "retail"], default="wholesale")
    source = serializers.SlugField(required=False)

    def key(self) -> S.SeriesKey:
        d = self.validated_data
        return S.SeriesKey(d["commodity"], d["market"], d["price_type"], d.get("source"))


class RangeParams(SeriesParams):
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)

    def validate(self, attrs):
        if attrs.get("date_from") and attrs.get("date_to") and attrs["date_from"] > attrs["date_to"]:
            raise serializers.ValidationError("from must be on or before to")
        return attrs


def _params(cls, request, **extra_fields):
    data = request.query_params.copy()
    for api_name, field in (("from", "date_from"), ("to", "date_to")):
        if api_name in data:
            data[field] = data.pop(api_name)[0]
    ser = cls(data=data)
    for name, field in extra_fields.items():
        ser.fields[name] = field
    ser.is_valid(raise_exception=True)
    return ser


class AnalyticsView(APIView):
    """Turns service-layer AnalyticsError into a 400/404 with a readable message."""

    def handle_exception(self, exc):
        if isinstance(exc, S.AnalyticsError):
            return Response({"detail": str(exc)}, status=exc.status)
        return super().handle_exception(exc)


# ------------------------------------------------------------------ prices

class LatestPriceView(AnalyticsView):
    def get(self, request):
        p = _params(SeriesParams, request)
        return Response(S.latest(p.key()))


class PriceHistoryView(AnalyticsView):
    def get(self, request):
        p = _params(RangeParams, request, freq=serializers.ChoiceField(choices=["D", "W", "M"], default="D"))
        d = p.validated_data
        return Response(S.history(p.key(), d["freq"], d.get("date_from"), d.get("date_to")))


# ------------------------------------------------------------------ analytics

class SummaryView(AnalyticsView):
    def get(self, request):
        return Response(S.summary(_params(SeriesParams, request).key()))


class TrendsView(AnalyticsView):
    def get(self, request):
        p = _params(RangeParams, request, freq=serializers.ChoiceField(choices=["W", "M"], default="W"),
                    ma=serializers.IntegerField(min_value=1, max_value=52, default=4))
        d = p.validated_data
        return Response(S.trends(p.key(), d["freq"], d.get("date_from"), d.get("date_to"), d["ma"]))


class SeasonalityView(AnalyticsView):
    def get(self, request):
        return Response(S.seasonality(_params(SeriesParams, request).key()))


class DecompositionView(AnalyticsView):
    def get(self, request):
        return Response(S.decomposition(_params(SeriesParams, request).key()))


class InsightsView(AnalyticsView):
    def get(self, request):
        return Response(S.insights(_params(SeriesParams, request).key()))


class MoversView(AnalyticsView):
    def get(self, request):
        class P(serializers.Serializer):
            market = serializers.SlugField()
            price_type = serializers.ChoiceField(choices=["wholesale", "retail"], default="wholesale")

        d = _params(P, request).validated_data
        return Response(S.movers(d["market"], d["price_type"]))


class MarketReportView(AnalyticsView):
    def get(self, request):
        class P(serializers.Serializer):
            market = serializers.SlugField()
            price_type = serializers.ChoiceField(choices=["wholesale", "retail"], default="wholesale")

        d = _params(P, request).validated_data
        return Response(S.market_report(d["market"], d["price_type"]))


class SeriesReportView(AnalyticsView):
    def get(self, request):
        return Response(S.series_report(_params(SeriesParams, request).key()))


class CompareParams(serializers.Serializer):
    """Either one commodity across several markets, or one market across several commodities."""
    commodity = serializers.SlugField(required=False)
    market = serializers.SlugField(required=False)
    markets = serializers.CharField(required=False)
    commodities = serializers.CharField(required=False)
    price_type = serializers.ChoiceField(choices=["wholesale", "retail"], default="wholesale")
    freq = serializers.ChoiceField(choices=["D", "W", "M"], default="W")
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)

    def validate(self, attrs):
        if attrs.get("commodity") and attrs.get("markets"):
            attrs["pairs"] = [(attrs["commodity"], m.strip()) for m in attrs["markets"].split(",") if m.strip()]
        elif attrs.get("market") and attrs.get("commodities"):
            attrs["pairs"] = [(c.strip(), attrs["market"]) for c in attrs["commodities"].split(",") if c.strip()]
        else:
            raise serializers.ValidationError("give commodity + markets=a,b or market + commodities=a,b")
        return attrs


class CompareView(AnalyticsView):
    def get(self, request):
        d = _params(CompareParams, request).validated_data
        keys = [S.SeriesKey(c, m, d["price_type"]) for c, m in d["pairs"]]
        return Response(S.compare(keys, d["freq"], d.get("date_from"), d.get("date_to")))


# ------------------------------------------------------------------ catalog + data health

class CommodityList(APIView):
    def get(self, request):
        return Response([{"code": c.code, "name_en": c.name_en, "name_ur": c.name_ur, "category": c.category,
                          "default_unit": c.default_unit.code, "forecast_enabled": c.forecast_enabled,
                          "group": C.group_of(c.code, c.category)}
                         for c in Commodity.objects.filter(is_active=True).select_related("default_unit").order_by("name_en")])


class MarketList(APIView):
    def get(self, request):
        return Response([{"code": m.code, "name": m.name, "city": m.city.code, "market_type": m.market_type}
                         for m in Market.objects.filter(is_active=True).select_related("city").order_by("city__name_en", "name")])


class CityList(APIView):
    def get(self, request):
        return Response([{"code": c.code, "name_en": c.name_en, "name_ur": c.name_ur, "province": c.province}
                         for c in City.objects.order_by("name_en")])


class SourceList(APIView):
    def get(self, request):
        return Response([{"code": s.code, "name": s.name, "expected_interval_days": s.expected_interval_days,
                          "delayed_after_days": s.delayed_after_days, "stale_after_days": s.stale_after_days}
                         for s in DataSource.objects.order_by("code")])


class DataHealthView(APIView):
    def get(self, request):
        sources = []
        for s in DataSource.objects.order_by("code"):
            f = source_freshness(s)
            sources.append({"source": s.code, "status": f.status, "age_days": f.age_days,
                            "latest_observation_date": f.latest_observation_date})
        return Response({"sources": sources, "series": series_freshness()})


# ------------------------------------------------------------------ operations / dashboard (Sprint 5)

class HealthView(APIView):
    """Liveness + readiness. Always HTTP 200 with per-component status, so a down ML service is visible, not fatal."""

    def get(self, request):
        return Response(ops.health())


class IngestionRunsView(APIView):
    def get(self, request):
        class P(serializers.Serializer):
            job = serializers.CharField(required=False, max_length=80)
            limit = serializers.IntegerField(required=False, min_value=1, max_value=100, default=20)

        d = _params(P, request).validated_data
        return Response({"runs": ops.ingestion_runs(d.get("job"), d["limit"])})


class WeatherSummaryView(AnalyticsView):
    def get(self, request):
        class P(serializers.Serializer):
            city = serializers.SlugField()

        return Response(ops.weather_summary(_params(P, request).validated_data["city"]))


class CatalogOverviewView(APIView):
    def get(self, request):
        return Response(ops.catalog_overview())


class DashboardView(AnalyticsView):
    def get(self, request):
        class P(serializers.Serializer):
            city = serializers.SlugField(default="lahore")

        return Response(ops.dashboard(_params(P, request).validated_data["city"]))
