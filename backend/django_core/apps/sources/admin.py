from django.contrib import admin

from apps.sources.models import DataSource, RawFetch


@admin.register(DataSource)
class DataSourceAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "access_method", "default_price_type", "expected_interval_days",
                    "delayed_after_days", "stale_after_days", "is_active")
    list_filter = ("is_active", "access_method")


@admin.register(RawFetch)
class RawFetchAdmin(admin.ModelAdmin):
    """Provenance records are written by ingestion only, so they are read-only here."""

    list_display = ("source", "sha256", "fetched_at", "http_status", "publication_date", "status")
    list_filter = ("source", "status")
    search_fields = ("sha256", "request_url")
    date_hierarchy = "fetched_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
