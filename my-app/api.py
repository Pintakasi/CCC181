from flask import Blueprint, current_app, request
from sqlalchemy import func
from sqlalchemy.orm import selectinload
from werkzeug.exceptions import HTTPException

from models import Service, ServicesChosen, Ticket, db
from queries import estimated_wait_minutes, queue_position


api = Blueprint("api", __name__, url_prefix="/api/v1")

TICKET_STATUSES = {"waiting", "called", "completed", "no_show", "left"}
MAX_PAGE_SIZE = 100


def problem(status, title, errors=None):
    body = {"title": title, "status": status}
    if errors:
        body["errors"] = errors
    return body, status


@api.errorhandler(HTTPException)
def http_error(error):
    return problem(error.code or 500, error.name)


@api.app_errorhandler(404)
@api.app_errorhandler(405)
def routing_error(error):
    api_path = request.path == api.url_prefix or request.path.startswith(
        f"{api.url_prefix}/"
    )
    if api_path:
        return problem(error.code or 500, error.name)
    return error


@api.errorhandler(Exception)
def server_error(error):
    db.session.rollback()
    current_app.logger.exception("Unhandled API error")
    return problem(500, "Something went wrong.")


def service_json(service):
    return {
        "id": service.id,
        "name": service.name,
        "estimated_duration": service.estimated_duration,
    }


def ticket_json(ticket):
    position, in_line = queue_position(ticket.id)
    chosen_services = sorted(
        ticket.chosen_services,
        key=lambda chosen: chosen.service.name,
    )
    return {
        "id": ticket.id,
        "ticket_code": ticket.ticket_code,
        "status": ticket.status,
        "services": [service_json(chosen.service) for chosen in chosen_services],
        "position": position,
        "in_line": in_line,
        "estimated_wait_minutes": estimated_wait_minutes(ticket),
        "created_at": ticket.created_at.isoformat(),
        "called_at": ticket.called_at.isoformat() if ticket.called_at else None,
    }


def parse_integer_argument(name, default):
    value = request.args.get(name)
    if value is None:
        return default, None
    try:
        return int(value), None
    except ValueError:
        return None, f"{name} must be an integer."


@api.get("/services")
def list_services():
    stmt = (
        db.select(Service)
        .where(Service.active.is_(True))
        .order_by(Service.name)
    )
    return [service_json(service) for service in db.session.scalars(stmt)]


@api.get("/tickets")
def list_tickets():
    status = request.args.get("status", "waiting")
    if status not in TICKET_STATUSES:
        return problem(400, f"Unknown status '{status}'.")

    limit, error = parse_integer_argument("limit", 20)
    if error:
        return problem(400, error)
    offset, error = parse_integer_argument("offset", 0)
    if error:
        return problem(400, error)

    service_id = None
    if "service_id" in request.args:
        service_id, error = parse_integer_argument("service_id", 0)
        if error or service_id <= 0:
            return problem(400, error or "service_id must be a positive integer.")

    limit = min(max(limit, 1), MAX_PAGE_SIZE)
    offset = max(offset, 0)
    conditions = [Ticket.status == status]
    if service_id is not None:
        conditions.append(
            Ticket.chosen_services.any(ServicesChosen.service_id == service_id)
        )

    total = db.session.scalar(
        db.select(func.count(Ticket.id)).where(*conditions)
    )
    stmt = (
        db.select(Ticket)
        .options(
            selectinload(Ticket.chosen_services).selectinload(ServicesChosen.service)
        )
        .where(*conditions)
        .order_by(Ticket.created_at, Ticket.id)
        .limit(limit)
        .offset(offset)
    )
    tickets = db.session.scalars(stmt).all()
    return {
        "items": [ticket_json(ticket) for ticket in tickets],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@api.get("/tickets/<int:ticket_id>")
def get_ticket(ticket_id):
    ticket = db.get_or_404(
        Ticket,
        ticket_id,
        options=[
            selectinload(Ticket.chosen_services).selectinload(ServicesChosen.service)
        ],
    )
    return ticket_json(ticket)
