# Fix Point

Fix Point is a Flask and PostgreSQL queue-management app for a cellphone repair
shop. Customers can join the repair queue and check their ticket; staff can
manage the shared queue, services, and reports.

## Features

- Customers join with a name, phone number or email, one or more active
  services, an optional description, and optional device photos.
- Each ticket receives a unique code and a page showing its status, queue
  position, people in line, and estimated wait. The page refreshes its status
  every 10 seconds; customers can leave while their ticket is waiting or called.
- Staff can filter the queue by service and status, call the oldest waiting
  ticket, mark called tickets completed or no-show, and delete mistaken tickets.
- Staff can create, edit, deactivate, and delete services. A service with ticket
  history cannot be deleted.
- Reports show daily ticket outcomes and today's ticket counts and average
  waits by service.
- A versioned JSON REST API is available under `/api/v1` in addition to the
  server-rendered web routes.

Tickets, customers, services, technicians, service selections, and device
photos are stored in PostgreSQL. Database schema changes are managed with
Flask-Migrate/Alembic.

## Requirements

- Python 3.10 or later
- Docker with the Docker Compose plugin, or a separately managed PostgreSQL
  database

Python package versions are listed in [`requirements.txt`](requirements.txt).
The provided Compose configuration starts PostgreSQL 17.

## Run locally

From the `my-app` directory:

1. Copy `.env.example` to `.env`:

   ```bash
   cp .env.example .env
   ```

   Review `POSTGRES_PASSWORD` and `DATABASE_URL` and make sure their
   credentials match.
2. Create and activate a virtual environment, then install the dependencies:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

3. Start PostgreSQL, apply migrations, and seed the starter data:

   ```bash
   docker compose up -d db
   flask --app app db upgrade
   flask --app app seed
   ```

   The seed command adds the sample repair services and a placeholder
   technician record if they do not already exist.

4. Start Flask:

   ```bash
   flask --app app run --debug
   ```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000). To stop the database
container, run `docker compose down` from `my-app`.

To use a PostgreSQL instance other than the provided Compose database, set
`DATABASE_URL` in `.env` to that instance's connection string and skip the
`docker compose up` step.

## Main web routes

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/` | Home page |
| `GET`, `POST` | `/join` | Show the customer form and create a ticket |
| `POST` | `/queue/lookup` | Find a ticket by its code |
| `GET` | `/queue/<ticket_id>` | Show a customer's ticket and queue details |
| `GET` | `/queue/<ticket_id>/status.json` | Return refreshed ticket and queue status |
| `POST` | `/queue/<ticket_id>/leave` | Leave the queue |
| `GET` | `/staff` | Staff queue, with optional service/status filters |
| `GET` | `/staff/tickets/<ticket_id>/details.json` | Return ticket details for the staff view |
| `GET` | `/staff/tickets/<ticket_id>/photos/<photo_id>` | View an uploaded ticket photo |
| `POST` | `/staff/call-next` | Call the oldest waiting ticket in the shared queue |
| `POST` | `/staff/tickets/<ticket_id>/serve` | Mark a ticket completed |
| `POST` | `/staff/tickets/<ticket_id>/no-show` | Mark a called ticket as no-show |
| `POST` | `/staff/tickets/<ticket_id>/delete` | Delete a ticket |
| `GET` | `/staff/reports` | View queue reports |
| `GET`, `POST` | `/staff/services` | List or create services |
| `POST` | `/staff/services/<service_id>/edit` | Edit or deactivate a service |
| `POST` | `/staff/services/<service_id>/delete` | Delete a service without ticket history |

The staff queue is shared across services: filtering changes what is displayed,
but **Call next** claims the oldest waiting ticket globally. Concurrent claims
use a row lock with `SKIP LOCKED`.

## REST API

The API is registered at `/api/v1`. It supports listing active services and
tickets; creating, reading, updating, and deleting tickets; and creating,
updating, and deleting services. It also provides a per-service call-next
endpoint. The browser UI primarily uses the web routes above, rather than
calling these API endpoints.

See [`docs/api.md`](docs/api.md) for endpoint details, request formats, and
examples. For application and database query details, see
[`docs/week6/`](docs/week6/).

## Project layout

```text
my-app/
├── app.py                 # Flask web app, web routes, startup seed command
├── api.py                 # /api/v1 REST API and API input validation
├── models.py              # PostgreSQL models and database constraints
├── queries.py             # Queue, ticket position, and report queries
├── validation.py          # Shared phone and email validation
├── migrations/            # Alembic database migrations
├── templates/             # Jinja pages for customers and staff
├── static/                # CSS and JavaScript
├── compose.yaml           # Local PostgreSQL 17 service
└── docs/
    ├── api.md             # REST API reference
    ├── week3/             # Product, design, accessibility, and usability docs
    ├── week4/             # Data model and persistence docs
    └── week6/             # Queries, concurrency, and performance docs
```

## Current limitations

- The staff pages and API do not implement authentication or authorization.
  Keep this prototype on a trusted development network; do not expose it
  publicly.
- `app.py` currently uses a development-only Flask secret key. Configure a
  strong secret from a protected environment variable before any deployment.
- The Compose credentials in `.env.example` are for local setup only. Use
  appropriate secrets and deployment configuration for any non-local
  environment.

-NOTES:
-   Staff login comes in Week 11. 