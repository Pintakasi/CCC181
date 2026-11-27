# Part 6: Indexes and `EXPLAIN ANALYZE`

## Adaptation to this project

This app does not have a `users` table or a `tickets.service_id` column. Tickets belong to customers through `customer_id`, and services are associated through `services_chosen.ticket_id`. The status value for a waiting ticket is `waiting`, matching the app's schema.

The production queue queries are therefore the shared waiting queue:

```sql
SELECT id
FROM tickets
WHERE status = 'waiting'
ORDER BY created_at, id;
```

and the service-filtered waiting line:

```sql
SELECT t.id
FROM tickets t
WHERE t.status = 'waiting'
  AND EXISTS (
      SELECT 1
      FROM services_chosen sc
      WHERE sc.ticket_id = t.id
        AND sc.service_id = 2
  )
ORDER BY t.created_at, t.id;
```

The measurements below used 200,000 practice tickets and 200,000 service associations in the development database.

## Before indexes

### Shared waiting queue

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

### Service-filtered waiting queue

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

## Added indexes

The migration `686ff098b3e2_add_ticket_and_service_indexes.py` adds:

- `ix_tickets_customer_id` for the foreign-key relationship from tickets to customers.
- `ix_tickets_waiting_created_at_id`, a partial index for `status = 'waiting'` ordered by `created_at, id`.
- `ix_tickets_created_at` for date/report queries.
- `ix_services_chosen_ticket_service` for ticket-to-service lookups.
- `ix_services_chosen_service_ticket` for service-to-ticket lookups and filtering.

The partial index is small because it contains only waiting tickets, and its key order directly supports the queue ordering.

## After indexes

### Shared waiting queue

```text
Index Only Scan using ix_tickets_waiting_created_at_id on tickets  (cost=0.29..615.30 rows=19934 width=12) (actual time=0.022..2.116 rows=20015 loops=1)
  Heap Fetches: 0
Planning Time: 0.297 ms
Execution Time: 2.674 ms
```

### Service-filtered waiting queue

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

## Comparison

Before the indexes, PostgreSQL performed sequential scans of the 200,000-row tickets table and a sequential scan of the service association table. The shared waiting query took 21.893 ms. After adding the partial waiting index, it became an index-only scan and took 2.674 ms, about an 8.2× speedup.

The service-filtered plan also improved. It changed from parallel sequential scans on both tables to index-only scans using `ix_tickets_waiting_created_at_id` and `ix_services_chosen_service_ticket`. Execution time fell from 21.628 ms to 7.400 ms. A sort remains because the service-filtered plan still combines the waiting tickets and selected-service association, but the expensive table scans are eliminated.
