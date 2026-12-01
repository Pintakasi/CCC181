"""SQL queries for the queue, written with text() and named parameters."""
from sqlalchemy import func, text
from sqlalchemy.exc import SQLAlchemyError

from models import Service, ServicesChosen, Ticket, db


WAITING_LIST = text("""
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
    ORDER BY t.created_at, t.id
""")


def waiting_list(service_id=None, status_filter="active"):
    return db.session.execute(
        WAITING_LIST,
        {"service_id": service_id, "status_filter": status_filter},
    ).mappings().all()


def call_next(service_id: int | None = None) -> Ticket | None:
    """Call the oldest waiting ticket, optionally requiring a selected service."""
    stmt = (
        db.select(Ticket)
        .where(Ticket.status == "waiting")
        .order_by(Ticket.created_at, Ticket.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if service_id is not None:
        stmt = stmt.where(
            Ticket.chosen_services.any(ServicesChosen.service_id == service_id)
        )

    try:
        ticket = db.session.scalars(stmt).first()
        if ticket is None:
            db.session.rollback()
            return None
        ticket.status = "called"
        ticket.called_at = func.now()
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        raise
    return ticket


DAILY_SUMMARY = text("""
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
    LIMIT 7
""")


def daily_summary():
    return db.session.execute(DAILY_SUMMARY).mappings().all()


SERVICES_TODAY = text("""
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
    ORDER BY tickets DESC, s.name
""")


def services_today():
    return db.session.execute(SERVICES_TODAY).mappings().all()


POSITION = text("""
    WITH line AS (
        SELECT id,
               ROW_NUMBER() OVER (ORDER BY created_at, id) AS position,
               COUNT(*) OVER () AS in_line
        FROM tickets
        WHERE status = 'waiting'
    )
    SELECT position, in_line FROM line WHERE id = :ticket_id
""")


def queue_position(ticket_id):
    """Return (position, in_line) for a waiting ticket, or (None, None) otherwise."""
    row = db.session.execute(POSITION, {"ticket_id": ticket_id}).first()
    return (row.position, row.in_line) if row else (None, None)


def estimated_wait_minutes(ticket):
    """Estimate the wait from the services requested by earlier waiting tickets."""
    return db.session.scalar(
        db.select(func.coalesce(func.sum(Service.estimated_duration), 0))
        .join(ServicesChosen, ServicesChosen.service_id == Service.id)
        .join(Ticket, Ticket.id == ServicesChosen.ticket_id)
        .where(
            Ticket.status == "waiting",
            Ticket.id < ticket.id,
        )
    )
