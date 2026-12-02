"""Daily weather per city (ADR-0013). Kept apart from prices: weather is a model input, never a price."""

from django.db import models

from apps.catalog.models import City
from apps.sources.models import DataSource, RawFetch, TimeStamped

TEMP = {"max_digits": 5, "decimal_places": 1, "null": True, "blank": True}


class WeatherDaily(TimeStamped):
    """One day of weather for one city, as published by the source (nulls stay null - never filled).

    Recent days can be revised by the source; a re-fetch updates the row in place and points `raw_fetch`
    at the newer payload (the older payload stays in the raw zone, so earlier values remain traceable).
    """

    source = models.ForeignKey(DataSource, on_delete=models.PROTECT, related_name="weather")
    city = models.ForeignKey(City, on_delete=models.PROTECT, related_name="weather")
    weather_date = models.DateField(help_text="Calendar date in Asia/Karachi")
    temp_max_c = models.DecimalField(**TEMP)
    temp_min_c = models.DecimalField(**TEMP)
    temp_mean_c = models.DecimalField(**TEMP)
    precipitation_mm = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True)
    raw_fetch = models.ForeignKey(RawFetch, on_delete=models.PROTECT, related_name="weather_rows")
    fetched_at = models.DateTimeField()
    revision = models.PositiveIntegerField(default=0, help_text="Increments when the source changes a value")

    class Meta:
        ordering = ["city", "weather_date"]
        constraints = [models.UniqueConstraint(fields=["source", "city", "weather_date"], name="uniq_weather_day")]
        indexes = [models.Index(fields=["city", "weather_date"])]
        verbose_name_plural = "weather (daily)"

    def __str__(self) -> str:
        return f"{self.city.code} {self.weather_date}"
