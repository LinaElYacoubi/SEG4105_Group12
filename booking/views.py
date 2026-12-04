"""HTTP views for the booking module."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from . import services
from .models import Appointment


@login_required
def slot_list(request):
    """List future slots that nobody has booked."""
    slots = services.available_slots()[:200]
    return render(request, 'booking/slot_list.html', {'slots': slots})


@login_required
def my_appointments(request):
    """Show the signed-in user's appointments and reschedule options."""
    appointments = (
        Appointment.objects.filter(requester=request.user)
        .select_related('slot__staff', 'outcome')
        .order_by('-slot__starts_at')
    )
    free_slots = services.available_slots()[:50]
    return render(
        request,
        'booking/my_appointments.html',
        {'appointments': appointments, 'free_slots': free_slots},
    )


@login_required
@require_POST
def book(request, slot_id):
    """Book a slot (POST only)."""
    try:
        services.book_slot(request.user, slot_id)
    except services.BookingError as exc:
        messages.error(request, str(exc))
        return redirect('booking:slot_list')
    messages.success(request, 'Appointment booked. A confirmation e-mail was sent.')
    return redirect('booking:my_appointments')


@login_required
@require_POST
def cancel(request, appointment_id):
    """Cancel an appointment (POST only)."""
    try:
        services.cancel_appointment(request.user, appointment_id)
    except services.BookingError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, 'Appointment cancelled.')
    return redirect('booking:my_appointments')


@login_required
@require_POST
def reschedule(request, appointment_id):
    """Move an appointment to another slot (POST only)."""
    new_slot_id = request.POST.get('slot')
    get_object_or_404(Appointment, pk=appointment_id, requester=request.user)
    if not (new_slot_id or '').isdigit():
        messages.error(request, 'Choose a new slot.')
        return redirect('booking:my_appointments')
    try:
        services.reschedule_appointment(request.user, appointment_id, int(new_slot_id))
    except services.BookingError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, 'Appointment rescheduled.')
    return redirect('booking:my_appointments')
