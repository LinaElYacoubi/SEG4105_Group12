"""Tests for the requests module: FR-03 (unique ID), FR-05 (status history), NFR-04 (access)."""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse

from . import services
from .models import RequestStatusHistory, SupportRequest

User = get_user_model()


def make_user(username, group=None):
    user = User.objects.create_user(username=username, password="pw12345!")
    if group:
        user.groups.add(Group.objects.get_or_create(name=group)[0])
    return user


class ServiceTests(TestCase):
    def setUp(self):
        self.requester = make_user("alice", "requester")
        self.staff = make_user("sam", "support_staff")

    def new_request(self, title="Wi-Fi down"):
        return services.create_request(
            requester=self.requester, title=title, description="details", category="network"
        )

    def test_reference_is_generated_and_unique(self):
        first = self.new_request("one")
        second = self.new_request("two")
        self.assertRegex(first.reference, r"^REQ-\d{4}-\d{5}$")
        self.assertNotEqual(first.reference, second.reference)
        self.assertEqual(SupportRequest.objects.filter(reference=first.reference).count(), 1)

    def test_duplicate_reference_is_rejected_by_database(self):
        req = self.new_request()
        with self.assertRaises(IntegrityError):
            SupportRequest.objects.create(
                reference=req.reference, requester=self.requester, title="dup", description="x"
            )

    def test_creation_writes_first_history_row(self):
        req = self.new_request()
        history = list(req.history.all())
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0].from_status, "")
        self.assertEqual(history[0].to_status, SupportRequest.Status.SUBMITTED)
        self.assertEqual(history[0].changed_by, self.requester)
        self.assertIsNotNone(history[0].changed_at)

    def test_change_status_records_user_and_timestamp(self):
        req = self.new_request()
        services.change_status(req, "in_progress", user=self.staff, note="Looking into it")
        req.refresh_from_db()
        self.assertEqual(req.status, "in_progress")
        last = req.history.last()
        self.assertEqual(last.from_status, "submitted")
        self.assertEqual(last.to_status, "in_progress")
        self.assertEqual(last.changed_by, self.staff)
        self.assertEqual(last.note, "Looking into it")
        self.assertIsNotNone(last.changed_at)

    def test_same_status_does_not_add_history(self):
        req = self.new_request()
        services.change_status(req, "submitted", user=self.staff)
        self.assertEqual(req.history.count(), 1)

    def test_unknown_status_rejected(self):
        req = self.new_request()
        with self.assertRaises(ValueError):
            services.change_status(req, "bogus", user=self.staff)
        self.assertEqual(RequestStatusHistory.objects.count(), 1)

    def test_history_is_ordered_chronologically(self):
        req = self.new_request()
        for status in ("assigned", "in_progress", "resolved"):
            services.change_status(req, status, user=self.staff)
        self.assertEqual(
            [h.to_status for h in req.history.all()],
            ["submitted", "assigned", "in_progress", "resolved"],
        )


class ViewTests(TestCase):
    def setUp(self):
        self.alice = make_user("alice", "requester")
        self.bob = make_user("bob", "requester")
        self.staff = make_user("sam", "support_staff")
        self.coordinator = make_user("carla", "coordinator")
        self.alice_req = services.create_request(
            requester=self.alice, title="Alice's issue", description="d", category="other"
        )

    def test_anonymous_is_redirected_to_login(self):
        response = self.client.get(reverse("requests:list"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(settings.LOGIN_URL, response["Location"])

    def test_requester_can_submit_request(self):
        self.client.force_login(self.bob)
        response = self.client.post(
            reverse("requests:create"),
            {"title": "Projector broken", "category": "hardware", "description": "No signal"},
        )
        req = SupportRequest.objects.get(title="Projector broken")
        self.assertRedirects(response, reverse("requests:detail", args=[req.reference]))
        self.assertEqual(req.requester, self.bob)
        self.assertEqual(req.history.count(), 1)

    def test_requester_sees_only_own_requests(self):
        self.client.force_login(self.bob)
        response = self.client.get(reverse("requests:list"))
        self.assertNotContains(response, self.alice_req.reference)
        response = self.client.get(reverse("requests:detail", args=[self.alice_req.reference]))
        self.assertEqual(response.status_code, 404)

    def test_staff_sees_all_requests(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("requests:list"))
        self.assertContains(response, self.alice_req.reference)

    def test_requester_cannot_change_status(self):
        self.client.force_login(self.bob)
        response = self.client.post(
            reverse("requests:change_status", args=[self.alice_req.reference]),
            {"status": "closed"},
        )
        self.assertEqual(response.status_code, 403)
        self.alice_req.refresh_from_db()
        self.assertEqual(self.alice_req.status, "submitted")

    def test_admin_flag_alone_does_not_grant_staff_role(self):
        """is_staff only opens /admin/; roles come from the groups (NFR-04)."""
        self.bob.is_staff = True
        self.bob.save()
        self.client.force_login(self.bob)
        self.assertEqual(
            self.client.get(reverse("requests:detail", args=[self.alice_req.reference])).status_code, 404
        )
        self.assertFalse(services.is_staff_user(self.bob))

    def test_coordinator_can_change_status_and_history_is_shown(self):
        self.client.force_login(self.coordinator)
        self.client.post(
            reverse("requests:change_status", args=[self.alice_req.reference]),
            {"status": "assigned", "note": "Assigned to Sam"},
        )
        response = self.client.get(reverse("requests:detail", args=[self.alice_req.reference]))
        self.assertContains(response, "Assigned to Sam")
        self.assertContains(response, "carla")
        self.alice_req.refresh_from_db()
        self.assertEqual(self.alice_req.status, "assigned")
