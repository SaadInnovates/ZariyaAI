"""ADR-0015: the forecast scope is database-driven. The flag starts on for every active commodity that already has
AMIS wholesale prices at the Lahore, Faisalabad or Multan AMIS market (on a fresh database nothing has prices yet;
the catalog seed sets the flag there). Editable in Django Admin."""

from django.db import migrations, models

CITY_MARKETS = ("lahore_amis", "faisalabad_amis", "multan_amis")


def enable_commodities_with_prices(apps, schema_editor):
    Commodity = apps.get_model("catalog", "Commodity")
    PriceObservation = apps.get_model("prices", "PriceObservation")
    with_prices = (PriceObservation.objects.filter(source__code="amis", price_type="wholesale",
                                                   market__code__in=CITY_MARKETS)
                   .values_list("commodity_id", flat=True).distinct())
    Commodity.objects.filter(is_active=True, pk__in=with_prices).update(forecast_enabled=True)


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0002_city_latitude_city_longitude"),
        ("prices", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="commodity",
            name="forecast_enabled",
            field=models.BooleanField(default=False, help_text="In the forecast scope (ADR-0015): forecast at the Lahore, Faisalabad and Multan AMIS markets when the serving gate and the per-series accuracy check pass"),
        ),
        migrations.RunPython(enable_commodities_with_prices, migrations.RunPython.noop),
    ]
