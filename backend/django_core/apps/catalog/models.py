"""Database-driven catalog: commodities, units, cities, markets and their per-source aliases."""

from django.db import models

from apps.sources.models import DataSource, TimeStamped


class Unit(TimeStamped):
    class Dimension(models.TextChoices):
        MASS = "mass"
        COUNT = "count"

    code = models.SlugField(unique=True)
    name = models.CharField(max_length=100)
    dimension = models.CharField(max_length=10, choices=Dimension.choices)
    kg_per_unit = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True,
                                      help_text="For mass units: kg in one unit (e.g. 100 for per-quintal). Empty for count units.")

    class Meta:
        ordering = ["code"]

    def __str__(self) -> str:
        return self.code


class UnitAlias(TimeStamped):
    source = models.ForeignKey(DataSource, on_delete=models.CASCADE, related_name="unit_aliases")
    alias = models.CharField(max_length=100)
    unit = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name="aliases")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["source", "alias"], name="uniq_unitalias_source_alias")]

    def __str__(self) -> str:
        return f"{self.source.code}:{self.alias}"


class Commodity(TimeStamped):
    code = models.SlugField(unique=True)
    name_en = models.CharField(max_length=120)
    name_ur = models.CharField(max_length=120, blank=True)
    category = models.CharField(max_length=40)
    default_unit = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name="+")
    is_active = models.BooleanField(default=True, help_text="Inactive commodities are not ingested or forecast")
    forecast_enabled = models.BooleanField(
        default=False, help_text="In the forecast scope (ADR-0015): forecast at the Lahore, Faisalabad and Multan AMIS "
                                 "markets when the serving gate and the per-series accuracy check pass")

    class Meta:
        ordering = ["category", "name_en"]
        verbose_name_plural = "commodities"

    def __str__(self) -> str:
        return self.name_en


class CommodityAlias(TimeStamped):
    """A name exactly as a source publishes it. `source` empty = generic alias (e.g. Roman Urdu)."""

    commodity = models.ForeignKey(Commodity, on_delete=models.CASCADE, related_name="aliases")
    source = models.ForeignKey(DataSource, on_delete=models.CASCADE, null=True, blank=True, related_name="commodity_aliases")
    alias = models.CharField(max_length=200)

    class Meta:
        verbose_name_plural = "commodity aliases"
        constraints = [
            models.UniqueConstraint(fields=["source", "alias"], name="uniq_commodityalias_source_alias"),
            models.UniqueConstraint(fields=["alias"], condition=models.Q(source__isnull=True),
                                    name="uniq_commodityalias_generic_alias"),
        ]

    def __str__(self) -> str:
        return f"{self.source.code if self.source else '*'}:{self.alias}"


class City(TimeStamped):
    code = models.SlugField(unique=True)
    name_en = models.CharField(max_length=100)
    name_ur = models.CharField(max_length=100, blank=True)
    province = models.CharField(max_length=60)
    # City-centre point used for weather data (ADR-0013); approximate, not a mandi location.
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)

    class Meta:
        ordering = ["name_en"]
        verbose_name_plural = "cities"

    def __str__(self) -> str:
        return self.name_en


class Market(TimeStamped):
    class MarketType(models.TextChoices):
        WHOLESALE = "wholesale", "Wholesale mandi"
        RETAIL_SURVEY = "retail_survey", "Retail price survey"

    code = models.SlugField(unique=True)
    name = models.CharField(max_length=150)
    city = models.ForeignKey(City, on_delete=models.PROTECT, related_name="markets")
    market_type = models.CharField(max_length=20, choices=MarketType.choices)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["city__name_en", "name"]

    def __str__(self) -> str:
        return self.name


class MarketAlias(TimeStamped):
    market = models.ForeignKey(Market, on_delete=models.CASCADE, related_name="aliases")
    source = models.ForeignKey(DataSource, on_delete=models.CASCADE, related_name="market_aliases")
    alias = models.CharField(max_length=150)
    external_id = models.CharField(max_length=40, blank=True, help_text="The source's own id, e.g. AMIS city id")

    class Meta:
        verbose_name_plural = "market aliases"
        constraints = [models.UniqueConstraint(fields=["source", "alias"], name="uniq_marketalias_source_alias")]

    def __str__(self) -> str:
        return f"{self.source.code}:{self.alias}"
