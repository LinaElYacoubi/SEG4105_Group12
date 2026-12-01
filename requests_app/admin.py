from django.contrib import admin

from .models import RequestStatusHistory, SupportRequest


class RequestStatusHistoryInline(admin.TabularInline):
    model = RequestStatusHistory
    extra = 0
    readonly_fields = ("from_status", "to_status", "changed_by", "changed_at", "note")
    can_delete = False


@admin.register(SupportRequest)
class SupportRequestAdmin(admin.ModelAdmin):
    list_display = ("reference", "title", "requester", "category", "status", "assigned_to", "created_at")
    list_filter = ("status", "category")
    search_fields = ("reference", "title", "requester__username")
    readonly_fields = ("reference", "created_at", "updated_at")
    inlines = [RequestStatusHistoryInline]


@admin.register(RequestStatusHistory)
class RequestStatusHistoryAdmin(admin.ModelAdmin):
    list_display = ("request", "from_status", "to_status", "changed_by", "changed_at")
    list_filter = ("to_status",)
