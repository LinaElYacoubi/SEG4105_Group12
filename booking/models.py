"""Data model for the appointment booking module (FR-02)."""
from django.conf import settings
from django.db import models
from django.db.models import Q


class ConsultationSlot(models.Model):
    """A bookable time slot offered by a staff member."""

    staff = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='slots',
    )
    starts_at = models.DateTimeField(db_index=True)
    ends_at = models.DateTimeField()

    class Meta:
        db_table = 'consultation_slot'
        ordering = ['starts_at']
        constraints = [
            models.UniqueConstraint(
                fields=['staff', 'starts_at'], name='unique_slot_per_staff_start'
            ),
            models.CheckConstraint(
                condition=Q(ends_at__gt=models.F('starts_at')), name='slot_ends_after_start'
            ),
        ]

    def __str__(self):
        return f'{self.staff} {self.starts_at:%Y-%m-%d %H:%M}'


class Appointment(models.Model):
    """A requester's reservation of a slot."""

    BOOKED = 'booked'
    CANCELLED = 'cancelled'
    STATUS_CHOICES = [(BOOKED, 'Booked'), (CANCELLED, 'Cancelled')]

    slot = models.ForeignKey(
        ConsultationSlot, on_delete=models.PROTECT, related_name='appointments'
    )
    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='appointments',
    )
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=BOOKED)
    booked_at = models.DateTimeField(auto_now_add=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    reminder_sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'appointment'
        ordering = ['slot__starts_at']
        constraints = [
            # FR-02: at most one ACTIVE appointment per slot, enforced by the
            # database so simultaneous requests cannot both succeed.
            models.UniqueConstraint(
                fields=['slot'],
                condition=Q(status='booked'),
                name='one_active_appointment_per_slot',
            ),
        ]

    @property
    def is_active(self):
        """True while the appointment has not been cancelled."""
        return self.status == self.BOOKED

    def __str__(self):
        return f'{self.requester} -> {self.slot} ({self.status})'
