from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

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
    status_form = StatusChangeForm(initial={"status": req.status}) if is_staff_user else None
    return render(
        request,
        "requests_app/request_detail.html",
        {
            "req": req,
            "history": req.history.select_related("changed_by"),
            "status_form": status_form,
            "is_staff_user": is_staff_user,
        },
    )


@login_required
@require_POST
def request_change_status(request, reference):
    if not services.is_staff_user(request.user):
        raise PermissionDenied
    req = get_object_or_404(SupportRequest, reference=reference)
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
