"""Business logic for support requests.

Views call these functions instead of touching the models directly, so the
rules for unique IDs (FR-03) and status history (FR-05) live in one place.
"""
from django.db import transaction
from django.utils import timezone

from .models import RequestStatusHistory, SupportRequest

# Roles are Django groups so the accounts module can manage them.
STAFF_GROUPS = ("support_staff", "coordinator")


def is_staff_user(user):
    """True for support staff and coordinators (or superusers).

    Roles come from the groups only; Django's ``is_staff`` flag just controls
    access to /admin/ and does not make someone support staff.
    """
    return user.is_authenticated and (
        user.is_superuser or user.groups.filter(name__in=STAFF_GROUPS).exists()
    )


def build_reference(pk, when=None):
    """Return the human-readable identifier for a request, e.g. REQ-2026-00042."""
    when = when or timezone.now()
    return f"REQ-{when.year}-{pk:05d}"


@transaction.atomic
def create_request(*, requester, title, description, category):
    """Create a request with a unique reference and its first history row."""
    req = SupportRequest.objects.create(
        requester=requester,
        title=title,
        description=description,
        category=category,
    )
    req.reference = build_reference(req.pk, req.created_at)
    req.save(update_fields=["reference"])
    RequestStatusHistory.objects.create(
        request=req,
        from_status="",
        to_status=req.status,
        changed_by=requester,
        note="Request submitted",
    )
    return req


@transaction.atomic
def change_status(req, new_status, *, user, note=""):
    """Change the status of a request and record who did it and when (FR-05)."""
    if new_status == req.status:
        return req
    valid = {value for value, _ in SupportRequest.Status.choices}
    if new_status not in valid:
        raise ValueError(f"Unknown status: {new_status}")
    RequestStatusHistory.objects.create(
        request=req,
        from_status=req.status,
        to_status=new_status,
        changed_by=user,
        note=note,
    )
    req.status = new_status
    req.save(update_fields=["status", "updated_at"])
    return req
