"""Create demo staff members and slots for manual testing and load tests."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from booking.models import ConsultationSlot


class Command(BaseCommand):
    """Management command: create demo slots."""

    help = 'Create a demo staff member with N hourly slots starting tomorrow.'

    def add_arguments(self, parser):
        parser.add_argument('--slots', type=int, default=200)

    def handle(self, *args, **options):
        user_model = get_user_model()
        staff, _ = user_model.objects.get_or_create(
            username='staff1', defaults={'email': 'staff1@example.com'}
        )
        base = (timezone.now() + timedelta(days=2)).replace(minute=0, second=0, microsecond=0)
        created = 0
        for i in range(options['slots']):
            start = base + timedelta(hours=i)
            _, was_created = ConsultationSlot.objects.get_or_create(
                staff=staff, starts_at=start, defaults={'ends_at': start + timedelta(hours=1)}
            )
            created += was_created
        self.stdout.write(f'Slots created: {created}')
