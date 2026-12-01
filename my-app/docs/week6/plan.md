# 1a. The questions the app asks

| Question | Who asks | Requirement | Kind of query |
| --- | --- | --- | --- |
| How many people are currently waiting in line before I join the queue? | Person waiting | FR-15 | Aggregate with `COUNT` and `WHERE` |
| What services are available in this repair shop? | Person waiting | FR-01 | `SELECT` with `WHERE` for available services |
| How long do I need to wait? | Person waiting | FR-02 | Aggregate with `COUNT` and estimated-wait calculation |
| How many people are ahead of me? | Person waiting | FR-02 | Window function |
| What is my ticket code? | Person waiting | FR-02 | `SELECT` by ticket ID |
| What is the status of my position? | Person waiting | FR-02 | `SELECT` ticket status and position |
| Who are the customers currently waiting, and what are their concerns and statuses? | Staff/Technician | FR-07, FR-17 | JOIN of three tables |
| What are the current services I am offering? (manage services dashboard) | Staff/Technician | FR-01 (related; staff service management is not explicitly specified) | `SELECT` services |
| Who are the customers that specifically need this kind of service? (filter) | Staff/Technician | FR-06 | `WHERE` filter by service |
| How many customers were served, marked no-show, or left each day? | Staff/Technician | FR-03, FR-05 | Aggregate with `FILTER`, in a CTE |

## 1b. API endpoints

| Method and path | Purpose | Success | Errors | Requirement |
| --- | --- | --- | --- | --- |
| `GET /api/v1/services` | List active repair services | 200 | | FR-01 |
| `GET /api/v1/tickets?status=waiting&service_id={id}&limit=20&offset=0` | List tickets, filtered by status or service and paged | 200 | 400 | FR-06, FR-07 |
| `POST /api/v1/tickets` | Join the queue with contact details and selected services; optional description, with photos uploaded as `multipart/form-data` | 201 | 400, 422 | FR-01, FR-17 |
| `GET /api/v1/tickets/{id}` | Get a ticket's code, services, status, people ahead, and estimated wait | 200 | 404 | FR-02 |
| `PATCH /api/v1/tickets/{id}` | Transition `waiting` to `called` or `left`, and `called` to `completed` or `no_show` | 200 | 404, 409, 422 | FR-03, FR-04, FR-05 |
| `DELETE /api/v1/tickets/{id}` | Remove a mistaken ticket | 204 | 404 | No dedicated FR |
| `POST /api/v1/services/{id}/call-next` | Call the oldest waiting ticket for a service | 200 | 404, 409 | FR-04 |
| `POST /api/v1/services` | Add a repair service | 201 | 400, 409, 422 | No dedicated FR |
| `PATCH /api/v1/services/{id}` | Update a repair service's name, estimated duration, or active status | 200 | 404, 409, 422 | No dedicated FR |
| `DELETE /api/v1/services/{id}` | Delete a repair service that has no tickets | 204 | 404, 409 | No dedicated FR |