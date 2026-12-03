"""Django admin registrations for the booking module."""
from django.contrib import admin

from .models import Appointment, ConsultationSlot


@admin.register(ConsultationSlot)
class ConsultationSlotAdmin(admin.ModelAdmin):
    """Admin view for slots."""

    list_display = ('staff', 'starts_at', 'ends_at')
    list_filter = ('staff',)


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    """Admin view for appointments."""

    list_display = ('requester', 'slot', 'status', 'booked_at', 'reminder_sent_at')
    list_filter = ('status',)
