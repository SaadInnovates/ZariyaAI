"""Forecast store (ARCHITECTURE §4/§5.3): model versions mirrored from the file registry, forecast runs, points, and
the latest per-series serving status. The frontend reads only these tables — it works while FastAPI is down."""

from django.db import models

from apps.catalog.models import Commodity, Market


class ModelVersion(models.Model):
    """Mirror of artifacts/models/<name>/<version>/metadata.json. `stage` follows production.json (rule 8):
    `sync_model_registry` is the only writer, and it sets PRODUCTION only for the pointer's model."""

    class Stage(models.TextChoices):
        CANDIDATE = "candidate"
        PRODUCTION = "production"
        ARCHIVED = "archived"

    name = models.CharField(max_length=80)
    version = models.CharField(max_length=80)
    family = models.CharField(max_length=40)
    stage = models.CharField(max_length=12, choices=Stage.choices, default=Stage.CANDIDATE)
    horizons = models.JSONField(default=list)
    metrics_by_horizon = models.JSONField(default=dict)
    data_snapshot = models.CharField(max_length=120, blank=True)
    trained_until = models.DateField(null=True, blank=True)
    code_commit = models.CharField(max_length=40, blank=True)
    metadata = models.JSONField(default=dict)
    promoted_at = models.DateTimeField(null=True, blank=True)
    promoted_by = models.CharField(max_length=120, blank=True)
    synced_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-promoted_at", "name", "-version"]
        constraints = [models.UniqueConstraint(fields=["name", "version"], name="uniq_model_version")]

    def __str__(self):
        return f"{self.name}/{self.version} ({self.stage})"


class ForecastRun(models.Model):
    class Status(models.TextChoices):
        RUNNING = "running"
        SUCCESS = "success"
        PARTIAL = "partial"       # some series failed with a model/data error
        FAILED = "failed"         # ML service down or no production model: nothing stored, older forecasts kept

    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.RUNNING)
    model_name = models.CharField(max_length=80, blank=True)
    model_version_label = models.CharField(max_length=80, blank=True)
    model_version = models.ForeignKey(ModelVersion, on_delete=models.SET_NULL, null=True, blank=True, related_name="runs")
    n_served = models.PositiveSmallIntegerField(default=0)
    n_unavailable = models.PositiveSmallIntegerField(default=0)
    n_failed = models.PositiveSmallIntegerField(default=0)
    error_summary = models.TextField(blank=True)

    class Meta:
        ordering = ["-started_at", "-id"]

    def __str__(self):
        return f"forecast run {self.pk} {self.status}"


class ForecastPoint(models.Model):
    run = models.ForeignKey(ForecastRun, on_delete=models.CASCADE, related_name="points")
    commodity = models.ForeignKey(Commodity, on_delete=models.PROTECT, related_name="+")
    market = models.ForeignKey(Market, on_delete=models.PROTECT, related_name="+")
    origin_week = models.DateField(help_text="Last complete W-WED week the forecast starts from")
    based_on_last_observation_date = models.DateField()
    horizon = models.PositiveSmallIntegerField(help_text="Weeks ahead")
    target_week = models.DateField(help_text="W-WED week end the forecast is for (weekly mean price)")
    yhat = models.DecimalField(max_digits=12, decimal_places=2, help_text="PKR/kg")
    yhat_lower = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True,
                                     help_text="PKR/kg, 10 % quantile (80 % range); null for point-only models")
    yhat_upper = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True,
                                     help_text="PKR/kg, 90 % quantile (80 % range); null for point-only models")
    warnings = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["run", "commodity", "market", "horizon"]
        constraints = [models.UniqueConstraint(fields=["run", "commodity", "market", "horizon"], name="uniq_forecast_point")]


class SeriesForecastStatus(models.Model):
    """Latest outcome per in-scope series, so the UI can always say WHY a forecast is missing."""

    class Status(models.TextChoices):
        SERVED = "served"
        UNAVAILABLE = "unavailable"   # refused by the ADR-0012 serving gate or the ADR-0015 per-series check (reason)
        OUT_OF_SEASON = "out_of_season"   # seasonal commodity outside the weeks AMIS usually publishes it (ADR-0015)
        FAILED = "failed"             # model/data error on the last run; the last good forecast stays listed

    commodity = models.ForeignKey(Commodity, on_delete=models.PROTECT, related_name="+")
    market = models.ForeignKey(Market, on_delete=models.PROTECT, related_name="+")
    status = models.CharField(max_length=16, choices=Status.choices)
    reason = models.TextField(blank=True)
    last_observation_date = models.DateField(null=True, blank=True)
    last_run = models.ForeignKey(ForecastRun, on_delete=models.SET_NULL, null=True, related_name="+")
    last_success_run = models.ForeignKey(ForecastRun, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["commodity", "market"]
        constraints = [models.UniqueConstraint(fields=["commodity", "market"], name="uniq_series_forecast_status")]
