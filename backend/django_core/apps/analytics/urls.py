from django.urls import path

from apps.analytics import views as v
from apps.forecasts import views as fv

urlpatterns = [
    path("commodities/", v.CommodityList.as_view(), name="commodities"),
    path("markets/", v.MarketList.as_view(), name="markets"),
    path("cities/", v.CityList.as_view(), name="cities"),
    path("sources/", v.SourceList.as_view(), name="sources"),
    path("prices/latest/", v.LatestPriceView.as_view(), name="prices-latest"),
    path("prices/history/", v.PriceHistoryView.as_view(), name="prices-history"),
    path("analytics/summary/", v.SummaryView.as_view(), name="analytics-summary"),
    path("analytics/trends/", v.TrendsView.as_view(), name="analytics-trends"),
    path("analytics/seasonality/", v.SeasonalityView.as_view(), name="analytics-seasonality"),
    path("analytics/decomposition/", v.DecompositionView.as_view(), name="analytics-decomposition"),
    path("analytics/insights/", v.InsightsView.as_view(), name="analytics-insights"),
    path("analytics/movers/", v.MoversView.as_view(), name="analytics-movers"),
    path("analytics/report/market/", v.MarketReportView.as_view(), name="analytics-report-market"),
    path("analytics/report/series/", v.SeriesReportView.as_view(), name="analytics-report-series"),
    path("analytics/compare/", v.CompareView.as_view(), name="analytics-compare"),
    path("health/data/", v.DataHealthView.as_view(), name="health-data"),
    path("health/", v.HealthView.as_view(), name="health"),
    path("ingestion/runs/", v.IngestionRunsView.as_view(), name="ingestion-runs"),
    path("weather/summary/", v.WeatherSummaryView.as_view(), name="weather-summary"),
    path("catalog/overview/", v.CatalogOverviewView.as_view(), name="catalog-overview"),
    path("dashboard/", v.DashboardView.as_view(), name="dashboard"),
    path("forecasts/", fv.SeriesForecastView.as_view(), name="forecasts"),
    path("forecasts/overview/", fv.ForecastOverviewView.as_view(), name="forecasts-overview"),
    path("models/", fv.ModelListView.as_view(), name="models"),
]
