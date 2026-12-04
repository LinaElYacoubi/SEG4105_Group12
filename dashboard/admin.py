"""Admin registration for consultation outcomes."""
from django.contrib import admin

from .models import ConsultationOutcome


@admin.register(ConsultationOutcome)
class ConsultationOutcomeAdmin(admin.ModelAdmin):
    """List outcomes with their follow-up state."""

    list_display = ('appointment', 'result', 'follow_up_date', 'follow_up_done', 'recorded_by')
    list_filter = ('result', 'follow_up_done')
