"""Unit, integration and concurrency tests for the booking module."""
# Test method names are descriptive, so per-method docstrings add no value.
# pylint: disable=missing-function-docstring,missing-class-docstring
import threading
from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.db import IntegrityError, connection, connections, transaction
from django.test import Client, TestCase, TransactionTestCase, skipUnlessDBFeature
from django.urls import reverse
from django.utils import timezone

from . import services
from .models import Appointment, ConsultationSlot

User = get_user_model()


def make_users():
    """Create a provider and two client accounts."""
    provider = User.objects.create_user('prov', 'prov@example.com', 'pw-Prov-123')
    alice = User.objects.create_user('alice', 'alice@example.com', 'pw-Alice-123')
    bob = User.objects.create_user('bob', 'bob@example.com', 'pw-Bob-12345')
    return provider, alice, bob


def make_slot(provider, hours_ahead=48):
    """Create a one-hour slot starting ``hours_ahead`` from now."""
    start = timezone.now() + timedelta(hours=hours_ahead)
    return ConsultationSlot.objects.create(
        staff=provider, starts_at=start, ends_at=start + timedelta(hours=1)
    )


class BookingServiceTests(TestCase):
    def setUp(self):
        self.provider, self.alice, self.bob = make_users()
        self.slot = make_slot(self.provider)

    def test_book_creates_active_appointment(self):
        appt = services.book_slot(self.alice, self.slot.pk)
        self.assertEqual(appt.status, Appointment.BOOKED)
        self.assertEqual(appt.requester, self.alice)

    def test_second_booking_of_same_slot_rejected(self):
        services.book_slot(self.alice, self.slot.pk)
        with self.assertRaises(services.SlotUnavailable):
            services.book_slot(self.bob, self.slot.pk)
        self.assertEqual(self.slot.appointments.filter(status='booked').count(), 1)

    def test_unknown_slot_rejected(self):
        with self.assertRaises(services.SlotUnavailable):
            services.book_slot(self.alice, 999999)

    def test_past_slot_rejected(self):
        past = make_slot(self.provider, hours_ahead=-3)
        with self.assertRaises(services.SlotUnavailable):
            services.book_slot(self.alice, past.pk)

    def test_database_constraint_blocks_duplicate_active(self):
        Appointment.objects.create(slot=self.slot, requester=self.alice)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Appointment.objects.create(slot=self.slot, requester=self.bob)

    def test_cancelled_appointment_frees_slot(self):
        appt = services.book_slot(self.alice, self.slot.pk)
        services.cancel_appointment(self.alice, appt.pk)
        appt.refresh_from_db()
        self.assertEqual(appt.status, Appointment.CANCELLED)
        self.assertIsNotNone(appt.cancelled_at)
        again = services.book_slot(self.bob, self.slot.pk)
        self.assertEqual(again.requester, self.bob)

    def test_cancel_other_users_appointment_rejected(self):
        appt = services.book_slot(self.alice, self.slot.pk)
        with self.assertRaises(services.NotAllowed):
            services.cancel_appointment(self.bob, appt.pk)

    def test_cancel_twice_rejected(self):
        appt = services.book_slot(self.alice, self.slot.pk)
        services.cancel_appointment(self.alice, appt.pk)
        with self.assertRaises(services.NotAllowed):
            services.cancel_appointment(self.alice, appt.pk)

    def test_cancel_unknown_rejected(self):
        with self.assertRaises(services.NotAllowed):
            services.cancel_appointment(self.alice, 123456)

    def test_reschedule_moves_appointment(self):
        other = make_slot(self.provider, hours_ahead=72)
        appt = services.book_slot(self.alice, self.slot.pk)
        new = services.reschedule_appointment(self.alice, appt.pk, other.pk)
        appt.refresh_from_db()
        self.assertEqual(appt.status, Appointment.CANCELLED)
        self.assertEqual(new.slot, other)
        self.assertEqual(self.slot.appointments.filter(status='booked').count(), 0)

    def test_reschedule_to_taken_slot_keeps_original(self):
        other = make_slot(self.provider, hours_ahead=72)
        services.book_slot(self.bob, other.pk)
        appt = services.book_slot(self.alice, self.slot.pk)
        with self.assertRaises(services.SlotUnavailable):
            services.reschedule_appointment(self.alice, appt.pk, other.pk)
        appt.refresh_from_db()
        self.assertEqual(appt.status, Appointment.BOOKED)

    def test_reschedule_to_same_slot_rejected(self):
        appt = services.book_slot(self.alice, self.slot.pk)
        with self.assertRaises(services.SlotUnavailable):
            services.reschedule_appointment(self.alice, appt.pk, self.slot.pk)

    def test_available_slots_excludes_booked_and_past(self):
        make_slot(self.provider, hours_ahead=-5)
        services.book_slot(self.alice, self.slot.pk)
        free = make_slot(self.provider, hours_ahead=96)
        self.assertEqual(list(services.available_slots()), [free])

    def test_lost_race_on_unique_index_reports_taken(self):
        with mock.patch.object(Appointment.objects, 'create', side_effect=IntegrityError):
            with self.assertRaises(services.SlotUnavailable):
                services.book_slot(self.alice, self.slot.pk)

    def test_str_methods(self):
        appt = Appointment.objects.create(slot=self.slot, requester=self.alice)
        self.assertIn('alice', str(appt))
        self.assertIn('prov', str(self.slot))


class EmailTests(TestCase):
    def setUp(self):
        self.provider, self.alice, self.bob = make_users()
        self.slot = make_slot(self.provider)

    def test_confirmation_email_sent_on_commit(self):
        with self.captureOnCommitCallbacks(execute=True):
            services.book_slot(self.alice, self.slot.pk)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['alice@example.com'])
        self.assertIn('confirmed', mail.outbox[0].body)

    def test_no_confirmation_when_booking_fails(self):
        services.book_slot(self.alice, self.slot.pk)
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            with self.assertRaises(services.SlotUnavailable):
                services.book_slot(self.bob, self.slot.pk)
        self.assertEqual(len(mail.outbox), 0)

    def test_reminder_sent_for_appointment_booked_over_24h_ahead(self):
        appt = services.book_slot(self.alice, self.slot.pk)
        now = self.slot.starts_at - timedelta(hours=23)
        self.assertEqual(services.send_due_reminders(now), 1)
        appt.refresh_from_db()
        self.assertIsNotNone(appt.reminder_sent_at)
        self.assertEqual(mail.outbox[-1].subject, 'Appointment reminder')

    def test_reminder_not_sent_twice(self):
        services.book_slot(self.alice, self.slot.pk)
        now = self.slot.starts_at - timedelta(hours=23)
        services.send_due_reminders(now)
        self.assertEqual(services.send_due_reminders(now), 0)

    def test_reminder_skipped_when_another_worker_claimed_it(self):
        appt = services.book_slot(self.alice, self.slot.pk)
        now = self.slot.starts_at - timedelta(hours=23)

        def other_worker_wins(candidate):
            Appointment.objects.filter(pk=candidate.pk).update(reminder_sent_at=now)
            return True

        mail.outbox.clear()
        with mock.patch.object(services, 'reminder_eligible', side_effect=other_worker_wins):
            self.assertEqual(services.send_due_reminders(now), 0)
        self.assertEqual(len(mail.outbox), 0)
        appt.refresh_from_db()
        self.assertIsNotNone(appt.reminder_sent_at)

    def test_reminder_not_sent_too_early(self):
        services.book_slot(self.alice, self.slot.pk)
        now = self.slot.starts_at - timedelta(hours=30)
        self.assertEqual(services.send_due_reminders(now), 0)

    def test_no_reminder_when_booked_less_than_24h_ahead(self):
        soon = make_slot(self.provider, hours_ahead=5)
        services.book_slot(self.alice, soon.pk)
        now = soon.starts_at - timedelta(hours=2)
        self.assertEqual(services.send_due_reminders(now), 0)

    def test_no_reminder_for_cancelled(self):
        appt = services.book_slot(self.alice, self.slot.pk)
        services.cancel_appointment(self.alice, appt.pk)
        now = self.slot.starts_at - timedelta(hours=23)
        self.assertEqual(services.send_due_reminders(now), 0)

    def test_management_commands(self):
        services.book_slot(self.alice, self.slot.pk)
        call_command('send_reminders', verbosity=0)
        call_command('seed_slots', slots=3, verbosity=0)
        call_command('seed_load_users', verbosity=0)
        call_command('seed_load_users', verbosity=0)  # idempotent
        self.assertEqual(User.objects.filter(username__startswith='load').count(), 50)
        staff_slots = ConsultationSlot.objects.filter(staff__username='staff1')
        self.assertEqual(staff_slots.count(), 3)


class ViewTests(TestCase):
    def setUp(self):
        self.provider, self.alice, self.bob = make_users()
        self.slot = make_slot(self.provider)
        self.client = Client()

    def test_login_required(self):
        resp = self.client.get(reverse('booking:slot_list'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/accounts/login/', resp['Location'])

    def test_login_page_renders(self):
        self.assertEqual(self.client.get(reverse('accounts:login')).status_code, 200)

    def test_full_booking_flow(self):
        self.client.login(username='alice', password='pw-Alice-123')
        self.assertContains(self.client.get(reverse('booking:slot_list')), 'Book')
        resp = self.client.post(reverse('booking:book', args=[self.slot.pk]), follow=True)
        self.assertContains(resp, 'Appointment booked')
        appt = Appointment.objects.get()
        other = make_slot(self.provider, hours_ahead=72)
        resp = self.client.post(
            reverse('booking:reschedule', args=[appt.pk]), {'slot': other.pk}, follow=True
        )
        self.assertContains(resp, 'rescheduled')
        new = Appointment.objects.get(status='booked')
        resp = self.client.post(reverse('booking:cancel', args=[new.pk]), follow=True)
        self.assertContains(resp, 'cancelled')

    def test_double_booking_shows_error(self):
        services.book_slot(self.bob, self.slot.pk)
        self.client.login(username='alice', password='pw-Alice-123')
        resp = self.client.post(reverse('booking:book', args=[self.slot.pk]), follow=True)
        self.assertContains(resp, 'just been taken')

    def test_get_not_allowed_on_book(self):
        self.client.login(username='alice', password='pw-Alice-123')
        resp = self.client.get(reverse('booking:book', args=[self.slot.pk]))
        self.assertEqual(resp.status_code, 405)

    def test_cannot_cancel_foreign_appointment_via_view(self):
        appt = services.book_slot(self.bob, self.slot.pk)
        self.client.login(username='alice', password='pw-Alice-123')
        resp = self.client.post(reverse('booking:cancel', args=[appt.pk]), follow=True)
        self.assertContains(resp, 'belongs to another user')
        appt.refresh_from_db()
        self.assertTrue(appt.is_active)

    def test_reschedule_foreign_returns_404(self):
        appt = services.book_slot(self.bob, self.slot.pk)
        self.client.login(username='alice', password='pw-Alice-123')
        resp = self.client.post(reverse('booking:reschedule', args=[appt.pk]), {'slot': 1})
        self.assertEqual(resp.status_code, 404)

    def test_reschedule_without_slot_shows_error(self):
        appt = services.book_slot(self.alice, self.slot.pk)
        self.client.login(username='alice', password='pw-Alice-123')
        resp = self.client.post(reverse('booking:reschedule', args=[appt.pk]), {}, follow=True)
        self.assertContains(resp, 'Choose a new slot')

    def test_reschedule_conflict_shows_error(self):
        other = make_slot(self.provider, hours_ahead=72)
        services.book_slot(self.bob, other.pk)
        appt = services.book_slot(self.alice, self.slot.pk)
        self.client.login(username='alice', password='pw-Alice-123')
        resp = self.client.post(
            reverse('booking:reschedule', args=[appt.pk]), {'slot': other.pk}, follow=True
        )
        self.assertContains(resp, 'just been taken')


@skipUnlessDBFeature('has_select_for_update')  # not on SQLite: needs row locks (PostgreSQL)
class ConcurrentBookingTests(TransactionTestCase):
    """FR-02: simultaneous attempts on one slot -> exactly one success."""

    def test_simultaneous_bookings_one_winner(self):
        provider = User.objects.create_user('prov', 'p@example.com', 'x')
        users = [User.objects.create_user(f'u{i}', f'u{i}@example.com', 'x') for i in range(20)]
        slot = make_slot(provider)
        barrier = threading.Barrier(len(users))
        results = []

        def attempt(user):
            try:
                barrier.wait(timeout=10)
                services.book_slot(user, slot.pk)
                results.append('ok')
            except services.SlotUnavailable:
                results.append('taken')
            finally:
                connections.close_all()

        threads = [threading.Thread(target=attempt, args=(u,)) for u in users]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(results.count('ok'), 1)
        self.assertEqual(results.count('taken'), len(users) - 1)
        self.assertEqual(Appointment.objects.filter(slot=slot, status='booked').count(), 1)
        self.assertTrue(connection.vendor in ('postgresql', 'sqlite'))
