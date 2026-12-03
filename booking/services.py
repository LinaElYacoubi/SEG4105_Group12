"""Business logic for booking, cancelling, rescheduling and e-mailing."""
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import Appointment, ConsultationSlot


class BookingError(Exception):
    """Raised when a booking operation is not allowed."""


class SlotUnavailable(BookingError):
    """The slot is already taken or no longer exists."""


class NotAllowed(BookingError):
    """The user may not change this appointment."""


def available_slots(now=None):
    """Future slots with no active appointment."""
    now = now or timezone.now()
    return (
        ConsultationSlot.objects.filter(starts_at__gt=now)
        .exclude(appointments__status=Appointment.BOOKED)
        .select_related('staff')
    )


def _lock_free_slot(slot_id, now):
    """Lock the slot row and ensure it can still be booked."""
    try:
        slot = ConsultationSlot.objects.select_for_update().get(pk=slot_id)
    except ConsultationSlot.DoesNotExist as exc:
        raise SlotUnavailable('That slot does not exist.') from exc
    if slot.starts_at <= now:
        raise SlotUnavailable('That slot is in the past.')
    if slot.appointments.filter(status=Appointment.BOOKED).exists():
        raise SlotUnavailable('That slot has just been taken.')
    return slot


def _create(requester, slot):
    try:
        with transaction.atomic():
            return Appointment.objects.create(slot=slot, requester=requester)
    except IntegrityError as exc:  # partial unique index lost a race
        raise SlotUnavailable('That slot has just been taken.') from exc


def book_slot(requester, slot_id, now=None):
    """FR-02: book a slot; never more than one active appointment per slot."""
    now = now or timezone.now()
    with transaction.atomic():
        slot = _lock_free_slot(slot_id, now)
        appointment = _create(requester, slot)
        transaction.on_commit(lambda: send_confirmation(appointment.pk))
    return appointment


def cancel_appointment(requester, appointment_id, now=None):
    """Cancel an active appointment owned by ``requester``."""
    now = now or timezone.now()
    with transaction.atomic():
        appointment = _owned_active(requester, appointment_id)
        appointment.status = Appointment.CANCELLED
        appointment.cancelled_at = now
        appointment.save(update_fields=['status', 'cancelled_at'])
    return appointment


def reschedule_appointment(requester, appointment_id, new_slot_id, now=None):
    """Move an appointment to another free slot in one transaction."""
    now = now or timezone.now()
    with transaction.atomic():
        old = _owned_active(requester, appointment_id)
        new_slot = _lock_free_slot(new_slot_id, now)
        old.status = Appointment.CANCELLED
        old.cancelled_at = now
        old.save(update_fields=['status', 'cancelled_at'])
        appointment = _create(requester, new_slot)
        transaction.on_commit(lambda: send_confirmation(appointment.pk))
    return appointment


def _owned_active(requester, appointment_id):
    try:
        appointment = (
            Appointment.objects.select_for_update()
            .select_related('slot')
            .get(pk=appointment_id)
        )
    except Appointment.DoesNotExist as exc:
        raise NotAllowed('Appointment not found.') from exc
    if appointment.requester_id != requester.pk:
        raise NotAllowed('This appointment belongs to another user.')
    if not appointment.is_active:
        raise NotAllowed('This appointment is already cancelled.')
    return appointment


def send_confirmation(appointment_id):
    """FR-06: confirmation e-mail after a successful booking."""
    appointment = Appointment.objects.select_related('slot__staff', 'requester').get(
        pk=appointment_id
    )
    slot = appointment.slot
    body = (
        f'Hello {appointment.requester.get_username()},\n\n'
        f'Your appointment with {slot.staff.get_username()} is confirmed for '
        f'{slot.starts_at:%A %Y-%m-%d at %H:%M} (UTC).\n'
    )
    return send_mail(
        'Appointment confirmation',
        body,
        settings.DEFAULT_FROM_EMAIL,
        [appointment.requester.email],
    )


def reminder_eligible(appointment):
    """FR-07: booked at least 24 h before the start of the slot."""
    lead = timedelta(hours=settings.REMINDER_LEAD_HOURS)
    return appointment.booked_at <= appointment.slot.starts_at - lead


def send_due_reminders(now=None):
    """Send the 24-hour reminders that are due; returns how many were sent."""
    now = now or timezone.now()
    lead = timedelta(hours=settings.REMINDER_LEAD_HOURS)
    due = Appointment.objects.filter(
        status=Appointment.BOOKED,
        reminder_sent_at__isnull=True,
        slot__starts_at__gt=now,
        slot__starts_at__lte=now + lead,
    ).select_related('slot__staff', 'requester')
    sent = 0
    for appointment in due:
        if not reminder_eligible(appointment):
            continue
        with transaction.atomic():
            claimed = Appointment.objects.filter(
                pk=appointment.pk, reminder_sent_at__isnull=True
            ).update(reminder_sent_at=now)
        if not claimed:
            continue  # another worker already sent it
        send_mail(
            'Appointment reminder',
            f'Reminder: your appointment with '
            f'{appointment.slot.staff.get_username()} starts at '
            f'{appointment.slot.starts_at:%Y-%m-%d %H:%M} (UTC).',
            settings.DEFAULT_FROM_EMAIL,
            [appointment.requester.email],
        )
        sent += 1
    return sent
