# University Technology Consultation Booking and Request-Tracking System
A web application that allows university students and professors to book technology consultations, submit requests, and track their progress.

## Documentation

- [Software components](docs/COMPONENTS.md): modules, paths, responsibilities, dependencies and interfaces
- [System architecture](docs/ARCHITECTURE.md): architectural style, Mermaid diagram, data flow and architecture decision records
- [Development methodology](docs/METHODOLOGY.md): SDLC, branching strategy, commit convention, definition of done and testing strategy

## Running locally

```bash
python3.12 -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo        # demo users (alice, bob, sam, carla / demo1234) and sample requests
python manage.py runserver
```

Requests module: http://127.0.0.1:8000/requests/ (log in via /admin/ until the accounts module is merged). Without configuration the app uses a local SQLite file.

### PostgreSQL (pilot database, NFR-02)

Set `DB_ENGINE=postgresql` plus `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` (see `.env.example`), or run the whole stack with Docker:

```bash
docker compose up --build          # web on http://localhost:8000, PostgreSQL on localhost:5432
docker compose exec web python manage.py seed_demo
```

### Tests

```bash
python manage.py test
```
