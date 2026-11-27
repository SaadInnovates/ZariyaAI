from django.contrib import admin

from apps.ingestion.models import IngestionIssue, IngestionRun


class IssueInline(admin.TabularInline):
    model = IngestionIssue
    extra = 0
    can_delete = False
    readonly_fields = ("code", "message", "raw_values", "raw_fetch", "created_at")


@admin.register(IngestionRun)
class IngestionRunAdmin(admin.ModelAdmin):
    list_display = ("job_name", "source", "mode", "status", "started_at", "finished_at", "rows_inserted",
                    "rows_updated", "rows_unchanged", "rows_rejected")
    list_filter = ("status", "mode", "source")
    inlines = [IssueInline]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(IngestionIssue)
class IngestionIssueAdmin(admin.ModelAdmin):
    list_display = ("code", "run", "message", "created_at")
    list_filter = ("code",)
    search_fields = ("message",)
