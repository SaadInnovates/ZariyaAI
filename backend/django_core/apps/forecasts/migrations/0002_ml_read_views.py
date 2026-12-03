"""Read-only SQL views for the FastAPI ML service (ARCHITECTURE §4): it reads these, never the tables, so Django can
refactor tables without breaking the ML service. Plain SELECTs: the same SQL works on PostgreSQL and SQLite (tests)."""

from django.db import migrations

PRICE_VIEW = """
CREATE VIEW v_price_observation AS
SELECT p.id, s.code AS source, c.code AS commodity, m.code AS market, ci.code AS city, p.price_type, p.price_date,
       p.quality_status, p.min_price_std, p.max_price_std, p.avg_price_std, p.fqp_price_std
FROM prices_priceobservation p
JOIN sources_datasource s ON s.id = p.source_id
JOIN catalog_commodity c ON c.id = p.commodity_id
JOIN catalog_market m ON m.id = p.market_id
JOIN catalog_city ci ON ci.id = m.city_id
"""

WEATHER_VIEW = """
CREATE VIEW v_weather_daily AS
SELECT w.id, s.code AS source, ci.code AS city, w.weather_date, w.temp_max_c, w.temp_min_c, w.temp_mean_c,
       w.precipitation_mm
FROM weather_weatherdaily w
JOIN sources_datasource s ON s.id = w.source_id
JOIN catalog_city ci ON ci.id = w.city_id
"""


class Migration(migrations.Migration):
    dependencies = [
        ("forecasts", "0001_initial"),
        ("prices", "0001_initial"),
        ("weather", "0001_initial"),
        ("catalog", "0002_city_latitude_city_longitude"),
        ("sources", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(PRICE_VIEW, "DROP VIEW IF EXISTS v_price_observation"),
        migrations.RunSQL(WEATHER_VIEW, "DROP VIEW IF EXISTS v_weather_daily"),
    ]
