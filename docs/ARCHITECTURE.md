# System Architecture

## Architectural style

The system is a **layered monolith** built with Django, which follows the **Model-View-Template (MVT)** pattern:

- **Presentation layer:** Django templates with Bootstrap, rendered on the server and sent to the browser.
- **Business logic layer:** Django views and service functions in each app (accounts, requests, booking, dashboard, notifications).
- **Data access layer:** Django ORM models and migrations.
- **Data layer:** a PostgreSQL database (SQLite on developers' machines).

Each functional area is a separate Django app, so the code is modular even though it is deployed as one application.

### Rationale

- The team has four members and a 12-week schedule. One deployable application is simpler to build, test and deploy than separate services.
- Django provides authentication, permissions, sessions, forms, the ORM, migrations and the admin site, which cover FR-01, NFR-02 and NFR-04 with little custom code.
- Server-rendered templates work in Chrome, Edge and Firefox without a separate front-end build (NFR-01).
- Transactions and unique constraints in PostgreSQL prevent double bookings, even when two users book the same slot at the same time (FR-02).
- The expected load (50 concurrent users, NFR-05) does not need independent scaling of services.

## Architecture diagram

```mermaid
flowchart LR
    U["Browser<br/>(requester, staff, coordinator)"] -- "HTTPS" --> W["Django web application<br/>(Docker container)"]

    subgraph W2["Django application"]
        direction TB
        T["Templates + Bootstrap<br/>(presentation)"]
        V["Views and services<br/>accounts · requests · booking · dashboard · notifications"]
        M["Models / ORM<br/>(data access)"]
        T --- V --- M
    end

    W --> W2
    M -- "SQL" --> DB[("PostgreSQL database")]
    V -- "SMTP" --> E["Email service<br/>(Mailtrap in testing)"]
    S["Scheduler (cron)<br/>reminder command"] --> V
    E --> I["User's inbox"]
```

## Data flow

1. A user signs in; Django checks the password and stores the session. The user's role decides which pages and actions are allowed.
2. A requester submits a support request through a form. The view validates it, the model saves it with a unique ID and an initial status, and a status-history row records the user and time.
3. The requester picks a free slot. The booking is saved inside a database transaction; a unique constraint on active bookings per slot rejects a second booking for the same slot.
4. After a successful booking, the notifications component sends a confirmation email through the SMTP service.
5. The coordinator assigns the request to a staff member; staff update the status and record the outcome and follow-ups. Every change adds a status-history row.
6. A scheduled command runs regularly and sends a reminder for appointments starting in 24 hours.
7. The coordinator dashboard reads aggregated data (open requests, bookings, staff workload) from the database.

## Architecture decision records

### ADR-001: Django monolith with one app per functional area

- **Status:** Accepted
- **Context:** The team needs to deliver accounts, requests, booking, assignment, emails and a dashboard in 12 weeks with four developers who all know Python.
- **Decision:** Build one Django project with separate apps (accounts, requests, booking, dashboard, notifications) and server-rendered templates.
- **Consequences:** Simple deployment (one container) and shared authentication; built-in admin for test data. The apps must keep clear boundaries so the code stays maintainable, and the whole application is scaled together.

### ADR-002: PostgreSQL as the production database

- **Status:** Accepted
- **Context:** Data must be stored persistently in a central database (NFR-02), and simultaneous bookings must not create two appointments for one slot (FR-02).
- **Decision:** Use PostgreSQL in the pilot environment, with SQLite only for local development. Booking uses a transaction and a database unique constraint.
- **Consequences:** Reliable concurrency control and backups. Developers must test migrations against PostgreSQL before release.

### ADR-003: Package the application with Docker

- **Status:** Accepted
- **Context:** Each member develops on a different machine, and the pilot needs a repeatable deployment.
- **Decision:** Build a Docker image from `python:3.12-slim` (see the `Dockerfile`) and publish it to Docker Hub as `atour095/seg4105-group12`.
- **Consequences:** The same image runs on every machine and on the host. The image has to be rebuilt and pushed for each release.
