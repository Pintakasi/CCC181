from flask import Blueprint, current_app, request, url_for
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import selectinload
from werkzeug.exceptions import HTTPException

from models import (
    Customer,
    DevicePhoto,
    Service,
    ServicesChosen,
    Technician,
    Ticket,
    db,
)
from queries import call_next, estimated_wait_minutes, queue_position
from utils import generate_ticket_code
from validation import is_valid_email, is_valid_phone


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
        "active": service.active,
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


def _request_data():
    if request.is_json:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return None, "Body must be a JSON object."
        return data, None

    if request.mimetype == "multipart/form-data":
        data = request.form.to_dict()
        service_ids = request.form.getlist("service_ids")
        if service_ids:
            data["service_ids"] = service_ids
        elif "service_id" in request.form:
            data["service_ids"] = [request.form["service_id"]]
        return data, None

    return None, "Body must be a JSON object or multipart/form-data."


def _validate_ticket(data):
    errors = {}
    name = data.get("name")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
        errors["name"] = "Required, up to 100 characters."

    contact_method = data.get("contact_method")
    if contact_method is None:
        contact_method = "email" if "email" in data else "phone"
    email = None
    phone_number = None
    if contact_method == "email":
        email = data.get("email")
        if isinstance(email, str):
            email = email.strip()
        if not is_valid_email(email):
            errors["email"] = "Enter a valid email address."
    elif contact_method == "phone":
        phone_number = data.get("phone_number", data.get("contact"))
        if not isinstance(phone_number, str):
            phone_number = ""
        phone_number = phone_number.strip()
        if not is_valid_phone(phone_number):
            errors["phone_number"] = "Enter a valid cellphone number."
    else:
        errors["contact_method"] = "Must be 'phone' or 'email'."

    description = data.get("description", data.get("message", ""))
    if description is None:
        description = ""
    if not isinstance(description, str):
        errors["description"] = "Must be a string."

    service_ids = data.get("service_ids")
    if service_ids is None and "service_id" in data:
        service_ids = [data["service_id"]]
    if not isinstance(service_ids, list) or not service_ids:
        errors["service_ids"] = "Choose at least one active service."
        service_ids = []
    else:
        parsed_ids = []
        for value in service_ids:
            if isinstance(value, bool):
                errors["service_ids"] = "Every service ID must be a positive integer."
                break
            if isinstance(value, int):
                service_id = value
            elif isinstance(value, str) and value.isascii() and value.isdecimal():
                service_id = int(value)
            else:
                errors["service_ids"] = "Every service ID must be a positive integer."
                break
            if service_id <= 0:
                errors["service_ids"] = "Every service ID must be a positive integer."
                break
            parsed_ids.append(service_id)
        service_ids = list(dict.fromkeys(parsed_ids))
        if not service_ids:
            errors.setdefault("service_ids", "Choose at least one active service.")

    if service_ids and not errors.get("service_ids"):
        services = db.session.scalars(
            db.select(Service).where(
                Service.id.in_(service_ids),
                Service.active.is_(True),
            )
        ).all()
        if len(services) != len(service_ids):
            errors["service_ids"] = "Choose valid active services."
            services = []
    else:
        services = []

    uploaded_photos = [
        photo
        for photo in request.files.getlist("photos")
        if photo.filename
    ]
    if any(
        not photo.mimetype or not photo.mimetype.startswith("image/")
        for photo in uploaded_photos
    ):
        errors["photos"] = "Upload image files only."

    return errors, {
        "name": name.strip() if isinstance(name, str) else "",
        "contact_method": contact_method,
        "email": email.lower() if contact_method == "email" and email else None,
        "phone_number": phone_number if contact_method == "phone" else None,
        "description": description.strip() or None
        if isinstance(description, str)
        else None,
        "services": services,
        "photos": uploaded_photos,
    }


def _validate_service(data, *, partial=False):
    if not isinstance(data, dict):
        return {"body": "Body must be a JSON object."}, {}

    errors = {}
    allowed_fields = {"name", "estimated_duration", "active"}
    for field in data.keys() - allowed_fields:
        errors[field] = "Unknown field."
    if not partial or "name" in data:
        name = data.get("name")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
            errors["name"] = "Required, up to 100 characters."
    if not partial or "estimated_duration" in data:
        duration = data.get("estimated_duration")
        if type(duration) is not int or duration <= 0:
            errors["estimated_duration"] = "Must be a positive integer."
    if "active" in data and not isinstance(data["active"], bool):
        errors["active"] = "Must be a boolean."
    if partial and not data:
        errors["body"] = "Provide at least one field to update."

    values = {}
    if "name" in data and isinstance(data["name"], str):
        values["name"] = data["name"].strip()
    if "estimated_duration" in data:
        values["estimated_duration"] = data["estimated_duration"]
    if "active" in data:
        values["active"] = data["active"]
    return errors, values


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


@api.get("/tickets/by-code/<string:ticket_code>")
def get_ticket_by_code(ticket_code):
    ticket = db.session.scalar(
        db.select(Ticket)
        .options(
            selectinload(Ticket.chosen_services).selectinload(ServicesChosen.service)
        )
        .where(Ticket.ticket_code == ticket_code)
    )
    if ticket is None:
        return problem(404, "Not Found")
    return ticket_json(ticket)


@api.post("/tickets")
def create_ticket():
    data, body_error = _request_data()
    if body_error:
        return problem(400, body_error)

    errors, values = _validate_ticket(data)
    if errors:
        return problem(422, "Invalid ticket.", errors)

    if db.session.get(Technician, 1) is None:
        current_app.logger.error("Cannot create API ticket: technician id 1 is not present.")
        return problem(503, "Ticketing is temporarily unavailable.")

    try:
        if values["contact_method"] == "email":
            customer = db.session.scalar(
                db.select(Customer)
                .where(func.lower(Customer.email) == values["email"])
                .order_by(Customer.id)
                .limit(1)
            )
        else:
            customer = db.session.scalar(
                db.select(Customer)
                .where(Customer.phone_number == values["phone_number"])
                .order_by(Customer.id)
                .limit(1)
            )

        if customer is None:
            customer = Customer(
                name=values["name"],
                phone_number=values["phone_number"],
                email=values["email"],
            )
            db.session.add(customer)
            db.session.flush()
        else:
            customer.name = values["name"]
            if values["email"] is not None:
                customer.email = values["email"]

        ticket = Ticket(
            ticket_code=generate_ticket_code(),
            status="waiting",
            description=values["description"],
            customer_id=customer.id,
            assigned_technician_id=1,
        )
        db.session.add(ticket)
        db.session.flush()
        db.session.add_all(
            ServicesChosen(service_id=service.id, ticket_id=ticket.id)
            for service in values["services"]
        )
        db.session.add_all(
            DevicePhoto(
                photo=photo.read(),
                mime_type=photo.mimetype,
                ticket_id=ticket.id,
            )
            for photo in values["photos"]
        )
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to create API ticket.")
        return problem(500, "The ticket could not be created.")

    return (
        ticket_json(ticket),
        201,
        {"Location": url_for("api.get_ticket", ticket_id=ticket.id)},
    )


NEXT_TICKET_STATUSES = {
    "waiting": {"called", "left"},
    "called": {"completed", "no_show"},
}


@api.patch("/tickets/<int:ticket_id>")
def update_ticket(ticket_id):
    data, body_error = _request_data()
    if body_error:
        return problem(400, body_error)
    if "status" not in data:
        return problem(422, "Invalid change.", {"status": "Required."})

    new_status = data["status"]
    if not isinstance(new_status, str) or new_status not in TICKET_STATUSES:
        return problem(
            422,
            "Invalid change.",
            {"status": f"Must be one of {sorted(TICKET_STATUSES)}."},
        )

    ticket = db.session.scalar(
        db.select(Ticket)
        .where(Ticket.id == ticket_id)
        .with_for_update()
    )
    if ticket is None:
        return problem(404, "Not Found")
    if new_status not in NEXT_TICKET_STATUSES.get(ticket.status, set()):
        return problem(409, f"Cannot go from {ticket.status} to {new_status}.")

    ticket.status = new_status
    if new_status == "called":
        ticket.called_at = func.now()
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to update API ticket %s.", ticket_id)
        return problem(500, "The ticket could not be updated.")
    return ticket_json(ticket)


@api.delete("/tickets/<int:ticket_id>")
def delete_ticket(ticket_id):
    ticket = db.session.get(Ticket, ticket_id)
    if ticket is None:
        return problem(404, "Not Found")
    db.session.delete(ticket)
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to delete API ticket %s.", ticket_id)
        return problem(409, "The ticket could not be deleted.")
    return "", 204

""" Wala ni sya gamit kay ang app kay nag base ug global queue, dili queue per service, gi butang lang ni sya for future purposes """
@api.post("/services/<int:service_id>/call-next")
def api_call_next(service_id):
    service = db.session.get(Service, service_id)
    if service is None:
        return problem(404, "Not Found")
    try:
        ticket = call_next(service_id)
    except SQLAlchemyError:
        current_app.logger.exception(
            "Failed to call the next waiting ticket for service %s.", service_id
        )
        return problem(500, "The next ticket could not be called.")
    if ticket is None:
        return problem(409, "No one is waiting for this service.")
    return ticket_json(ticket)


@api.post("/services")
def create_service():
    data, body_error = _request_data()
    if body_error:
        return problem(400, body_error)
    errors, values = _validate_service(data)
    if errors:
        return problem(422, "Invalid service.", errors)

    service = Service(
        name=values["name"],
        estimated_duration=values["estimated_duration"],
        active=values.get("active", True),
    )
    db.session.add(service)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return problem(409, "A service with that name already exists.")
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to create API service.")
        return problem(500, "The service could not be created.")
    return service_json(service), 201


@api.patch("/services/<int:service_id>")
def update_service(service_id):
    service = db.session.get(Service, service_id)
    if service is None:
        return problem(404, "Not Found")
    data, body_error = _request_data()
    if body_error:
        return problem(400, body_error)
    errors, values = _validate_service(data, partial=True)
    if errors:
        return problem(422, "Invalid service.", errors)

    for field, value in values.items():
        setattr(service, field, value)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return problem(409, "A service with that name already exists.")
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to update API service %s.", service_id)
        return problem(500, "The service could not be updated.")
    return service_json(service)


@api.delete("/services/<int:service_id>")
def delete_service(service_id):
    service = db.session.get(Service, service_id)
    if service is None:
        return problem(404, "Not Found")
    if db.session.scalar(
        db.select(ServicesChosen.id)
        .where(ServicesChosen.service_id == service_id)
        .limit(1)
    ) is not None:
        return problem(409, "This service has tickets and cannot be deleted.")

    db.session.delete(service)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return problem(409, "This service has tickets and cannot be deleted.")
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to delete API service %s.", service_id)
        return problem(500, "The service could not be deleted.")
    return "", 204
