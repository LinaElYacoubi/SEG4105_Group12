from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser, Group
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from .roles import (COORDINATOR, REQUESTER, ROLES, SUPPORT_STAFF, get_role, has_role,
                    role_required, set_role)

User = get_user_model()
PASSWORD = "Str0ng-pass-123"


def make_user(username, role=None, **extra):
    user = User.objects.create_user(username, f"{username}@example.edu", PASSWORD, **extra)
    if role:
        set_role(user, role)
    return user


class RoleGroupsMigrationTests(TestCase):
    def test_role_groups_exist(self):
        names = set(Group.objects.filter(name__in=ROLES).values_list("name", flat=True))
        self.assertEqual(names, set(ROLES))


class RoleHelperTests(TestCase):
    def test_get_role(self):
        self.assertIsNone(get_role(AnonymousUser()))
        self.assertIsNone(get_role(make_user("norole")))
        self.assertEqual(get_role(make_user("staff", SUPPORT_STAFF)), SUPPORT_STAFF)

    def test_superuser_counts_as_coordinator(self):
        admin = User.objects.create_superuser("admin", "admin@example.edu", PASSWORD)
        self.assertEqual(get_role(admin), COORDINATOR)
        self.assertTrue(has_role(admin, COORDINATOR))

    def test_set_role_keeps_one_role(self):
        user = make_user("u", REQUESTER)
        set_role(user, SUPPORT_STAFF)
        self.assertEqual(list(user.groups.values_list("name", flat=True)), [SUPPORT_STAFF])

    def test_set_role_rejects_unknown_role(self):
        with self.assertRaises(ValueError):
            set_role(make_user("u"), "admin")

    def test_has_role(self):
        user = make_user("u", REQUESTER)
        self.assertTrue(has_role(user, REQUESTER, SUPPORT_STAFF))
        self.assertFalse(has_role(user, COORDINATOR))
        self.assertFalse(has_role(AnonymousUser(), REQUESTER))


class RoleRequiredTests(TestCase):
    def setUp(self):
        self.view = role_required(COORDINATOR)(lambda request: HttpResponse("ok"))
        self.factory = RequestFactory()

    def call(self, user):
        request = self.factory.get("/secret/")
        request.user = user
        return self.view(request)

    def test_anonymous_redirected_to_login(self):
        response = self.call(AnonymousUser())
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse("accounts:login")))

    def test_wrong_role_forbidden(self):
        with self.assertRaises(PermissionDenied):
            self.call(make_user("u", REQUESTER))

    def test_right_role_allowed(self):
        self.assertEqual(self.call(make_user("c", COORDINATOR)).status_code, 200)


class HomePageTests(TestCase):
    def test_home_url(self):
        self.assertEqual(reverse("home"), "/")

    def test_logged_in_user_goes_to_requests(self):
        self.client.force_login(make_user("alice", REQUESTER))
        response = self.client.get(reverse("home"))
        self.assertRedirects(response, "/requests/")

    def test_anonymous_visitor_goes_to_login(self):
        response = self.client.get(reverse("home"))
        self.assertRedirects(response, "/accounts/login/")


class SignUpTests(TestCase):
    def post(self, **overrides):
        data = {"username": "newbie", "first_name": "New", "last_name": "User",
                "email": "newbie@example.edu", "password1": PASSWORD, "password2": PASSWORD}
        data.update(overrides)
        return self.client.post(reverse("accounts:signup"), data)

    def test_signup_creates_requester_and_logs_in(self):
        response = self.post()
        self.assertRedirects(response, reverse("requests:list"))
        user = User.objects.get(username="newbie")
        self.assertEqual(get_role(user), REQUESTER)
        self.assertEqual(user.first_name, "New")
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_email_must_be_unique(self):
        make_user("old")  # old@example.edu
        response = self.post(email="OLD@example.edu")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "already exists")
        self.assertFalse(User.objects.filter(username="newbie").exists())


class LoginLogoutTests(TestCase):
    def test_login_page_and_login(self):
        make_user("alice", REQUESTER)
        self.assertEqual(self.client.get(reverse("accounts:login")).status_code, 200)
        response = self.client.post(reverse("accounts:login"),
                                    {"username": "alice", "password": PASSWORD})
        self.assertRedirects(response, reverse("requests:list"))

    def test_protected_page_redirects_to_accounts_login(self):
        response = self.client.get(reverse("requests:list"))
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={reverse('requests:list')}")

    def test_logout_requires_post(self):
        self.client.force_login(make_user("alice", REQUESTER))
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        response = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(response, reverse("accounts:login"))
        self.assertNotIn("_auth_user_id", self.client.session)


class UserManagementTests(TestCase):
    def setUp(self):
        self.coordinator = make_user("carla", COORDINATOR)
        self.requester = make_user("alice", REQUESTER)

    def change(self, user, role):
        return self.client.post(reverse("accounts:change_role", args=[user.pk]), {"role": role})

    def test_only_coordinators_see_users_page(self):
        self.client.force_login(self.requester)
        self.assertEqual(self.client.get(reverse("accounts:users")).status_code, 403)
        self.client.force_login(self.coordinator)
        response = self.client.get(reverse("accounts:users"))
        self.assertContains(response, "alice")
        self.assertContains(response, "Coordinator")

    def test_coordinator_changes_role(self):
        self.client.force_login(self.coordinator)
        self.assertRedirects(self.change(self.requester, SUPPORT_STAFF), reverse("accounts:users"))
        self.assertEqual(get_role(self.requester), SUPPORT_STAFF)

    def test_requester_cannot_change_roles(self):
        self.client.force_login(self.requester)
        self.assertEqual(self.change(self.requester, COORDINATOR).status_code, 403)
        self.assertEqual(get_role(self.requester), REQUESTER)

    def test_coordinator_cannot_remove_own_role(self):
        self.client.force_login(self.coordinator)
        self.change(self.coordinator, REQUESTER)
        self.assertEqual(get_role(self.coordinator), COORDINATOR)

    def test_invalid_role_rejected(self):
        self.client.force_login(self.coordinator)
        self.change(self.requester, "superadmin")
        self.assertEqual(get_role(self.requester), REQUESTER)


class ContextProcessorTests(TestCase):
    def test_navbar_shows_role_and_users_link(self):
        self.client.force_login(make_user("carla", COORDINATOR))
        response = self.client.get(reverse("requests:list"))
        self.assertEqual(response.context["user_role"], COORDINATOR)
        self.assertEqual(response.context["user_role_label"], "Coordinator")
        self.assertTrue(response.context["is_coordinator"])
        self.assertContains(response, reverse("accounts:users"))

    def test_requester_has_no_users_link(self):
        self.client.force_login(make_user("alice", REQUESTER))
        response = self.client.get(reverse("requests:list"))
        self.assertFalse(response.context["is_coordinator"])
        self.assertNotContains(response, reverse("accounts:users"))


class HttpsSettingsTests(TestCase):
    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_http_redirects_to_https_when_enabled(self):
        response = self.client.get(reverse("accounts:login"))
        self.assertEqual(response.status_code, 301)
        self.assertTrue(response.url.startswith("https://"))
