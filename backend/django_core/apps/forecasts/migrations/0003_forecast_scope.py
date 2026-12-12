"""ADR-0015: forecast scope from the catalog and the out-of-season status.

`v_forecast_scope` lets the FastAPI ML service read the scope without touching the catalog tables (ARCHITECTURE §4),
like the two views of 0002. Plain SQL that works on PostgreSQL and SQLite (tests)."""

from django.db import migrations, models

SCOPE_VIEW = """
CREATE VIEW v_forecast_scope AS
SELECT c.code AS commodity, c.category
FROM catalog_commodity c
WHERE c.forecast_enabled AND c.is_active
"""


class Migration(migrations.Migration):

    dependencies = [
        ("forecasts", "0002_ml_read_views"),
        ("catalog", "0003_commodity_forecast_enabled"),
    ]

    operations = [
        migrations.AlterField(
            model_name="seriesforecaststatus",
            name="status",
            field=models.CharField(choices=[("served", "Served"), ("unavailable", "Unavailable"),
                                            ("out_of_season", "Out Of Season"), ("failed", "Failed")], max_length=16),
        ),
        migrations.RunSQL(SCOPE_VIEW, "DROP VIEW IF EXISTS v_forecast_scope"),
    ]
