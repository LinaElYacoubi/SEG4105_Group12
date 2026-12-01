"""Create demo users, roles and sample requests for the pilot and the video demo.

Usage: python manage.py seed_demo
Safe to run more than once: existing users and requests are kept.
"""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand

from requests_app import services
from requests_app.models import SupportRequest

DEMO_PASSWORD = "demo1234"

USERS = [
    # username, first name, last name, group
    ("alice", "Alice", "Student", "requester"),
    ("bob", "Bob", "Professor", "requester"),
    ("sam", "Sam", "Staff", "support_staff"),
    ("carla", "Carla", "Coordinator", "coordinator"),
]

REQUESTS = [
    # requester, title, category, description, [(status, by, note), ...]
    ("alice", "Laptop will not connect to campus Wi-Fi", "network",
     "My laptop sees the eduroam network but authentication fails every time.",
     [("assigned", "carla", "Assigned to Sam"), ("in_progress", "sam", "Checking certificate settings")]),
    ("alice", "Need MATLAB installed for SEG course", "software",
     "The lab software list says MATLAB is available but I cannot find the installer.",
     []),
    ("bob", "Projector in room STE 2052 shows no signal", "hardware",
     "HDMI input shows 'no signal' from any laptop since Monday.",
     [("assigned", "carla", "Assigned to Sam"), ("in_progress", "sam", ""),
      ("resolved", "sam", "Replaced the HDMI cable"), ("closed", "carla", "Confirmed with requester")]),
    ("bob", "Cannot access course shared drive", "account",
     "Permission denied when opening the department shared folder.",
     [("assigned", "carla", "")]),
]


class Command(BaseCommand):
    help = "Create demo users, roles and sample support requests"

    def handle(self, *args, **options):
        User = get_user_model()
        groups = {name: Group.objects.get_or_create(name=name)[0]
                  for name in ("requester", "support_staff", "coordinator")}

        users = {}
        for username, first, last, group in USERS:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"first_name": first, "last_name": last, "email": f"{username}@example.edu"},
            )
            if created:
                user.set_password(DEMO_PASSWORD)
            # is_staff lets demo users sign in at /admin/ until the accounts module adds a login page.
            user.is_staff = True
            user.save()
            user.groups.add(groups[group])
            users[username] = user
        self.stdout.write(f"Users ready (password for all: {DEMO_PASSWORD}): {', '.join(users)}")

        if SupportRequest.objects.exists():
            self.stdout.write("Requests already exist, skipping sample data.")
            return

        for requester, title, category, description, changes in REQUESTS:
            req = services.create_request(
                requester=users[requester], title=title, description=description, category=category,
            )
            for status, by, note in changes:
                if status == "assigned":
                    req.assigned_to = users["sam"]
                    req.save(update_fields=["assigned_to"])
                services.change_status(req, status, user=users[by], note=note)
            self.stdout.write(f"Created {req.reference}: {title} [{req.status}]")
