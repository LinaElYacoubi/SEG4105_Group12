"""Data model for support requests and their status history.

Covers FR-03 (unique identifier per request), FR-05 (acting user and
timestamp recorded for every status change) and NFR-02 (persistent storage
in the central database).
"""
from django.conf import settings
from django.db import models


class SupportRequest(models.Model):
    """A technology support request submitted by a student or professor."""

    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Submitted"
        ASSIGNED = "assigned", "Assigned"
        IN_PROGRESS = "in_progress", "In progress"
        RESOLVED = "resolved", "Resolved"
        CLOSED = "closed", "Closed"

    class Category(models.TextChoices):
        HARDWARE = "hardware", "Hardware"
        SOFTWARE = "software", "Software"
        NETWORK = "network", "Network and Wi-Fi"
        ACCOUNT = "account", "Accounts and access"
        OTHER = "other", "Other"

    # FR-03: human-readable unique identifier, e.g. REQ-2026-00042.
    # Filled in by services.create_request() right after the row gets its primary key.
    reference = models.CharField(max_length=20, unique=True, editable=False)
    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="support_requests",
    )
    title = models.CharField(max_length=120)
    description = models.TextField()
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.OTHER)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SUBMITTED)
    # FR-04 (coordinator assignment) is implemented by the dashboard module;
    # the column lives here so the schema is complete.
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assigned_requests",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.reference} - {self.title}"

    @property
    def is_open(self):
        return self.status not in (self.Status.RESOLVED, self.Status.CLOSED)


class RequestStatusHistory(models.Model):
    """One row per status change of a request (FR-05)."""

    request = models.ForeignKey(
        SupportRequest,
        on_delete=models.CASCADE,
        related_name="history",
    )
    from_status = models.CharField(max_length=20, blank=True)  # blank on creation
    to_status = models.CharField(max_length=20, choices=SupportRequest.Status.choices)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="status_changes",
    )
    changed_at = models.DateTimeField(auto_now_add=True)
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["changed_at", "id"]
        verbose_name_plural = "request status history"

    def __str__(self):
        return f"{self.request.reference}: {self.from_status or '-'} -> {self.to_status}"
