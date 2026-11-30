"""Job and ingestion run logs, plus row-level data-quality issues."""

from django.db import models

from apps.sources.models import DataSource, RawFetch


class IngestionRun(models.Model):
    class Mode(models.TextChoices):
        BACKFILL = "backfill"
        INCREMENTAL = "incremental"
        MANUAL = "manual"
        REPROCESS = "reprocess"

    class Status(models.TextChoices):
        RUNNING = "running"
        SUCCESS = "success"
        PARTIAL = "partial"
        FAILED = "failed"
        SKIPPED = "skipped"

    job_name = models.CharField(max_length=80)
    source = models.ForeignKey(DataSource, on_delete=models.PROTECT, null=True, blank=True, related_name="runs")
    mode = models.CharField(max_length=12, choices=Mode.choices)
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.RUNNING)
    attempts = models.PositiveSmallIntegerField(default=1)
    rows_fetched = models.PositiveIntegerField(default=0)
    rows_inserted = models.PositiveIntegerField(default=0)
    rows_updated = models.PositiveIntegerField(default=0)
    rows_unchanged = models.PositiveIntegerField(default=0)
    rows_rejected = models.PositiveIntegerField(default=0)
    parameters = models.JSONField(default=dict, blank=True)
    error_summary = models.TextField(blank=True)

    class Meta:
        ordering = ["-started_at"]

    def __str__(self) -> str:
        return f"{self.job_name} {self.started_at:%Y-%m-%d %H:%M} {self.status}"


class IngestionIssue(models.Model):
    run = models.ForeignKey(IngestionRun, on_delete=models.CASCADE, related_name="issues")
    raw_fetch = models.ForeignKey(RawFetch, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    code = models.CharField(max_length=80, help_text="e.g. unmapped_commodity, min_gt_max, superseded_in_batch")
    message = models.TextField(blank=True)
    raw_values = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
