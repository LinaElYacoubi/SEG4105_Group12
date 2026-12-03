from .roles import COORDINATOR, ROLE_LABELS, get_role


def user_role(request):
    """Expose user_role, user_role_label and is_coordinator to every template."""
    role = get_role(getattr(request, "user", None))
    return {
        "user_role": role,
        "user_role_label": ROLE_LABELS.get(role, ""),
        "is_coordinator": role == COORDINATOR,
    }
