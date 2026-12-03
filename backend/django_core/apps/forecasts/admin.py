"""Forecast tables are written only by commands (sync_model_registry, regenerate_forecasts): view-only in the admin.
Promotion happens through the registry gate (rule 8), never by editing a row here."""

from django.contrib import admin

from apps.forecasts.models import ForecastPoint, ForecastRun, ModelVersion, SeriesForecastStatus


class ReadOnly(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ModelVersion)
class ModelVersionAdmin(ReadOnly):
    list_display = ("name", "version", "family", "stage", "trained_until", "promoted_at")
    list_filter = ("stage", "family")


@admin.register(ForecastRun)
class ForecastRunAdmin(ReadOnly):
    list_display = ("id", "started_at", "status", "model_name", "model_version_label", "n_served", "n_unavailable", "n_failed")
    list_filter = ("status",)


@admin.register(ForecastPoint)
class ForecastPointAdmin(ReadOnly):
    list_display = ("run", "commodity", "market", "horizon", "target_week", "yhat")
    list_filter = ("commodity", "market", "horizon")


@admin.register(SeriesForecastStatus)
class SeriesForecastStatusAdmin(ReadOnly):
    list_display = ("commodity", "market", "status", "reason", "last_observation_date", "updated_at")
    list_filter = ("status",)
