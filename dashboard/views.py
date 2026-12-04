"""HTTP views for the coordinator dashboard and staff work page."""
from django.contrib import messages
from django.utils import timezone
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.roles import COORDINATOR, SUPPORT_STAFF, role_required
from booking.models import Appointment
from requests_app.models import SupportRequest

from . import services
from .forms import AssignForm, OutcomeForm
from .models import ConsultationOutcome


@role_required(COORDINATOR)
def coordinator_dashboard(request):
    """E3: request counts, staff workload, unassigned queue, consultations."""
    context = services.coordinator_summary()
    context['today'] = timezone.localdate()
    return render(request, 'dashboard/coordinator.html', context)


@role_required(SUPPORT_STAFF, COORDINATOR)
def my_work(request):
    """Support staff: requests assigned to me, my consultations, my follow-ups."""
    return render(request, 'dashboard/my_work.html', services.staff_overview(request.user))


@require_POST
@role_required(COORDINATOR)
def assign(request, reference):
    """E1 / FR-04: assign a request to a support staff member."""
    req = get_object_or_404(SupportRequest, reference=reference)
    form = AssignForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'Choose a support staff member.')
    else:
        try:
            services.assign_request(
                req, form.cleaned_data['staff'], by=request.user, note=form.cleaned_data['note']
            )
        except services.DashboardError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(
                request, f'{req.reference} assigned to {req.assigned_to.get_username()}.'
            )
    next_url = request.POST.get('next')
    if next_url == 'dashboard':
        return redirect('dashboard:coordinator')
    return redirect('requests:detail', reference=req.reference)


@role_required(SUPPORT_STAFF, COORDINATOR)
def record_outcome(request, appointment_id):
    """E2: record the outcome of a consultation and an optional follow-up."""
    appointment = get_object_or_404(
        Appointment.objects.select_related('slot__staff', 'requester'), pk=appointment_id
    )
    if not services.can_record_outcome(request.user, appointment):
        messages.error(request, 'You cannot record the outcome of this consultation.')
        return redirect('dashboard:my_work')
    existing = ConsultationOutcome.objects.filter(appointment=appointment).first()
    form = OutcomeForm(request.POST or None, instance=existing, appointment=appointment)
    if request.method == 'POST' and form.is_valid():
        try:
            services.record_outcome(
                appointment,
                by=request.user,
                result=form.cleaned_data['result'],
                notes=form.cleaned_data['notes'],
                follow_up_date=form.cleaned_data['follow_up_date'],
                related_request=form.cleaned_data['related_request'],
            )
        except services.DashboardError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, 'Consultation outcome saved.')
            return redirect('dashboard:my_work')
    return render(
        request, 'dashboard/outcome_form.html', {'form': form, 'appointment': appointment}
    )


@require_POST
@role_required(SUPPORT_STAFF, COORDINATOR)
def follow_up_done(request, outcome_id):
    """Mark a follow-up as completed."""
    outcome = get_object_or_404(
        ConsultationOutcome.objects.select_related('appointment__slot'), pk=outcome_id
    )
    try:
        services.complete_follow_up(outcome, by=request.user)
    except services.DashboardError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, 'Follow-up marked as done.')
    if request.POST.get('next') == 'dashboard':
        return redirect('dashboard:coordinator')
    return redirect('dashboard:my_work')
