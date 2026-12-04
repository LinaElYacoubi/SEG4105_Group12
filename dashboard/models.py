"""Data model for consultation outcomes and follow-ups (activity E2)."""
from django.conf import settings
from django.db import models

from booking.models import Appointment
from requests_app.models import SupportRequest


class ConsultationOutcome(models.Model):
    """What happened in a consultation and whether a follow-up is needed."""

    class Result(models.TextChoices):
        """Possible results of a consultation."""

        RESOLVED = 'resolved', 'Resolved'
        FOLLOW_UP = 'follow_up', 'Needs follow-up'
        ESCALATED = 'escalated', 'Escalated'

    appointment = models.OneToOneField(
        Appointment, on_delete=models.CASCADE, related_name='outcome'
    )
    related_request = models.ForeignKey(
        SupportRequest,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='consultation_outcomes',
    )
    result = models.CharField(max_length=20, choices=Result.choices)
    notes = models.TextField(blank=True)
    follow_up_date = models.DateField(null=True, blank=True)
    follow_up_done = models.BooleanField(default=False)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='recorded_outcomes',
    )
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'consultation_outcome'
        ordering = ['-recorded_at']

    @property
    def follow_up_pending(self):
        """True when a follow-up date is set and not yet done."""
        return self.follow_up_date is not None and not self.follow_up_done

    def __str__(self):
        return f'{self.appointment} -> {self.get_result_display()}'
