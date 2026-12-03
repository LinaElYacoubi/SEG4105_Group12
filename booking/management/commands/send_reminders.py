"""Send 24-hour appointment reminders (FR-07). Run every 15 minutes by cron."""
from django.core.management.base import BaseCommand

from booking.services import send_due_reminders


class Command(BaseCommand):
    """Management command: send due reminders."""

    help = 'Send reminder e-mails for appointments starting within 24 hours.'

    def handle(self, *args, **options):
        sent = send_due_reminders()
        self.stdout.write(f'Reminders sent: {sent}')
