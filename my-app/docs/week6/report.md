## 1 Title details:
   App name: Fix Point


   Setting: Cellphone repair shop


   Student: Vince Ryan P. Dizon


   Student ID: 2024-2127


   Section: CS3A


   Date: Dec 1, 2026


   PR LINK:

## 2 Plan

The plan identifies the queue information customers and staff need, including available services, ticket status and position, estimated wait, service-specific filtering, and daily outcomes. It also defines REST endpoints for listing services and tickets, joining and tracking the queue, changing ticket status, calling the next ticket, and managing services. See the [full plan](./plan.md) and the [API documentation](../api.md).

## 3 Queries

For each query, capture both the source code and the screen where its result appears. In VS Code, open the linked file and frame the named constant/function and its complete SQL block in the editor. In the running app, open the route or view noted below and include its heading and relevant row/card in the screenshot.

### 3.1 Staff queue JOIN

This query joins tickets to customers and their selected services, so Winston can see who is waiting, what service they need, and their status. The `EXISTS` filter restricts results to a selected service without duplicating tickets.

```sql
SELECT t.id,
       t.ticket_code,
       c.name AS customer_name,
       COALESCE(string_agg(DISTINCT s.name, ', ' ORDER BY s.name), 'No service selected')
           AS service_names,
       t.status,
       t.created_at,
       t.status = 'waiting'
       AND t.created_at < now() - (
           SELECT AVG(called_at - created_at)
           FROM tickets
           WHERE called_at IS NOT NULL
       ) AS waiting_long
FROM tickets AS t
JOIN customers AS c ON c.id = t.customer_id
LEFT JOIN services_chosen AS sc ON sc.ticket_id = t.id
LEFT JOIN services AS s ON s.id = sc.service_id
WHERE (
      :status_filter = 'all'
      OR (:status_filter = 'active' AND t.status IN ('waiting', 'called'))
      OR t.status = :status_filter
  )
  AND (
      CAST(:service_id AS integer) IS NULL
      OR EXISTS (
          SELECT 1
          FROM services_chosen AS filter_sc
          WHERE filter_sc.ticket_id = t.id
            AND filter_sc.service_id = CAST(:service_id AS integer)
      )
  )
GROUP BY t.id, c.name
ORDER BY t.created_at, t.id;
```

- **Requirement:** FR-07 (staff can see ticket ID, customer name, service, and status) and FR-06 (filter tickets by service). FR-17's device photo and concern are loaded separately in ticket details; they are not selected by this queue-list query.


![s1](./screenshots/staff-q-join.png)
![s2](./screenshots/staff-q-join-filterbyservice.png)


### 3.2 Window function — customer queue position

```sql
WITH line AS (
    SELECT id,
           ROW_NUMBER() OVER (ORDER BY created_at, id) AS position,
           COUNT(*) OVER () AS in_line
    FROM tickets
    WHERE status = 'waiting'
)
SELECT position, in_line
FROM line
WHERE id = :ticket_id;
```

- **Requirement:** FR-02 (show the customer how many people are ahead and their queue position).

![s1](./screenshots/q-pos.png)

### 3.3 Report — daily ticket summary

```sql
WITH daily AS (
    SELECT (created_at AT TIME ZONE 'Asia/Manila')::date AS day,
           COUNT(*) AS joined,
           COUNT(*) FILTER (WHERE status = 'completed') AS served,
           COUNT(*) FILTER (WHERE status = 'no_show') AS no_show,
           COUNT(*) FILTER (WHERE status = 'left') AS left_queue
    FROM tickets
    GROUP BY 1
)
SELECT day, joined, served, no_show, left_queue,
       ROUND(100.0 * served / joined, 1) AS served_pct
FROM daily
ORDER BY day DESC
LIMIT 7;
```

- **Requirement:** FR-05 (record completed/served and no-show outcomes) and FR-03 (record customers who leave the queue); the report summarizes those outcomes by day.

![screenshot](./screenshots/daily-summary.png)

### 3.4 Report — today by service

```sql
SELECT s.name,
       COUNT(t.id) AS tickets,
       AVG(t.called_at - t.created_at) AS avg_wait
FROM services AS s
LEFT JOIN (
    SELECT DISTINCT service_id, ticket_id
    FROM services_chosen
) AS sc ON sc.service_id = s.id
LEFT JOIN tickets AS t
       ON t.id = sc.ticket_id
      AND (t.created_at AT TIME ZONE 'Asia/Manila')::date
          = (now() AT TIME ZONE 'Asia/Manila')::date
GROUP BY s.id, s.name
ORDER BY tickets DESC, s.name;
```

- **Requirement/persona:** Winston is the staff/technician persona. This report gives him today’s ticket volume and average wait by service. The Week 6 plan does not assign a separate FR number to this specific report; it supports staff queue/service management (related to FR-04 and FR-07).

![screenshot](./screenshots/2daybyservice.png)

### 3.5 Persona view — Winston’s staff dashboard

Winston’s scenario is represented by the staff dashboard: `WAITING_LIST` (section 3.1) supplies the customer and service details, and the dashboard provides the “Call next” action. The service report above is his additional daily overview; neither requires inventing a new query.

- **Requirements:** FR-04 (call the next waiting ticket for a service) and FR-07 (see ticket ID, customer name, service, and status).

![screenshot](./screenshots/staff-q-join.png)

### 3.6 Subquery — “Waiting long” badge

This scalar subquery compares a waiting ticket’s age with the average time between ticket creation and being called:

```sql
SELECT AVG(called_at - created_at)
FROM tickets
WHERE called_at IS NOT NULL;
```

It is used in the staff queue query as:

```sql
t.status = 'waiting'
AND t.created_at < now() - (
    SELECT AVG(called_at - created_at)
    FROM tickets
    WHERE called_at IS NOT NULL
) AS waiting_long
```

- **Requirement:** There is no separate FR for this alert in the Week 6 plan. It is an extra staff aid displayed alongside the FR-07 queue information.

![screenshot](./screenshots/waiting-long.png)

## 4 Correctness

The expected-versus-actual results below are from the by-hand query check documented in [`queries.md`](./queries.md). Five temporary ticket rows dated today in Manila time were used: two completed, one left, and two waiting. Four selected Device Checkup and one selected Screen Replacement; the completed tickets had waits of 10 and 20 minutes.

| Query | Expected (by hand) | Actual | Match? |
| --- | --- | --- | --- |
| Daily summary, today | joined 5, served 2, no-show 0, left 1, 40.0% | joined 5, served 2, no-show 0, left 1, 40.0% | Yes |
| Today by service | Device Checkup 4 (15 min avg), Screen Replacement 1 (dash), all other services 0 (dash) | Device Checkup 4 (15 min avg), Screen Replacement 1 (dash), all other services 0 (dash) | Yes |

## 5 Concurrency

The two-session PostgreSQL test and the app-specific race analysis are documented in [`concurrency.md`](./concurrency.md). Fix Point uses one shared first-come, first-served queue, so this test locks the globally oldest waiting ticket rather than a ticket for a particular service.

| Test | Session 1 | Session 2 | Observed result |
| --- | --- | --- | --- |
| Plain `FOR UPDATE` | Selected ticket 28 and held its row lock | Blocked until session 1 released the lock, then selected ticket 28 | Both sessions selected ticket 28 in sequence; a plain row lock waits rather than skipping. |
| `FOR UPDATE SKIP LOCKED` | Selected ticket 28 and held its row lock | Immediately skipped ticket 28 and selected ticket 29 | Concurrent claims can move to a different unlocked waiting ticket. |

Neither test changed ticket status; both sessions rolled back after observing the lock behavior.

**Race in Fix Point:** Two staff members may press **Call next** at nearly the same time. Without locking, both requests could select the same oldest waiting ticket before either updates it. The app protects this claim with `with_for_update(skip_locked=True)`, orders tickets by `created_at, id`, marks the claimed ticket `called`, sets `called_at`, and commits. A concurrent request skips the locked row and can claim the next waiting ticket. If no eligible waiting ticket is available, the operation returns no ticket. A `UNIQUE` constraint would not address this race because the issue is competing claims, not duplicate service data.

See [`concurrency.md`](./concurrency.md) for the SQL used in the two-terminal test and its complete notes.

## 6 Performance

Measurements are from the development database with 200,000 practice tickets and 200,000 service associations. The test queries represent Fix Point’s shared waiting queue and service-filtered waiting line; the schema does not have a `users` table or `tickets.service_id`. The complete test setup and recorded `EXPLAIN ANALYZE` output are in [`performance.md`](./performance.md).

| Query | Before indexes | After indexes | Change |
| --- | ---: | ---: | --- |
| Shared waiting queue | 21.893 ms | 2.674 ms | About 8.2× faster |
| Service-filtered waiting queue | 21.628 ms | 7.400 ms | About 2.9× faster |

### What changed

Before the indexes, PostgreSQL used a sequential scan and sort for the shared queue. The service-filtered query used parallel sequential scans of `tickets` and `services_chosen`, followed by a hash semi-join and sort.

The migration `686ff098b3e2_add_ticket_and_service_indexes.py` added a partial index on waiting tickets ordered by `(created_at, id)`, plus indexes for ticket/customer and ticket/service lookups. Afterward, the shared queue used an index-only scan on `ix_tickets_waiting_created_at_id` and no sort. The filtered query used index-only scans on `ix_tickets_waiting_created_at_id` and `ix_services_chosen_service_ticket`; a hash semi-join and final sort remained. The measured output shows 0 heap fetches for the index-only scans.

<details>
<summary>Recorded EXPLAIN ANALYZE plans</summary>

**Shared waiting queue — before**

```text
Sort  (cost=5742.56..5793.31 rows=20301 width=12) (actual time=20.125..21.026 rows=20015 loops=1)
  Sort Key: created_at, id
  Sort Method: quicksort  Memory: 1394kB
  ->  Seq Scan on tickets  (cost=0.00..4290.10 rows=20301 width=12) (actual time=0.009..16.463 rows=20015 loops=1)
        Filter: ((status)::text = 'waiting'::text)
        Rows Removed by Filter: 179993
Planning Time: 0.273 ms
Execution Time: 21.893 ms
```

**Shared waiting queue — after**

```text
Index Only Scan using ix_tickets_waiting_created_at_id on tickets  (cost=0.29..615.30 rows=19934 width=12) (actual time=0.022..2.116 rows=20015 loops=1)
  Heap Fetches: 0
Planning Time: 0.297 ms
Execution Time: 2.674 ms
```

**Service-filtered waiting queue — before**

```text
Gather Merge  (cost=7071.46..7211.99 rows=1222 width=12) (actual time=18.851..21.539 rows=1982 loops=1)
  Workers Planned: 1
  Workers Launched: 1
  ->  Sort  (cost=6071.45..6074.51 rows=1222 width=12) (actual time=17.376..17.425 rows=991 loops=2)
        Sort Key: t.created_at, t.id
        Sort Method: quicksort  Memory: 83kB
        Worker 0:  Sort Method: quicksort  Memory: 52kB
        ->  Parallel Hash Semi Join  (cost=2703.20..6008.79 rows=1222 width=12) (actual time=7.600..17.160 rows=991 loops=2)
              Hash Cond: (t.id = sc.ticket_id)
              ->  Parallel Seq Scan on tickets t  (cost=0.00..3260.65 rows=11942 width=12) (actual time=0.009..8.191 rows=10008 loops=2)
                    Filter: ((status)::text = 'waiting'::text)
                    Rows Removed by Filter: 89996
              ->  Parallel Hash  (cost=2552.65..2552.65 rows=12044 width=4) (actual time=7.364..7.364 rows=10026 loops=2)
                    Buckets: 32768  Batches: 1  Memory Usage: 1056kB
                    ->  Parallel Seq Scan on services_chosen sc  (cost=0.00..2552.65 rows=12044 width=4) (actual time=0.006..5.768 rows=10026 loops=2)
                          Filter: (service_id = 2)
                          Rows Removed by Filter: 89979
Planning Time: 0.405 ms
Execution Time: 21.628 ms
```

**Service-filtered waiting queue — after**

```text
Sort  (cost=1606.11..1611.01 rows=1958 width=12) (actual time=7.253..7.314 rows=1982 loops=1)
  Sort Key: t.created_at, t.id
  Sort Method: quicksort  Memory: 110kB
  ->  Hash Semi Join  (cost=809.94..1499.06 rows=1958 width=12) (actual time=3.986..7.052 rows=1982 loops=1)
        Hash Cond: (t.id = sc.ticket_id)
        ->  Index Only Scan using ix_tickets_waiting_created_at_id on tickets t  (cost=0.29..615.30 rows=19934 width=12) (actual time=0.008..1.630 rows=20015 loops=1)
              Heap Fetches: 0
        ->  Hash  (cost=564.14..564.14 rows=19641 width=4) (actual time=3.907..3.907 rows=20051 loops=1)
              Buckets: 32768  Batches: 1  Memory Usage: 961kB
              ->  Index Only Scan using ix_services_chosen_service_ticket on services_chosen sc  (cost=0.42..564.14 rows=19641 width=4) (actual time=0.023..2.068 rows=20051 loops=1)
                    Index Cond: (service_id = 2)
                    Heap Fetches: 0
Planning Time: 0.280 ms
Execution Time: 7.400 ms
```

</details>

## 7 API

The table below summarizes the versioned REST API endpoints from the [Week 6 plan](./plan.md#1b-api-endpoints). For request/response schemas and examples, see the [API documentation](../api.md).

| Method and path | Purpose | Success | Errors | Requirement |
| --- | --- | --- | --- | --- |
| `GET /api/v1/services` | List active repair services | 200 | — | FR-01 |
| `GET /api/v1/tickets?status=waiting&service_id={id}&limit=20&offset=0` | List tickets, filtered by status or service and paged | 200 | 400 | FR-06, FR-07 |
| `POST /api/v1/tickets` | Join the queue with contact details and selected services; optional description, with photos uploaded as `multipart/form-data` | 201 | 400, 422 | FR-01, FR-17 |
| `GET /api/v1/tickets/{id}` | Get a ticket's code, services, status, people ahead, and estimated wait | 200 | 404 | FR-02 |
| `PATCH /api/v1/tickets/{id}` | Transition `waiting` to `called` or `left`, and `called` to `completed` or `no_show` | 200 | 404, 409, 422 | FR-03, FR-04, FR-05 |
| `DELETE /api/v1/tickets/{id}` | Remove a mistaken ticket | 204 | 404 | No dedicated FR |
| `POST /api/v1/services/{id}/call-next` | Call the oldest waiting ticket for a service | 200 | 404, 409 | FR-04 |
| `POST /api/v1/services` | Add a repair service | 201 | 400, 409, 422 | No dedicated FR |
| `PATCH /api/v1/services/{id}` | Update a repair service's name, estimated duration, or active status | 200 | 404, 409, 422 | No dedicated FR |
| `DELETE /api/v1/services/{id}` | Delete a repair service that has no tickets | 204 | 404, 409 | No dedicated FR |

### Sample Success
![success](./screenshots/sample-success.png)
### Sample Error
![error](./screenshots/sample-err.png)

## 8 Tests
### Collections result screenshots
![ss1](./screenshots/1.png)
![ss3](./screenshots/3.png)
![ss2](./screenshots/2.png)
![ss4](./screenshots/4.png)
![ss5](./screenshots/5.png)
![ss6](./screenshots/6.png)
![ss7](./screenshots/7.png)
![ss8](./screenshots/8.png)

## 9 Reflection

The most challenging part for me was implementing the given instructions because this was my first time developing a project using Python and its related frameworks, and I also struggled in testing concurrency and performance.

## Declaration

I used Github Copilot to assist me in understanding and implementing features/instructions

