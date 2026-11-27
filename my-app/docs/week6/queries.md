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