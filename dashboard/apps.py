"""App config for the coordinator and staff dashboard (Part 4)."""
from django.apps import AppConfig


class DashboardConfig(AppConfig):
    """Coordinator dashboard, request assignment and consultation outcomes."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'dashboard'
