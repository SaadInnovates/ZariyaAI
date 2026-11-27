from django.db import models


class TimeStamped(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class DataSource(TimeStamped):
    class AccessMethod(models.TextChoices):
        API = "api", "API"
        HTML = "html", "HTML page"
        HTML_FORM = "html_form", "HTML form"
        FILE_DOWNLOAD = "file_download", "File download"
        MANUAL_IMPORT = "manual_import", "Manual import"

    code = models.SlugField(unique=True)
    name = models.CharField(max_length=200)
    base_url = models.URLField(max_length=500)
    access_method = models.CharField(max_length=20, choices=AccessMethod.choices)
    default_price_type = models.CharField(max_length=20, blank=True, null=True)
    # freshness thresholds - set from the verified publication cadence, not assumed
    expected_interval_days = models.PositiveSmallIntegerField(default=1)
    delayed_after_days = models.PositiveSmallIntegerField(default=2)
    stale_after_days = models.PositiveSmallIntegerField(default=4)
    unavailable_after_failures = models.PositiveSmallIntegerField(default=3)
    terms_notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["code"]
        constraints = [models.CheckConstraint(condition=models.Q(stale_after_days__gte=models.F("delayed_after_days")),
                                              name="stale_after_ge_delayed_after")]

    def __str__(self) -> str:
        return self.code


class RawFetch(TimeStamped):
    """One payload in the immutable raw zone (data/raw), referenced for provenance."""

    class Status(models.TextChoices):
        FETCHED = "fetched"
        PARSED = "parsed"
        FAILED = "failed"

    source = models.ForeignKey(DataSource, on_delete=models.PROTECT, related_name="raw_fetches")
    sha256 = models.CharField(max_length=64)
    file_path = models.CharField(max_length=500, help_text="Path relative to the repository root")
    request_url = models.URLField(max_length=1000)
    request_meta = models.JSONField(default=dict, blank=True)
    fetched_at = models.DateTimeField()
    http_status = models.PositiveSmallIntegerField(null=True, blank=True)
    byte_size = models.PositiveIntegerField(default=0)
    publication_date = models.DateField(null=True, blank=True)
    adapter_version = models.CharField(max_length=40)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.FETCHED)

    class Meta:
        ordering = ["-fetched_at"]
        constraints = [models.UniqueConstraint(fields=["source", "sha256"], name="uniq_rawfetch_source_sha256")]

    def __str__(self) -> str:
        return f"{self.source.code}:{self.sha256[:8]}"
