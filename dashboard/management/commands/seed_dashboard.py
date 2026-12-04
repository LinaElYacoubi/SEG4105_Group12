"""Demo data for the dashboard: consultations held by sam (run seed_demo first)."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from booking.models import Appointment, ConsultationSlot


class Command(BaseCommand):
    """Management command: give sam past and upcoming consultations."""

    help = 'Create consultations for sam (past ones need an outcome).'

    def handle(self, *args, **options):
        users = get_user_model().objects.in_bulk(['sam', 'alice', 'bob'], field_name='username')
        if len(users) < 3:
            raise CommandError('Run "python manage.py seed_demo" first.')
        now = timezone.now().replace(minute=0, second=0, microsecond=0)
        plan = [(-50, 'alice'), (-26, 'bob'), (-3, 'alice'), (20, 'bob'), (45, 'alice')]
        created = 0
        for offset, who in plan:
            start = now + timedelta(hours=offset)
            slot, _ = ConsultationSlot.objects.get_or_create(
                staff=users['sam'], starts_at=start,
                defaults={'ends_at': start + timedelta(hours=1)},
            )
            _, was_created = Appointment.objects.get_or_create(
                slot=slot, status=Appointment.BOOKED, defaults={'requester': users[who]}
            )
            created += was_created
        for hour in range(24, 72, 2):
            start = now + timedelta(hours=hour)
            ConsultationSlot.objects.get_or_create(
                staff=users['sam'], starts_at=start,
                defaults={'ends_at': start + timedelta(hours=1)},
            )
        self.stdout.write(f'Consultations created for sam: {created}')
