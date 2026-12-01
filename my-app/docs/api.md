# Fix Point API

The API uses the `/api/v1` prefix. Error responses use JSON. The `errors`
property appears when the response reports invalid fields. Examples below use
the request and response values provided for the running application.

## Services

### GET /api/v1/services

List active services in name order.

**Parameters**

No path parameters, query parameters, or request body.

**200 OK**

```json
[
  {
    "active": true,
    "estimated_duration": 45,
    "id": 3,
    "name": "Battery Replacement"
  },
  {
    "active": true,
    "estimated_duration": 45,
    "id": 6,
    "name": "Camera Repair or Replacement"
  }
]
```

**404 Not Found** · This indicates that the requested path did not match a
registered API route. The valid endpoint above does not return this response
for an empty service list.

```json
{
  "status": 404,
  "title": "Not Found"
}

```

### POST /api/v1/services

Create a repair service.

**Parameters**

No path or query parameters.

**Body**

`name` and `estimated_duration` are required. `active` is optional and defaults
to `true`.

```json
{
  "name": "Add repair service sample",
  "estimated_duration": 60
}
```

**201 Created**

```json
{
  "active": true,
  "estimated_duration": 60,
  "id": 18,
  "name": "Add repair service sample"
}
```

**422 Unprocessable Entity**

```json
{
  "name": "",
  "estimated_duration": 0
}
```

```json
{
  "errors": {
    "estimated_duration": "Must be a positive integer.",
    "name": "Required, up to 100 characters."
  },
  "status": 422,
  "title": "Invalid service."
}
```

### PATCH /api/v1/services/{id}

Update a service. You can update its name, estimated duration, or active state.

**Parameters**

- Path: `id` is the integer service ID.
- Query: none.

**Body**

Send one or more service fields.

```json
{
  "estimated_duration": 45,
  "active": true
}
```

**200 OK**

```json
{
  "active": true,
  "estimated_duration": 45,
  "id": 18,
  "name": "Add repair service sample"
}
```

**422 Unprocessable Entity**

```json
{
  "estimated_duration": 0
}
```

```json
{
  "errors": {
    "estimated_duration": "Must be a positive integer."
  },
  "status": 422,
  "title": "Invalid service."
}
```

### DELETE /api/v1/services/{id}

Delete a service that has no tickets.

**Parameters**

- Path: `id` is the integer service ID.
- Query: none.
- Body: none.

**204 No Content**

The response has no body.

**409 Conflict**

This service cannot be deleted because tickets use it.

```json
{
  "status": 409,
  "title": "This service has tickets and cannot be deleted."
}
```

## Tickets

### GET /api/v1/tickets

List tickets. The endpoint returns tickets with the selected status. If
`service_id` is supplied, the result includes tickets associated with that
service.

**Parameters**

- Path: none.
- Query:
  - `status` — optional. Defaults to `waiting`.
  - `service_id` — optional positive integer.
  - `limit` — optional. Defaults to `20`; maximum is `100`.
  - `offset` — optional. Defaults to `0`.
- Body: none.

Example request:

```text
GET /api/v1/tickets?status=waiting&service_id=3&limit=20&offset=0
```

**200 OK**

```json
{
  "items": [],
  "limit": 20,
  "offset": 0,
  "total": 0
}
```

**400 Bad Request**

```json
{
  "status": 400,
  "title": "service_id must be a positive integer."
}
```

### GET /api/v1/tickets/{id}

Get one ticket, its selected services, status, queue position, and estimated
wait.

**Parameters**

- Path: `id` is the integer ticket ID.
- Query: none.
- Body: none.

**200 OK**

```json
{
  "called_at": "2026-11-27T09:40:59.640635+00:00",
  "created_at": "2026-11-27T09:40:55.334439+00:00",
  "estimated_wait_minutes": 0,
  "id": 4,
  "in_line": null,
  "position": null,
  "services": [
    {
      "active": true,
      "estimated_duration": 45,
      "id": 3,
      "name": "Battery Replacement"
    },
    {
      "active": true,
      "estimated_duration": 45,
      "id": 6,
      "name": "Camera Repair or Replacement"
    },
    {
      "active": true,
      "estimated_duration": 60,
      "id": 4,
      "name": "Charging Port Repair"
    }
  ],
  "status": "called",
  "ticket_code": "22z3UWnX"
}
```

**404 Not Found**

```json
{
  "status": 404,
  "title": "Not Found"
}
```

### POST /api/v1/tickets

Join the queue and create a ticket.

**Parameters**

No path or query parameters.

**Body**

Send a JSON object or `multipart/form-data`. `name` and at least one active
service are required. Use `service_ids` for one or more service IDs. Use
`contact_method` with either `phone_number` or `email`. Multipart requests can
also include `photos`.

```json
{
  "name": "Juan Dela Cruz",
  "contact_method": "phone",
  "phone_number": "09171234567",
  "service_ids": [1, 3],
  "description": "The screen is cracked."
}
```

**201 Created** · `Location: /api/v1/tickets/13`

```json
{
  "called_at": null,
  "created_at": "2026-11-28T10:09:57.182620+00:00",
  "estimated_wait_minutes": 0,
  "id": 13,
  "in_line": 1,
  "position": 1,
  "services": [
    {
      "active": true,
      "estimated_duration": 45,
      "id": 3,
      "name": "Battery Replacement"
    },
    {
      "active": true,
      "estimated_duration": 15,
      "id": 1,
      "name": "Device Checkup"
    }
  ],
  "status": "waiting",
  "ticket_code": "UxlcssPY"
}
```

**422 Unprocessable Entity**

This request uses `services`. The API expects `service_ids`.

```json
{
  "name": "Juan Dela Cruz",
  "contact_method": "email",
  "email": "juan@example.com",
  "phone_number": "09171234567",
  "description": "Sample description",
  "services": [1, 2]
}
```

```json
{
  "errors": {
    "service_ids": "Choose at least one active service."
  },
  "status": 422,
  "title": "Invalid ticket."
}
```

### PATCH /api/v1/tickets/{id}

Change a ticket's status.

**Parameters**

- Path: `id` is the integer ticket ID.
- Query: none.

**Body**

Send a JSON object with a `status` value. Allowed changes are `waiting` to
`called` or `left`, and `called` to `completed` or `no_show`.

```json
{
  "status": "called"
}
```

**200 OK**

```json
{
  "called_at": "2026-11-28T10:35:20.226265+00:00",
  "created_at": "2026-11-28T10:09:57.182620+00:00",
  "estimated_wait_minutes": 0,
  "id": 13,
  "in_line": null,
  "position": null,
  "services": [
    {
      "active": true,
      "estimated_duration": 45,
      "id": 3,
      "name": "Battery Replacement"
    },
    {
      "active": true,
      "estimated_duration": 15,
      "id": 1,
      "name": "Device Checkup"
    }
  ],
  "status": "called",
  "ticket_code": "UxlcssPY"
}
```

**422 Unprocessable Entity**

```json
{
  "status": "queued"
}
```

```json
{
  "errors": {
    "status": "Must be one of ['called', 'completed', 'left', 'no_show', 'waiting']."
  },
  "status": 422,
  "title": "Invalid change."
}
```

### DELETE /api/v1/tickets/{id}

Delete a ticket and its associated selected services and photos.

**Parameters**

- Path: `id` is the integer ticket ID.
- Query: none.
- Body: none.

**204 No Content**

The response has no body.

**404 Not Found**

```json
{
  "status": 404,
  "title": "Not Found"
}
```

## Ticket lookup by code

### Get a ticket by its ticket code

`GET /api/v1/tickets/by-code/{ticket_code}`

Find a ticket using the ticket code shown to the customer. This returns the
same ticket representation as `GET /api/v1/tickets/{ticket_id}`.

**Parameters**

- `ticket_code` — required path parameter. The exact ticket code. URL-encode
  the value if it contains characters that need encoding.
- Query parameters: none.
- Request body: none.

Example request:

```http
GET /api/v1/tickets/by-code/UxlcssPY
```

**200 OK**

```json
{
  "id": 13,
  "ticket_code": "UxlcssPY",
  "status": "waiting",
  "services": [
    {
      "id": 3,
      "name": "Battery Replacement",
      "estimated_duration": 45,
      "active": true
    }
  ],
  "position": 1,
  "in_line": 1,
  "estimated_wait_minutes": 0,
  "created_at": "2026-11-28T10:09:57.182620+00:00",
  "called_at": null
}
```

**404 Not Found**

```json
{
  "title": "Not Found",
  "status": 404
}
```