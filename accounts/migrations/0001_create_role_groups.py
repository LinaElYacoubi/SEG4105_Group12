"""Create the three role groups (requester, support_staff, coordinator)."""
from django.db import migrations

ROLE_GROUPS = ("requester", "support_staff", "coordinator")


def create_groups(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    for name in ROLE_GROUPS:
        Group.objects.get_or_create(name=name)


class Migration(migrations.Migration):
    dependencies = [
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [
        # Reversing keeps the groups so nobody loses their role by accident.
        migrations.RunPython(create_groups, migrations.RunPython.noop),
    ]
