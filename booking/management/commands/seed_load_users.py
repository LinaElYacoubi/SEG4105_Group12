"""Create the 50 accounts used by the Locust load test."""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    """Management command: create load-test users load0..load49."""

    help = 'Create users load0..load49 with a known test password.'

    def handle(self, *args, **options):
        user_model = get_user_model()
        created = 0
        for i in range(50):
            user, was_created = user_model.objects.get_or_create(
                username=f'load{i}', defaults={'email': f'load{i}@example.com'}
            )
            if was_created:
                user.set_password('Load-test-pw-1')
                user.save()
                created += 1
        self.stdout.write(f'Load users created: {created}')
