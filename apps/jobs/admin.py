from django.contrib import admin

from .models import Job


@admin.register(Job)
class TaskMonitor(admin.ModelAdmin):
    """Only show operational metadata, never job inputs, results or lease secrets."""
    list_display = ("id", "owner", "kind", "status", "stage", "completed", "total", "created_at")
    list_filter = ("status", "kind")
    list_select_related = ("owner",)
    search_fields = ("owner__username", "trace_id", "id")
    fields = (*list_display, "trace_id")
    readonly_fields = fields
    ordering = ("-created_at",)
    actions = None

    def has_view_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_superuser

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
