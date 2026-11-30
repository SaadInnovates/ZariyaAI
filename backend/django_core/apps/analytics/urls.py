from django.urls import path

from apps.analytics import views as v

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
    path("analytics/compare/", v.CompareView.as_view(), name="analytics-compare"),
    path("health/data/", v.DataHealthView.as_view(), name="health-data"),
]
