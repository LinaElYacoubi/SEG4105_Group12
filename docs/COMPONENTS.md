# Software Components

This document lists the software components of the University Technology Consultation Booking and Request-Tracking System, where each one lives in the repository, what it is responsible for and what it depends on. The application is a Django project (`config`) with Django apps for each functional area. The repository currently contains the project skeleton and the `booking` app; the other apps are added as their modules are built in Sprints 3 and 4.

## Component inventory

| Component | Layer | Path | Responsibility | Depends on | Requirements |
| --- | --- | --- | --- | --- | --- |
| Project configuration | Infrastructure | `config/` (`settings.py`, `urls.py`, `wsgi.py`, `asgi.py`) | Installed apps, database connection, URL routing, security settings (HTTPS, sessions), WSGI/ASGI entry points | Django | NFR-03 |
| Templates and static files | UI (presentation) | `templates/`, `static/` | Django templates with Bootstrap for the requester, staff and coordinator pages; forms and validation messages | Views of each app, Bootstrap | NFR-01 |
| Accounts and access control | Business logic | `accounts/` | Login and logout, user roles (requester, support staff, coordinator), permission checks on every view | `django.contrib.auth`, sessions | FR-01, NFR-04 |
| Requests | Business logic | `requests_app/` | Request submission, unique request ID, status changes with acting user and timestamp, status history | Accounts, database | FR-03, FR-05 |
| Booking | Business logic | `booking/` | Consultation slots, booking, rescheduling and cancellation, double-booking prevention | Accounts, Notifications, database | FR-02 |
| Coordinator and staff views | Business logic | `dashboard/` | Coordinator assigns requests to staff and sees the dashboard; staff record outcomes and follow-ups | Accounts, Requests, Booking | FR-04 |
| Notifications | Business logic | `notifications/` | Booking confirmation email and 24-hour reminder email | Django email backend, SMTP service (Mailtrap in testing) | FR-06, FR-07 |
| Data access | Data access | `*/models.py`, `*/migrations/` | Django ORM models, migrations, database constraints (for example a unique active booking per slot) | PostgreSQL (SQLite for local development) | NFR-02, FR-02 |
| Admin site | UI (internal) | `admin.py` in each app | Django admin for test data and support | `django.contrib.admin` | |
| Container | Deployment | `Dockerfile`, `.dockerignore` | Builds the application image (Python 3.12, dependencies, migrations, server on port 8000) | Docker, `requirements.txt` | NFR-03 |

## Dependencies

Python dependencies are pinned in `requirements.txt`:

| Package | Use |
| --- | --- |
| Django 6.1 | Web framework (ORM, templates, authentication, admin) |
| psycopg2-binary | PostgreSQL driver |
| asgiref, sqlparse, tzdata | Django runtime dependencies |

External services: a PostgreSQL database server, an SMTP email service and a hosting environment that serves the application over HTTPS.

## Interfaces

### Inputs

| Interface | Source | Component | Examples |
| --- | --- | --- | --- |
| HTML forms (HTTP POST) | Browser (requester, staff, coordinator) | Accounts, Requests, Booking, Dashboard | Login, new request, book or cancel a slot, assign a request, record an outcome |
| HTTP GET pages | Browser | All views | Request status, available slots, dashboard |
| Scheduled job | Management command run by a scheduler (cron) | Notifications | Send reminders for appointments starting in 24 hours |
| Environment variables | Docker / host | Configuration | `SECRET_KEY`, `DEBUG`, database URL, email settings |

### Outputs

| Interface | Destination | Component | Examples |
| --- | --- | --- | --- |
| Rendered HTML pages | Browser | Templates | Request list, booking confirmation page, dashboard |
| Database writes | PostgreSQL | Data access | Requests, status history, appointments, assignments, outcomes |
| Emails (SMTP) | Email service, then the user's inbox | Notifications | Booking confirmation, 24-hour reminder |
| Logs | Container output | All | Errors and request logs |
