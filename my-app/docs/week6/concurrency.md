# Week 6 call-next concurrency check

## Shared-queue row-lock check

Part 5's example uses one queue per service and asks for one Call next button
per service. This app intentionally does not follow that part of the
instruction: all technicians are expected to handle every service, so Fix
Point uses one shared, first-come, first-served queue. The service filter only
changes which rows are displayed; Call next always claims the oldest waiting
ticket globally.

The equivalent two-session test for this app is:

```sql
BEGIN;
SELECT id
FROM tickets
WHERE status = 'waiting'
ORDER BY created_at, id
LIMIT 1
FOR UPDATE;
```

I ran the query in two independent PostgreSQL sessions. With plain
`FOR UPDATE`, session 1 selected ticket `28` and held its lock. Session 2
blocked while requesting the same oldest row. After session 1 committed
without changing the ticket, session 2 resumed and also selected ticket `28`.
This shows that plain `FOR UPDATE` waits; it does not skip the locked row.

I repeated the test with `FOR UPDATE SKIP LOCKED` in both sessions. Session 1
selected ticket `28`; session 2 immediately skipped that locked row and
selected ticket `29`.

Copied test output:

```text
Global FOR UPDATE: second query blocked; both selected ticket 28 after release.
Global SKIP LOCKED: session 1 selected 28; session 2 immediately selected 29.
```

Neither test changed a ticket's status. The sessions rolled back after the
lock behavior was observed.

## Race in this app and protection

Two staff members can press **Call next** at nearly the same time. Without a
lock, both requests could read the oldest waiting ticket before either changes
its status, then both try to call that same ticket. `call_next` selects the
globally oldest waiting ticket using `created_at, id` and
`with_for_update(skip_locked=True)`, changes it to `called`, sets `called_at`,
and commits immediately. A concurrent request skips that locked ticket and
can claim the next one. If the queue is empty or all waiting tickets are
locked, it returns no ticket.

The row lock protects the claim. A `UNIQUE` constraint would be inappropriate:
many tickets may validly share services, and the race is about concurrently
claiming a waiting ticket, not duplicate service data.
