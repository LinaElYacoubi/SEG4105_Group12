"""Business logic for assignment (FR-04), outcomes (E2) and dashboard figures."""
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from accounts.roles import COORDINATOR, SUPPORT_STAFF, has_role
from booking.models import Appointment
from requests_app.models import RequestStatusHistory, SupportRequest

from .models import ConsultationOutcome

OPEN_STATUSES = (
    SupportRequest.Status.SUBMITTED,
    SupportRequest.Status.ASSIGNED,
    SupportRequest.Status.IN_PROGRESS,
)


class DashboardError(Exception):
    """Raised when an assignment or outcome is not allowed."""


def staff_members():
    """Users who can be given requests (the support_staff role)."""
    return (
        get_user_model()
        .objects.filter(groups__name=SUPPORT_STAFF, is_active=True)
        .order_by('username')
    )


@transaction.atomic
def assign_request(req, staff, *, by, note=''):
    """FR-04: assign a request to a staff member and record it in the history (FR-05)."""
    if not has_role(by, COORDINATOR):
        raise DashboardError('Only coordinators can assign requests.')
    if not staff_members().filter(pk=staff.pk).exists():
        raise DashboardError('Requests can only be assigned to support staff.')
    if not req.is_open:
        raise DashboardError('Closed or resolved requests cannot be reassigned.')
    if req.assigned_to_id == staff.pk:
        return req
    new_status = req.status
    if req.status == SupportRequest.Status.SUBMITTED:
        new_status = SupportRequest.Status.ASSIGNED
    text = f'Assigned to {staff.get_username()}'
    RequestStatusHistory.objects.create(
        request=req,
        from_status=req.status,
        to_status=new_status,
        changed_by=by,
        note=f'{text}. {note}' if note else text,
    )
    req.assigned_to = staff
    req.status = new_status
    req.save(update_fields=['assigned_to', 'status', 'updated_at'])
    return req


def can_change_status(user, req):
    """NFR-04: coordinators change any request, support staff only their own."""
    if has_role(user, COORDINATOR):
        return True
    return has_role(user, SUPPORT_STAFF) and req.assigned_to_id == user.pk


def can_record_outcome(user, appointment):
    """The staff member who held the consultation, or a coordinator."""
    return has_role(user, COORDINATOR) or appointment.slot.staff_id == user.pk


@transaction.atomic
def record_outcome(appointment, *, by, result, now=None, **details):
    """E2: save (or update) the outcome of a consultation."""
    now = now or timezone.now()
    follow_up_date = details.get('follow_up_date')
    related_request = details.get('related_request')
    if not can_record_outcome(by, appointment):
        raise DashboardError('You cannot record the outcome of this consultation.')
    if not appointment.is_active:
        raise DashboardError('This appointment was cancelled.')
    if appointment.slot.starts_at > now:
        raise DashboardError('This consultation has not started yet.')
    if result == ConsultationOutcome.Result.FOLLOW_UP and not follow_up_date:
        raise DashboardError('Choose a follow-up date.')
    if related_request and related_request.requester_id != appointment.requester_id:
        raise DashboardError('That request belongs to someone else.')
    outcome, _ = ConsultationOutcome.objects.update_or_create(
        appointment=appointment,
        defaults={
            'result': result,
            'notes': details.get('notes', ''),
            'follow_up_date': follow_up_date,
            'follow_up_done': False,
            'related_request': related_request,
            'recorded_by': by,
        },
    )
    return outcome


def complete_follow_up(outcome, *, by):
    """Mark a follow-up as done."""
    if not can_record_outcome(by, outcome.appointment):
        raise DashboardError('You cannot change this follow-up.')
    outcome.follow_up_done = True
    outcome.save(update_fields=['follow_up_done'])
    return outcome


def pending_follow_ups(staff=None):
    """Follow-ups not yet done, soonest first; optionally for one staff member."""
    qs = ConsultationOutcome.objects.filter(
        follow_up_date__isnull=False, follow_up_done=False
    ).select_related('appointment__slot__staff', 'appointment__requester')
    if staff is not None:
        qs = qs.filter(appointment__slot__staff=staff)
    return qs.order_by('follow_up_date')


def coordinator_summary(now=None):
    """Figures for the coordinator dashboard (report section 12.3)."""
    now = now or timezone.now()
    counts = dict(
        SupportRequest.objects.values_list('status').annotate(n=Count('pk')).order_by()
    )
    by_status = [
        {'value': value, 'label': label, 'count': counts.get(value, 0)}
        for value, label in SupportRequest.Status.choices
    ]
    workload = staff_members().annotate(
        open_count=Count(
            'assigned_requests',
            filter=Q(assigned_requests__status__in=OPEN_STATUSES),
        )
    ).order_by('-open_count', 'username')
    unassigned = (
        SupportRequest.objects.filter(assigned_to__isnull=True, status__in=OPEN_STATUSES)
        .select_related('requester')
        .order_by('created_at')
    )
    upcoming = (
        Appointment.objects.filter(status=Appointment.BOOKED, slot__starts_at__gte=now)
        .select_related('slot__staff', 'requester')
        .order_by('slot__starts_at')[:10]
    )
    return {
        'by_status': by_status,
        'total': sum(counts.values()),
        'workload': workload,
        'unassigned': unassigned,
        'upcoming': upcoming,
        'follow_ups': pending_follow_ups(),
    }


def staff_overview(staff, now=None):
    """Data for a support staff member's "My work" page."""
    now = now or timezone.now()
    my_requests = (
        SupportRequest.objects.filter(assigned_to=staff)
        .select_related('requester')
        .order_by('status', '-updated_at')
    )
    consultations = (
        Appointment.objects.filter(slot__staff=staff, status=Appointment.BOOKED)
        .select_related('slot', 'requester', 'outcome')
    )
    return {
        'open_requests': my_requests.filter(status__in=OPEN_STATUSES),
        'done_requests': my_requests.exclude(status__in=OPEN_STATUSES)[:10],
        'upcoming': consultations.filter(slot__starts_at__gte=now).order_by('slot__starts_at'),
        'needs_outcome': consultations.filter(
            slot__starts_at__lt=now, outcome__isnull=True
        ).order_by('-slot__starts_at'),
        'follow_ups': pending_follow_ups(staff),
    }
