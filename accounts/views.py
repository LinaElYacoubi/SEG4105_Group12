from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import RoleForm, SignUpForm
from .roles import COORDINATOR, REQUESTER, ROLE_CHOICES, ROLE_LABELS, get_role, role_required, set_role


def home(request):
    """The site root: logged-in users go to their requests, everyone else to the login page."""
    if request.user.is_authenticated:
        return redirect(settings.LOGIN_REDIRECT_URL)
    return redirect(settings.LOGIN_URL)


def signup(request):
    if request.user.is_authenticated:
        return redirect(settings.LOGIN_REDIRECT_URL)
    form = SignUpForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        set_role(user, REQUESTER)
        login(request, user)
        messages.success(request, f"Welcome, {user.first_name}! Your account has been created.")
        return redirect(settings.LOGIN_REDIRECT_URL)
    return render(request, "accounts/signup.html", {"form": form})


@role_required(COORDINATOR)
def user_list(request):
    users = get_user_model().objects.prefetch_related("groups").order_by("username")
    rows = [{"user": u, "role": get_role(u), "role_label": ROLE_LABELS.get(get_role(u), "No role")}
            for u in users]
    return render(request, "accounts/user_list.html", {"rows": rows, "role_choices": ROLE_CHOICES})


@require_POST
@role_required(COORDINATOR)
def change_role(request, pk):
    target = get_object_or_404(get_user_model(), pk=pk)
    form = RoleForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Please choose a valid role.")
    elif target == request.user and form.cleaned_data["role"] != COORDINATOR:
        messages.error(request, "You cannot remove your own coordinator role.")
    else:
        role = form.cleaned_data["role"]
        set_role(target, role)
        messages.success(request, f"{target.get_username()} is now {ROLE_LABELS[role]}.")
    return redirect("accounts:users")
