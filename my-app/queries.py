"""SQL queries for the queue, written with text() and named parameters."""
from sqlalchemy import text

from models import db


WAITING_LIST = text("""
    SELECT t.id,
           t.ticket_code,
           c.name AS customer_name,
           COALESCE(string_agg(DISTINCT s.name, ', ' ORDER BY s.name), 'No service selected')
               AS service_names,
           t.status,
           t.created_at
    FROM tickets AS t
    JOIN customers AS c ON c.id = t.customer_id
    LEFT JOIN services_chosen AS sc ON sc.ticket_id = t.id
    LEFT JOIN services AS s ON s.id = sc.service_id
    WHERE t.status IN ('waiting', 'called')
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


def waiting_list(service_id=None):
    return db.session.execute(
        WAITING_LIST,
        {"service_id": service_id},
    ).mappings().all()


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
