# Development Methodology

This file summarizes the methodology described in section 2 of the Deliverable 2 report, so the repository and the report say the same thing.

## SDLC model

The team follows an **Agile, Scrum-based** process adapted to four people and a 12-week schedule (October 5 to December 27, 2026). Work is split into six two-week sprints, each ending with working, reviewed features.

| Sprint | Dates (2026) | Goal | Milestone |
| --- | --- | --- | --- |
| 1 | Oct 5 to Oct 18 | Requirements and scope statement | Requirements and scope approved (Oct 18) |
| 2 | Oct 19 to Nov 1 | System design, database design, interface mock-ups | Designs approved (Nov 1) |
| 3 | Nov 2 to Nov 15 | Accounts and roles, request submission and status tracking | |
| 4 | Nov 16 to Nov 29 | Booking and double-booking prevention, assignment, emails, dashboard | Core functionality completed (Nov 29) |
| 5 | Nov 30 to Dec 13 | System testing, bug fixes, performance and browser tests | System testing completed (Dec 13) |
| 6 | Dec 14 to Dec 27 | User acceptance testing, pilot deployment, guides, handover | UAT approved (Dec 20); handover (Dec 27) |

**Planning and tracking.** Each functional requirement (FR-01 to FR-07) becomes one or more GitHub Issues, tracked on a GitHub Projects board with the columns To do, In progress, In review and Done. Members post progress and blockers in the group chat, and a status meeting every two weeks reviews the sprint, the risks and the next sprint plan.

## Branching strategy

The team uses **GitHub Flow**:

- `main` always contains working, tested code and is never committed to directly.
- New work happens on short-lived branches created from `main`:
  - `feature/<name>` for new functionality (for example `feature/docker`)
  - `fix/<name>` for bug fixes
  - `docs/<name>` for documentation (for example `docs/architecture-and-methodology`)
- Each branch is merged through a pull request reviewed by at least one other member, then deleted.
- A pull request that completes an issue includes `Closes #<issue number>` so the issue closes when it is merged.

## Commit convention

Commit messages follow **Conventional Commits**: `<type>: <short description>`.

| Type | Use | Example |
| --- | --- | --- |
| `feat` | New feature | `feat: prevent double booking of a slot` |
| `fix` | Bug fix | `fix: reminder sent twice for rescheduled bookings` |
| `docs` | Documentation | `docs: add architecture and methodology` |
| `test` | Tests | `test: concurrent booking integration test` |
| `refactor` | Code change without new behaviour | `refactor: move booking logic to a service` |
| `build` | Build or container changes | `build: add Dockerfile and .dockerignore` |

## Definition of done

A task is done when:

- the code runs locally (and in the Docker image) without errors;
- unit and integration tests pass;
- the README and the documentation in `/docs` are updated;
- the pull request has been reviewed and merged into `main`.

## Testing strategy

| Level | What is tested | Tool |
| --- | --- | --- |
| Unit tests | Models, forms and service functions in each app | Django test framework (`python manage.py test`) |
| Integration tests | Full request and booking flows, including two simultaneous bookings for one slot (FR-02) and role permissions (NFR-04) | Django test client |
| Coverage | Share of code exercised by the tests | coverage.py |
| Static analysis | Code issues and style before merging | Linter (flake8/pylint) or SonarQube |
| Load test | 95% of operations under two seconds with 50 concurrent users (NFR-05) | Locust |
| Browser tests | Main pages and forms in current Chrome, Edge and Firefox (NFR-01) | Manual checklist |
| Acceptance tests | Pilot users complete a request and a booking (acceptance criteria) | UAT sessions with the service coordinator |

Results are reported in section 11 of the Deliverable 2 report.
