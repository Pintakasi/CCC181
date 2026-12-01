# Fix Point

Fix Point is a Flask-based queue management prototype for a cellphone repair shop. Customers can view services and join the queue, check their ticket status and the number of people ahead, while staff can manage the waiting list.

## Features

- Join the queue with a name, cellphone number, and selected repair service.
- Receive a numbered ticket and view its status, selected service, and people ahead.
- Automatically refresh ticket status and queue count while the ticket page is open.
- View and filter the staff queue by service.
- Call the next waiting customer, mark customers served, or record a no-show.
- Review daily ticket summaries and today's ticket counts and average waits by service.
- Responsive pages built with Jinja templates, custom CSS, and Bootstrap.

## Project structure

```text
my-app/
├── app.py                 # Flask app, routes, sample services, and in-memory tickets
├── requirements.txt       # Python dependencies
├── templates/
│   ├── base.html          # Shared page layout and navigation
│   ├── index.html         # Home page
│   ├── join.html          # Customer join-queue form
│   ├── ticket.html        # Customer ticket and live status
│   └── staff.html         # Staff queue dashboard
├── static/
│   ├── css/style.css      # Custom styles
│   └── js/main.js         # Shared client-side JavaScript
└── docs/week3/            # Personas, wireframes, accessibility, and usability documentation
```

## Routes

| Method | URL | Purpose |
|---|---|---|
| `GET` | `/` | Home page with a link to join the queue |
| `GET` | `/join` | Display the customer registration form |
| `POST` | `/join` | Validate customer details and create a ticket |
| `GET` | `/queue/<ticket_id>` | Show a ticket, service, status, and people ahead |
| `GET` | `/queue/<ticket_id>/status.json` | Return the latest ticket status and people-ahead count |
| `POST` | `/queue/<ticket_id>/leave` | Leave the queue |
| `GET` | `/staff` | View the staff dashboard; optionally filter with `?service_id=<id>` |
| `POST` | `/staff/call-next` | Atomically call the oldest waiting ticket in the shared queue |
| `GET` | `/staff/reports` | View daily summaries and today's ticket totals by service |
| `POST` | `/staff/tickets/<ticket_id>/<action>` | Update a called ticket with `serve` or `no-show` |
| `GET` | `/hello` | Return a simple Flask greeting |

## Run the app

Requirements: Docker with Compose and Python. From the `my-app` directory, run:

```bash
cp .env.example .env
docker compose up -d
pip install -r requirements.txt
flask --app app db upgrade
flask --app app seed
flask --app app run --debug
```

The commands create the local environment file, start PostgreSQL, install the Python dependencies, apply database migrations, seed the starting services and technician, and launch Flask. Open [http://127.0.0.1:5000](http://127.0.0.1:5000).

The Flask debug server is for local development only; do not use it to deploy the app publicly. To stop PostgreSQL, run `docker compose down` from the `my-app` directory.

## Prototype limitations

- Services and tickets are stored in Python lists in `app.py`. Changes are temporary and reset when the server restarts; this prototype does not use a database.
- The staff dashboard has no authentication or authorization. Do not expose it to the public.
- The Flask secret key in `app.py` is a development placeholder and must be replaced with a securely configured secret before deployment.
- The waiting-time text is currently a fixed estimate, not a calculation based on the live queue.

## Project documentation

See [`docs/week3/`](docs/week3/) for the personas, wireframes, design feedback, Lighthouse accessibility results, and usability test summary.

See [`docs/api.md`](docs/api.md) for the REST API endpoints and request/response details.


##Requirements
[`docs/requirements.md/`](docs/week3/requirements.md)




NOTES:
   Staff login comes in Week 11.