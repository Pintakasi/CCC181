# Week 6 query check

The staff dashboard previously used `selectinload` for the customer, chosen
services, and service records. Re-running that original query pattern against
the current database produced **5 SELECT statements per dashboard load**:

1. Queue tickets
2. Ticket customers
3. Chosen-service records
4. Related services
5. Services for the filter dropdown

The new joined queue query in `queries.py` uses named `:service_id` parameters
and no f-strings. It produces **1 SELECT for the queue**. The complete dashboard
load produces **2 SELECT statements**: one queue query and one service-dropdown
query.

## Row-count check

Checked against the current local database on November 27, 2026:

| Check | Before | After | Result |
| --- | ---: | ---: | --- |
| Unfiltered waiting/called ticket rows | 3 | 3 | Same ticket IDs and order; no duplicates |
| Tickets matching the first available service filter | 2 | 2 | Same ticket IDs and order |
| `SELECT count(*) FROM tickets WHERE status IN ('waiting', 'called')` | 3 | 3 returned by joined query | Passed |

The number of rows reflects the database contents when checked and may change
as tickets are added or their statuses change.

## Staff reports

The daily summary uses a CTE and filtered counts to summarize the last seven
Philippine calendar days. In this app, `completed` is the served state and
`no_show` is the no-show state.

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

The service report uses left joins so services with no tickets today remain
visible. It counts tickets per service and averages the interval between
`created_at` and `called_at`; tickets not yet called do not contribute to the
average.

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

### 4e. Check the numbers by hand

This is a query-level check, not a manual browser join-queue test. I created
five temporary ticket rows dated today in Manila time: two completed, one
left, and two still waiting. Four selected Device Checkup and one selected
Screen Replacement. The two completed tickets had waits of 10 and 20 minutes.
The test ran against temporary tables in a transaction that was rolled back;
it did not add or change persistent database records. Separately, I opened
`/staff/reports` in the browser against the existing database to verify that
the page renders, but those actual report values are not the five-ticket
fixture above. The assignment's example service names do not exist in this
repair app, so the fixture uses its actual service names.

| Query | Expected (by hand) | Actual | Match? |
| --- | --- | --- | --- |
| Daily summary, today | joined 5, served 2, no-show 0, left 1, 40.0% | joined 5, served 2, no-show 0, left 1, 40.0% | Yes |
| Today by service | Device Checkup 4 (15 min avg), Screen Replacement 1 (dash), all other services 0 (dash) | Device Checkup 4 (15 min avg), Screen Replacement 1 (dash), all other services 0 (dash) | Yes |

The waiting-list query calculates the dashboard's `waiting_long` badge using
this subquery. Only tickets still waiting can be flagged; when no tickets have
been called, the average is `NULL` and no ticket is flagged.

```sql
t.status = 'waiting'
AND t.created_at < now() - (
    SELECT AVG(called_at - created_at)
    FROM tickets
    WHERE called_at IS NOT NULL
) AS waiting_long
```
