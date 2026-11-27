from django.contrib import admin

from apps.prices.models import PriceObservation, PriceObservationRevision


class RevisionInline(admin.TabularInline):
    model = PriceObservationRevision
    fk_name = "observation"
    extra = 0
    can_delete = False
    readonly_fields = ("revision", "previous_values", "previous_raw_fetch", "replaced_by_raw_fetch", "changed_at")


@admin.register(PriceObservation)
class PriceObservationAdmin(admin.ModelAdmin):
    """Observations come only from the pipeline (to keep provenance), so they are view-only here."""

    list_display = ("price_date", "commodity", "market", "price_type", "min_price_std", "max_price_std",
                    "fqp_price_std", "avg_price_std", "unit_std", "quality_status", "source", "revision")
    list_filter = ("source", "price_type", "quality_status", "commodity", "market__city")
    date_hierarchy = "price_date"
    search_fields = ("commodity__name_en", "market__name")
    inlines = [RevisionInline]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
