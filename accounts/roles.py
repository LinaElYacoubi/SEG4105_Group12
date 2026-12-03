"""Roles and access control (FR-01, NFR-04).

A role is a Django group. Each user has exactly one of the three role groups.
Superusers always count as coordinators.
"""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.db import transaction

REQUESTER = "requester"
SUPPORT_STAFF = "support_staff"
COORDINATOR = "coordinator"

# Ordered from most to least powerful: if a user is somehow in several role
# groups, the strongest one wins.
ROLES = (COORDINATOR, SUPPORT_STAFF, REQUESTER)

ROLE_CHOICES = [
    (REQUESTER, "Requester"),
    (SUPPORT_STAFF, "Support staff"),
    (COORDINATOR, "Coordinator"),
]
ROLE_LABELS = dict(ROLE_CHOICES)


def get_role(user):
    """Return the user's role name, or None for anonymous users or users without a role."""
    if not user or not user.is_authenticated:
        return None
    if user.is_superuser:
        return COORDINATOR
    # Iterating .all() reuses prefetch_related("groups") when the caller used it.
    names = {group.name for group in user.groups.all()}
    for role in ROLES:
        if role in names:
            return role
    return None


def get_role_label(user):
    return ROLE_LABELS.get(get_role(user), "")


def has_role(user, *roles):
    """True if the user's role is one of ``roles``."""
    role = get_role(user)
    return role is not None and role in roles


@transaction.atomic
def set_role(user, role):
    """Give the user exactly one role, removing any other role group."""
    if role not in ROLE_LABELS:
        raise ValueError(f"Unknown role: {role}")
    user.groups.remove(*Group.objects.filter(name__in=ROLES).exclude(name=role))
    group, _ = Group.objects.get_or_create(name=role)
    user.groups.add(group)


def role_required(*roles):
    """View decorator: send anonymous users to the login page, return 403 for the wrong role."""
    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not has_role(request.user, *roles):
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return login_required(wrapper)
    return decorator
