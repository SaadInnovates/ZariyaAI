"""Cleaned price observations with provenance, natural-key uniqueness and revision history."""

from django.db import models

from apps.catalog.models import Commodity, Market, Unit
from apps.sources.models import DataSource, RawFetch, TimeStamped

PRICE = dict(max_digits=14, decimal_places=4, null=True, blank=True)


class PriceType(models.TextChoices):
    WHOLESALE = "wholesale", "Wholesale"
    RETAIL = "retail", "Retail"


class QualityStatus(models.TextChoices):
    VALID = "valid"
    SUSPECT = "suspect"
    INVALID = "invalid"


class PriceObservation(TimeStamped):
    """One published price for commodity x market x price type x date x standard unit, from one source.

    Original values and unit are kept; `*_std` values are PKR/kg when the unit is a mass unit,
    otherwise equal to the originals in their own count unit (`unit_std`).
    """

    source = models.ForeignKey(DataSource, on_delete=models.PROTECT, related_name="observations")
    commodity = models.ForeignKey(Commodity, on_delete=models.PROTECT, related_name="observations")
    market = models.ForeignKey(Market, on_delete=models.PROTECT, related_name="observations")
    price_type = models.CharField(max_length=20, choices=PriceType.choices)
    price_date = models.DateField(help_text="Date the price applies to, as published (PKT calendar date)")
    publication_date = models.DateField(null=True, blank=True)
    raw_fetch = models.ForeignKey(RawFetch, on_delete=models.PROTECT, related_name="observations")
    fetched_at = models.DateTimeField()

    unit_original = models.CharField(max_length=60)
    unit_std = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name="+")
    min_price = models.DecimalField(**PRICE)
    max_price = models.DecimalField(**PRICE)
    avg_price = models.DecimalField(**PRICE)
    fqp_price = models.DecimalField(**PRICE, help_text="AMIS 'FQP' column as published")
    min_price_std = models.DecimalField(**PRICE)
    max_price_std = models.DecimalField(**PRICE)
    avg_price_std = models.DecimalField(**PRICE)
    fqp_price_std = models.DecimalField(**PRICE)
    quantity_raw = models.CharField(max_length=40, blank=True)

    quality_status = models.CharField(max_length=10, choices=QualityStatus.choices, default=QualityStatus.VALID)
    quality_flags = models.JSONField(default=list, blank=True)
    revision = models.PositiveIntegerField(default=0, help_text="Increments when the source changes a published value")

    class Meta:
        ordering = ["-price_date", "commodity__name_en"]
        indexes = [models.Index(fields=["commodity", "market", "price_type", "price_date"], name="idx_obs_series_date")]
        constraints = [
            models.UniqueConstraint(fields=["source", "commodity", "market", "price_type", "price_date", "unit_std"],
                                    name="uniq_observation_natural_key"),
            models.CheckConstraint(condition=models.Q(min_price__isnull=True) | models.Q(max_price__isnull=True)
                                   | models.Q(min_price__lte=models.F("max_price")),
                                   name="obs_min_le_max"),
        ]

    def __str__(self) -> str:
        return f"{self.commodity.code}@{self.market.code} {self.price_type} {self.price_date}"


class PriceObservationRevision(models.Model):
    """Previous values of an observation, kept when a re-fetch shows different published numbers."""

    observation = models.ForeignKey(PriceObservation, on_delete=models.CASCADE, related_name="revisions")
    revision = models.PositiveIntegerField()
    previous_values = models.JSONField()
    previous_raw_fetch = models.ForeignKey(RawFetch, on_delete=models.PROTECT, related_name="+")
    replaced_by_raw_fetch = models.ForeignKey(RawFetch, on_delete=models.PROTECT, related_name="+")
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["observation", "revision"]
        constraints = [models.UniqueConstraint(fields=["observation", "revision"], name="uniq_revision_per_obs")]
