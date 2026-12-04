from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.roles import COORDINATOR, has_role
from dashboard.forms import AssignForm
from dashboard.services import can_change_status

from . import services
from .forms import StatusChangeForm, SupportRequestForm
from .models import SupportRequest


def _visible_requests(user):
    """Staff and coordinators see every request; requesters see only their own (NFR-04)."""
    qs = SupportRequest.objects.select_related("requester", "assigned_to")
    if services.is_staff_user(user):
        return qs
    return qs.filter(requester=user)


@login_required
def request_list(request):
    requests_qs = _visible_requests(request.user)
    status = request.GET.get("status")
    if status:
        requests_qs = requests_qs.filter(status=status)
    return render(
        request,
        "requests_app/request_list.html",
        {
            "requests": requests_qs,
            "statuses": SupportRequest.Status.choices,
            "selected_status": status or "",
            "is_staff_user": services.is_staff_user(request.user),
        },
    )


@login_required
def request_create(request):
    form = SupportRequestForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        req = services.create_request(
            requester=request.user,
            title=form.cleaned_data["title"],
            description=form.cleaned_data["description"],
            category=form.cleaned_data["category"],
        )
        messages.success(request, f"Request {req.reference} submitted.")
        return redirect("requests:detail", reference=req.reference)
    return render(request, "requests_app/request_form.html", {"form": form})


@login_required
def request_detail(request, reference):
    req = get_object_or_404(_visible_requests(request.user), reference=reference)
    is_staff_user = services.is_staff_user(request.user)
    can_update = can_change_status(request.user, req)
    status_form = StatusChangeForm(initial={"status": req.status}) if can_update else None
    can_assign = has_role(request.user, COORDINATOR) and req.is_open
    assign_form = AssignForm(initial={"staff": req.assigned_to_id}) if can_assign else None
    return render(
        request,
        "requests_app/request_detail.html",
        {
            "req": req,
            "history": req.history.select_related("changed_by"),
            "status_form": status_form,
            "is_staff_user": is_staff_user,
            "assign_form": assign_form,
            "outcomes": req.consultation_outcomes.select_related("appointment__slot__staff"),
        },
    )


@login_required
@require_POST
def request_change_status(request, reference):
    req = get_object_or_404(SupportRequest, reference=reference)
    if not can_change_status(request.user, req):
        raise PermissionDenied
    form = StatusChangeForm(request.POST)
    if form.is_valid():
        services.change_status(
            req,
            form.cleaned_data["status"],
            user=request.user,
            note=form.cleaned_data["note"],
        )
        messages.success(request, f"{req.reference} is now {req.get_status_display()}.")
    else:
        messages.error(request, "Invalid status.")
    return redirect("requests:detail", reference=req.reference)
