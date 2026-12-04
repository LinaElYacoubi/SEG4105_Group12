"""Tests for assignment (FR-04), outcomes (E2), dashboard (E3) and permissions (NFR-04)."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.roles import COORDINATOR, REQUESTER, SUPPORT_STAFF, set_role
from booking.models import Appointment, ConsultationSlot
from requests_app import services as request_services

from . import services
from .models import ConsultationOutcome


def make_user(username, role):
    """Create a user with one role."""
    user = get_user_model().objects.create_user(username, f'{username}@example.edu', 'pw')
    set_role(user, role)
    return user


class Fixtures(TestCase):  # pylint: disable=too-many-instance-attributes
    """Shared users, a request and a past consultation."""

    def setUp(self):
        self.alice = make_user('alice', REQUESTER)
        self.bob = make_user('bob', REQUESTER)
        self.sam = make_user('sam', SUPPORT_STAFF)
        self.tina = make_user('tina', SUPPORT_STAFF)
        self.carla = make_user('carla', COORDINATOR)
        self.req = request_services.create_request(
            requester=self.alice, title='Wi-Fi down', description='x', category='network'
        )
        start = timezone.now() - timedelta(hours=2)
        self.slot = ConsultationSlot.objects.create(
            staff=self.sam, starts_at=start, ends_at=start + timedelta(hours=1)
        )
        self.appt = Appointment.objects.create(slot=self.slot, requester=self.alice)

    def assign(self, staff=None, by=None):
        """Assign the shared request."""
        return services.assign_request(self.req, staff or self.sam, by=by or self.carla)


class AssignServiceTests(Fixtures):
    """FR-04 / FR-05 rules."""

    def test_assign_sets_staff_status_and_history(self):
        """Assign sets staff status and history."""
        self.assign()
        self.req.refresh_from_db()
        self.assertEqual(self.req.assigned_to, self.sam)
        self.assertEqual(self.req.status, 'assigned')
        last = self.req.history.order_by('-changed_at', '-pk').first()
        self.assertEqual(last.changed_by, self.carla)
        self.assertEqual((last.from_status, last.to_status), ('submitted', 'assigned'))
        self.assertIn('sam', last.note)

    def test_reassign_keeps_status_and_adds_history(self):
        """Reassign keeps status and adds history."""
        self.assign()
        request_services.change_status(self.req, 'in_progress', user=self.sam)
        self.assign(staff=self.tina)
        self.req.refresh_from_db()
        self.assertEqual(self.req.assigned_to, self.tina)
        self.assertEqual(self.req.status, 'in_progress')
        self.assertEqual(self.req.history.count(), 4)

    def test_same_staff_twice_adds_no_history(self):
        """Same staff twice adds no history."""
        self.assign()
        self.assign()
        self.assertEqual(self.req.history.count(), 2)

    def test_only_coordinator_can_assign(self):
        """Only coordinator can assign."""
        with self.assertRaises(services.DashboardError):
            self.assign(by=self.sam)

    def test_cannot_assign_to_requester_or_coordinator(self):
        """Cannot assign to requester or coordinator."""
        for user in (self.bob, self.carla):
            with self.assertRaises(services.DashboardError):
                self.assign(staff=user)

    def test_cannot_assign_closed_request(self):
        """Cannot assign closed request."""
        request_services.change_status(self.req, 'closed', user=self.carla)
        with self.assertRaises(services.DashboardError):
            self.assign()


class OutcomeServiceTests(Fixtures):
    """E2 rules."""

    def record(self, by=None, **kwargs):
        """Record an outcome for the shared appointment."""
        kwargs.setdefault('result', 'resolved')
        return services.record_outcome(self.appt, by=by or self.sam, **kwargs)

    def test_staff_records_outcome_with_follow_up(self):
        """Staff records outcome with follow up."""
        due = timezone.localdate() + timedelta(days=3)
        outcome = self.record(result='follow_up', follow_up_date=due, related_request=self.req)
        self.assertTrue(outcome.follow_up_pending)
        self.assertEqual(list(services.pending_follow_ups(self.sam)), [outcome])
        services.complete_follow_up(outcome, by=self.sam)
        self.assertFalse(services.pending_follow_ups().exists())

    def test_recording_twice_updates(self):
        """Recording twice updates."""
        self.record()
        self.record(result='escalated', notes='sent to network team')
        self.assertEqual(ConsultationOutcome.objects.get().result, 'escalated')

    def test_follow_up_needs_date(self):
        """Follow up needs date."""
        with self.assertRaises(services.DashboardError):
            self.record(result='follow_up')

    def test_other_staff_cannot_record(self):
        """Other staff cannot record."""
        with self.assertRaises(services.DashboardError):
            self.record(by=self.tina)

    def test_coordinator_can_record(self):
        """Coordinator can record."""
        self.assertEqual(self.record(by=self.carla).recorded_by, self.carla)

    def test_future_or_cancelled_consultation_rejected(self):
        """Future or cancelled consultation rejected."""
        self.slot.starts_at = timezone.now() + timedelta(days=1)
        self.slot.ends_at = self.slot.starts_at + timedelta(hours=1)
        self.slot.save()
        with self.assertRaises(services.DashboardError):
            self.record()
        self.slot.starts_at = timezone.now() - timedelta(hours=2)
        self.slot.ends_at = self.slot.starts_at + timedelta(hours=1)
        self.slot.save()
        self.appt.status = Appointment.CANCELLED
        self.appt.save()
        with self.assertRaises(services.DashboardError):
            self.record()

    def test_related_request_must_belong_to_requester(self):
        """Related request must belong to requester."""
        other = request_services.create_request(
            requester=self.bob, title='t', description='d', category='other'
        )
        with self.assertRaises(services.DashboardError):
            self.record(related_request=other)


class SummaryTests(Fixtures):
    """Report section 12.3 queries."""

    def test_counts_workload_and_unassigned(self):
        """Counts workload and unassigned."""
        request_services.create_request(
            requester=self.bob, title='Printer', description='d', category='hardware'
        )
        self.assign()
        data = services.coordinator_summary()
        counts = {row['value']: row['count'] for row in data['by_status']}
        self.assertEqual((counts['submitted'], counts['assigned'], data['total']), (1, 1, 2))
        workload = {u.username: u.open_count for u in data['workload']}
        self.assertEqual(workload, {'sam': 1, 'tina': 0})
        self.assertEqual([r.title for r in data['unassigned']], ['Printer'])

    def test_staff_overview(self):
        """Staff overview."""
        self.assign()
        data = services.staff_overview(self.sam)
        self.assertEqual(list(data['open_requests']), [self.req])
        self.assertEqual(list(data['needs_outcome']), [self.appt])
        self.assertFalse(services.staff_overview(self.tina)['open_requests'].exists())


class ViewPermissionTests(Fixtures):
    """NFR-04: each role only reaches what it should."""

    def get(self, user, name, *args):
        """GET a dashboard page as ``user``."""
        self.client.force_login(user)
        return self.client.get(reverse(name, args=args))

    def test_dashboard_coordinator_only(self):
        """Dashboard coordinator only."""
        self.assertEqual(self.get(self.carla, 'dashboard:coordinator').status_code, 200)
        self.assertEqual(self.get(self.sam, 'dashboard:coordinator').status_code, 403)
        self.assertEqual(self.get(self.alice, 'dashboard:coordinator').status_code, 403)

    def test_anonymous_redirected_to_login(self):
        """Anonymous redirected to login."""
        response = self.client.get(reverse('dashboard:coordinator'))
        self.assertRedirects(response, '/accounts/login/?next=/dashboard/')

    def test_my_work_staff_only(self):
        """My work staff only."""
        self.assertContains(self.get(self.sam, 'dashboard:my_work'), 'Record outcome')
        self.assertEqual(self.get(self.alice, 'dashboard:my_work').status_code, 403)

    def test_assign_via_dashboard(self):
        """Assign via dashboard."""
        self.client.force_login(self.carla)
        response = self.client.post(
            reverse('dashboard:assign', args=[self.req.reference]),
            {'staff': self.sam.pk, 'next': 'dashboard'},
        )
        self.assertRedirects(response, reverse('dashboard:coordinator'))
        self.req.refresh_from_db()
        self.assertEqual(self.req.assigned_to, self.sam)

    def test_staff_cannot_assign_via_post(self):
        """Staff cannot assign via post."""
        self.client.force_login(self.sam)
        response = self.client.post(
            reverse('dashboard:assign', args=[self.req.reference]), {'staff': self.sam.pk}
        )
        self.assertEqual(response.status_code, 403)

    def test_assign_form_shown_to_coordinator_only(self):
        """Assign form shown to coordinator only."""
        url = reverse('requests:detail', args=[self.req.reference])
        self.client.force_login(self.carla)
        self.assertContains(self.client.get(url), 'Assign to staff')
        self.client.force_login(self.sam)
        self.assertNotContains(self.client.get(url), 'Assign to staff')

    def test_staff_changes_status_only_on_own_requests(self):
        """Staff changes status only on own requests."""
        url = reverse('requests:change_status', args=[self.req.reference])
        self.client.force_login(self.sam)
        self.assertEqual(self.client.post(url, {'status': 'in_progress'}).status_code, 403)
        self.assign()
        self.client.post(url, {'status': 'in_progress'})
        self.req.refresh_from_db()
        self.assertEqual(self.req.status, 'in_progress')
        self.client.force_login(self.tina)
        self.assertEqual(self.client.post(url, {'status': 'resolved'}).status_code, 403)

    def test_record_outcome_page(self):
        """Record outcome page."""
        url = reverse('dashboard:outcome', args=[self.appt.pk])
        self.client.force_login(self.sam)
        self.assertEqual(self.client.get(url).status_code, 200)
        response = self.client.post(url, {'result': 'resolved', 'notes': 'Fixed the driver'})
        self.assertRedirects(response, reverse('dashboard:my_work'))
        self.client.force_login(self.alice)
        page = self.client.get(reverse('booking:my_appointments'))
        self.assertContains(page, 'Fixed the driver')

    def test_follow_up_requires_date_in_form(self):
        """Follow up requires date in form."""
        self.client.force_login(self.sam)
        response = self.client.post(
            reverse('dashboard:outcome', args=[self.appt.pk]), {'result': 'follow_up'}
        )
        self.assertContains(response, 'Choose a follow-up date.')
        self.assertFalse(ConsultationOutcome.objects.exists())

    def test_other_staff_cannot_open_outcome_page(self):
        """Other staff cannot open outcome page."""
        self.client.force_login(self.tina)
        response = self.client.get(reverse('dashboard:outcome', args=[self.appt.pk]))
        self.assertRedirects(response, reverse('dashboard:my_work'))

    def test_follow_up_done_view(self):
        """Follow up done view."""
        outcome = services.record_outcome(
            self.appt, by=self.sam, result='follow_up',
            follow_up_date=timezone.localdate(),
        )
        self.client.force_login(self.tina)
        self.client.post(reverse('dashboard:follow_up_done', args=[outcome.pk]))
        outcome.refresh_from_db()
        self.assertFalse(outcome.follow_up_done)
        self.client.force_login(self.sam)
        self.client.post(reverse('dashboard:follow_up_done', args=[outcome.pk]))
        outcome.refresh_from_db()
        self.assertTrue(outcome.follow_up_done)
