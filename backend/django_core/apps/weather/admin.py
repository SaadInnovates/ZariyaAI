from django.contrib import admin

from apps.weather.models import WeatherDaily


@admin.register(WeatherDaily)
class WeatherDailyAdmin(admin.ModelAdmin):
    """Weather comes only from the pipeline (provenance), so it is view-only here."""

    list_display = ("weather_date", "city", "temp_min_c", "temp_mean_c", "temp_max_c", "precipitation_mm",
                    "source", "revision")
    list_filter = ("city", "source")
    date_hierarchy = "weather_date"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
