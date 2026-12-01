import os
from datetime import timedelta, timezone

from flask import (
    Flask,
    Response,
    abort,  # returns HTTP errors
    flash,  # displays temporary messages
    redirect,
    render_template,  # renders HTML
    request,  # request object
    url_for,  # generates a URL using a route's endpoint
)

#W4 Imports
from dotenv import load_dotenv #loads .env variables
from flask_migrate import Migrate #migrations manager
from sqlalchemy import func #SQL functions
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import selectinload # Load the main records first, then load all their related records in one batch.

from models import Customer, Technician, Service, Ticket, ServicesChosen, DevicePhoto, db
from queries import call_next as call_next_ticket
from queries import (
    daily_summary,
    estimated_wait_minutes,
    queue_position,
    services_today,
    waiting_list,
)
from validation import is_valid_email, is_valid_phone
from utils import generate_ticket_code
from api import TICKET_STATUSES, api

PH_TIME = timezone(timedelta(hours=8))

load_dotenv()

app = Flask(__name__)
app.secret_key = "dev-only-change-me"

app.config["SQLALCHEMY_DATABASE_URI"] = os.environ["DATABASE_URL"]
app.config["SQLALCHEMY_ECHO"] = os.environ.get("SQLALCHEMY_ECHO") == "1" #prints every SQL query it executes to the console/log

db.init_app(app) #	Connects the SQLAlchemy database
migrate = Migrate(app, db)# Connects Flask-Migrate to thge app and database to manage database migrations.
app.register_blueprint(api)

#convert datetime value to PH time
@app.template_filter("local")
def local_time(value):
    """Show a database time in Philippine time, e.g. Oct 26, 08:01 AM."""
    return value.astimezone(PH_TIME).strftime("%b %d, %I:%M %p") if value else ""



@app.cli.command("seed")
def seed():
    """Add the starting repair services and technician if they are not there yet."""
    starting = [
        ("Device Checkup", 15),
        ("Screen Replacement", 60),
        ("Battery Replacement", 45),
        ("Charging Port Repair", 60),
        ("LCD and Touchscreen Repair", 90),
        ("Camera Repair or Replacement", 45),
        ("Speaker and Microphone Repair", 45),
        ("Power Button and Volume Button Repair", 45),
        ("Water Damage Repair", 120),
        ("Motherboard Repair", 120),
    ]
    for name, minutes in starting:
        exists = db.session.scalar(db.select(Service).filter_by(name=name))
        if exists is None:
            db.session.add(Service(name=name, estimated_duration=minutes))
    if db.session.scalar(db.select(Technician).limit(1)) is None:
        db.session.add(
            Technician(
                full_name="Winston Lee",
                username="winston",
                password_hash="hashed_password_1",
            )
        )
    db.session.commit()
    print("Services and technician are ready.")



@app.route("/")
def index():
    return render_template("index.html")

#Finds the customer's ticket so the customer can re-access after closing the browser
@app.post("/queue/lookup")
def ticket_lookup():
    ticket_code = request.form.get("ticket_code", "").strip()
    ticket_data = db.session.scalar(
        db.select(Ticket).where(Ticket.ticket_code == ticket_code)
    )
    if ticket_data is None:
        flash(
            "Ticket not found, please try again!",
            "danger",
        )
        return redirect(url_for("index"))
    return redirect(url_for("ticket", ticket_id=ticket_data.id))


#can be refactored to just render the ticket.html and create rest api to give the required data and call it inside ticket.html
#Route for displaying myplace(ticket info)
@app.get("/queue/<int:ticket_id>")
def ticket(ticket_id):
    t = db.get_or_404(Ticket, ticket_id)
    position, in_line = queue_position(t.id)
    return render_template(
        "ticket.html",
        ticket=t,
        services=[chosen.service for chosen in t.chosen_services],
        position=position,
        in_line=in_line,
        estimated_wait_minutes=estimated_wait_minutes(t),
    )

#here
@app.get("/queue/<int:ticket_id>/status.json")
def ticket_status(ticket_id):
    t = db.get_or_404(Ticket, ticket_id)
    position, in_line = queue_position(t.id)
    return {
        "status": t.status,
        "position": position,
        "in_line": in_line,
        "estimated_wait_minutes": estimated_wait_minutes(t),
    }


@app.post("/queue/<int:ticket_id>/leave")
def leave_queue(ticket_id):
    t = db.session.get(Ticket, ticket_id)
    if t is None:
        abort(404)
    t.status = "left"
    db.session.commit()
    flash("You have left the queue.", "success")
    return redirect(url_for("index"))


# UNUSED DEMO ROUTE: not referenced by the application templates or workflow.
# Kept commented out for reference.
# @app.route("/hello")
# def hello():
#     return "Hello, CCC181!"


if __name__ == "__main__":
    # Lets you also start the app with: python app.py
    app.run(debug=True)

#Added 

#Retrieves all services ordered by name from database
def all_services(active_only=False):
    stmt = db.select(Service).order_by(Service.name)
    if active_only:
        stmt = stmt.where(Service.active.is_(True))
    return db.session.scalars(stmt).all()

#Serves the join.html when a client requests for GET /join
@app.get("/join")
def join_form():
    return render_template("join.html", services=all_services(active_only=True), form={})



@app.post("/join")
def join():
    form = request.form
    name = form.get("name", "").strip()
    contact_method = form.get("contact_method", "phone")
    contact = (
        form.get("email", "").strip()
        if contact_method == "email"
        else form.get("contact", "").strip()
    )
    description = form.get("message", "").strip()
    selected_services = form.getlist("service_ids")
    uploaded_photos = [photo for photo in request.files.getlist("photos") if photo.filename]

    errors = {}
    if not name:
        errors["name"] = "Enter your name."
    elif len(name) > 100:
        errors["name"] = "Name must be 100 characters or fewer."
    if contact_method == "email":
        if not is_valid_email(contact):
            errors["email"] = "Enter a valid email address."
    elif contact_method != "phone" or not is_valid_phone(contact):
        errors["contact"] = "Please enter a valid cellphone number."

    service_ids = []
    try:
        if not selected_services or any(
            not value.isascii() or not value.isdecimal()
            for value in selected_services
        ):
            raise ValueError
        service_ids = list(dict.fromkeys(int(value) for value in selected_services))
    except ValueError:
        errors["services"] = "Choose at least one valid service."

    services = (
        db.session.scalars(
            db.select(Service).where(
                Service.id.in_(service_ids),
                Service.active.is_(True),
            )
        ).all()
        if service_ids
        else []
    )
    if service_ids and len(services) != len(service_ids):
        errors["services"] = "Choose valid active services from the list."

    if any(not photo.mimetype or not photo.mimetype.startswith("image/") for photo in uploaded_photos):
        errors["photos"] = "Upload image files only."

    if errors:
        if "email" in errors:
            flash(errors["email"], "danger")
        elif "contact" in errors:
            flash("Please enter a valid cellphone number", "danger")
        else:
            flash("Please fix the highlighted fields.", "danger")
        return render_template(
            "join.html",
            services=all_services(active_only=True),
            form=form,
            errors=errors,
            selected_services=selected_services,
        ), 400

    if db.session.get(Technician, 1) is None:
        app.logger.error("Cannot create ticket: technician id 1 is not present.")
        errors["form"] = "Ticketing is temporarily unavailable. Please try again later."
        return render_template(
            "join.html",
            services=all_services(active_only=True),
            form=form,
            errors=errors,
            selected_services=selected_services,
        ), 503

    photo_data = [
        (photo.read(), photo.mimetype)
        for photo in uploaded_photos
    ]
    try:
        if contact_method == "email":
            normalized_email = contact.lower()
            customer = db.session.scalar(
                db.select(Customer)
                .where(func.lower(Customer.email) == normalized_email)
                .order_by(Customer.id)
                .limit(1)
            )
        else:
            normalized_email = None
            customer = db.session.scalar(
                db.select(Customer)
                .where(Customer.phone_number == contact)
                .order_by(Customer.id)
                .limit(1)
            )
        if customer is None:
            customer = Customer(
                name=name,
                phone_number=contact if contact_method == "phone" else None,
                email=normalized_email,
            )
            db.session.add(customer)
            db.session.flush()
        else:
            customer.name = name
            if normalized_email is not None:
                customer.email = normalized_email

        new_ticket = Ticket(
            ticket_code=generate_ticket_code(),
            status="waiting",
            description=description or None,
            customer_id=customer.id,
            assigned_technician_id=1,
        )
        db.session.add(new_ticket)
        db.session.flush()

        db.session.add_all(
            ServicesChosen(service_id=service.id, ticket_id=new_ticket.id)
            for service in services
        )
        db.session.add_all(
            DevicePhoto(photo=data, mime_type=mime_type, ticket_id=new_ticket.id)
            for data, mime_type in photo_data
        )
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Failed to save a new customer ticket.")
        errors["form"] = "We could not save your ticket. Please try again."
        return render_template(
            "join.html",
            services=all_services(active_only=True),
            form=form,
            errors=errors,
            selected_services=selected_services,
        ), 500

    flash(f"You joined the queue. Your ticket code is {new_ticket.ticket_code}.", "success")
    return redirect(url_for("ticket", ticket_id=new_ticket.id))


@app.get("/staff")
def staff_dashboard():
    service_id = request.args.get("service_id", type=int)
    if service_id is not None:
        db.get_or_404(Service, service_id)

    status_filter = request.args.get("status", "active")
    valid_status_filters = {"active", "all", *TICKET_STATUSES}
    if status_filter not in valid_status_filters:
        abort(400, description="Unknown ticket status filter.")

    queue = waiting_list(service_id, status_filter)
    next_ticket = next(
        (ticket for ticket in waiting_list() if ticket["status"] == "waiting"),
        None,
    )
    return render_template(
        "staff.html",
        queue=queue,
        services=all_services(),
        selected=service_id,
        selected_status=status_filter,
        ticket_statuses=sorted(TICKET_STATUSES),
        next_ticket=next_ticket,
    )


@app.get("/staff/tickets/<int:ticket_id>/details.json")
def staff_ticket_details(ticket_id):
    ticket_data = db.session.scalar(
        db.select(Ticket)
        .options(selectinload(Ticket.customer), selectinload(Ticket.photos))
        .where(Ticket.id == ticket_id)
    )
    if ticket_data is None:
        abort(404)

    customer = ticket_data.customer
    return {
        "ticket_code": ticket_data.ticket_code,
        "status": ticket_data.status,
        "created_at": ticket_data.created_at.isoformat(),
        "description": ticket_data.description,
        "contact": {
            "phone_number": customer.phone_number,
            "email": customer.email,
        },
        "photos": [
            {
                "url": url_for(
                    "staff_ticket_photo",
                    ticket_id=ticket_data.id,
                    photo_id=photo.id,
                )
            }
            for photo in ticket_data.photos
        ],
    }


@app.get("/staff/tickets/<int:ticket_id>/photos/<int:photo_id>")
def staff_ticket_photo(ticket_id, photo_id):
    photo = db.session.scalar(
        db.select(DevicePhoto).where(
            DevicePhoto.ticket_id == ticket_id,
            DevicePhoto.id == photo_id,
        )
    )
    if photo is None:
        abort(404)

    mime_type = photo.mime_type
    if mime_type == "application/octet-stream":
        image_signatures = (
            (b"\x89PNG\r\n\x1a\n", "image/png"),
            (b"\xff\xd8\xff", "image/jpeg"),
            (b"GIF87a", "image/gif"),
            (b"GIF89a", "image/gif"),
            (b"RIFF", "image/webp"),
            (b"BM", "image/bmp"),
        )
        mime_type = next(
            (
                detected_type
                for signature, detected_type in image_signatures
                if photo.photo.startswith(signature)
                and (signature != b"RIFF" or photo.photo[8:12] == b"WEBP")
            ),
            mime_type,
        )

    return Response(
        photo.photo,
        mimetype=mime_type,
        headers={"X-Content-Type-Options": "nosniff"},
    )


@app.get("/staff/reports")
def staff_reports():
    return render_template(
        "reports.html",
        days=daily_summary(),
        services=services_today(),
    )


# Manage services 
@app.get("/staff/services")
def services_list():
    services = db.session.scalars(
        db.select(Service)
        .options(selectinload(Service.tickets))
        .order_by(Service.name)
    ).all()
    return render_template("services.html", services=services)


@app.post("/staff/services")
def service_create():
    name = request.form.get("name", "").strip()
    minutes = request.form.get("avg_minutes", type=int)
    if not name or len(name) > 100 or minutes is None or minutes <= 0:
        flash("Enter a name (up to 100 characters) and minutes greater than 0.", "danger")
        return redirect(url_for("services_list"))

    db.session.add(Service(name=name, estimated_duration=minutes))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash(f'A service named "{name}" already exists.', "danger")
    else:
        flash(f'Service "{name}" added.', "success")
    return redirect(url_for("services_list"))


@app.post("/staff/services/<int:service_id>/edit")
def service_edit(service_id):
    service = db.get_or_404(Service, service_id)
    name = request.form.get("name", "").strip()
    minutes = request.form.get("avg_minutes", type=int)
    if not name or len(name) > 100 or minutes is None or minutes <= 0:
        flash("Enter a name (up to 100 characters) and minutes greater than 0.", "danger")
        return redirect(url_for("services_list"))

    service.name = name
    service.estimated_duration = minutes
    service.active = request.form.get("active") == "on"
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash(f'A service named "{name}" already exists.', "danger")
    else:
        flash(f'Service "{name}" updated.', "success")
    return redirect(url_for("services_list"))


@app.post("/staff/services/<int:service_id>/delete")
def service_delete(service_id):
    service = db.get_or_404(Service, service_id)
    if service.tickets:
        flash(f'"{service.name}" has tickets, so it cannot be deleted. Turn it off instead.', "danger")
        return redirect(url_for("services_list"))

    service_name = service.name
    db.session.delete(service)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash(f'"{service_name}" has tickets, so it cannot be deleted. Turn it off instead.', "danger")
    else:
        flash(f'Service "{service_name}" deleted.', "warning")
    return redirect(url_for("services_list"))


@app.post("/staff/tickets/<int:ticket_id>/<action>")
def staff_action(ticket_id, action):
    new_status = {"serve": "completed", "no-show": "no_show"}.get(action)
    if new_status is None:
        abort(404)

    ticket_data = db.get_or_404(Ticket, ticket_id)
    service_id = request.form.get("service_id", type=int)
    status_filter = request.form.get("status", "active")
    redirect_args = {}
    if service_id is not None:
        redirect_args["service_id"] = service_id
    if status_filter in {"all", *TICKET_STATUSES} and status_filter != "active":
        redirect_args["status"] = status_filter

    if new_status == "no_show" and ticket_data.status != "called":
        flash("Only called tickets can be marked as didn't arrive.", "warning")
        return redirect(url_for("staff_dashboard", **redirect_args))

    ticket_data.status = new_status
    if new_status == "called":
        ticket_data.called_at = func.now()
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Failed to update ticket %s status.", ticket_id)
        flash("The ticket status could not be updated. Please try again.", "danger")
        return redirect(url_for("staff_dashboard", **redirect_args))

    flash(f"Ticket {ticket_data.ticket_code} marked {new_status.replace('_', ' ')}.", "info")
    return redirect(url_for("staff_dashboard", **redirect_args))

# --------END------------


@app.post("/staff/call-next")
def call_next():
    service_id = request.form.get("service_id", type=int)
    status_filter = request.form.get("status", "active")
    redirect_args = {}
    if service_id is not None:
        redirect_args["service_id"] = service_id
    if status_filter in {"all", *TICKET_STATUSES} and status_filter != "active":
        redirect_args["status"] = status_filter

    if service_id is not None:
        db.get_or_404(Service, service_id)
    try:
        ticket_data = call_next_ticket()
    except SQLAlchemyError:
        app.logger.exception("Failed to call the next ticket in the shared queue.")
        flash("The next ticket could not be called. Please try again.", "danger")
        return redirect(url_for("staff_dashboard", **redirect_args))

    if ticket_data is None:
        flash("There are no waiting tickets.", "info")
    else:
        flash(f"Ticket #{ticket_data.id} called.", "info")
    return redirect(url_for("staff_dashboard", **redirect_args))


@app.post("/staff/tickets/<int:ticket_id>/delete")
def delete_ticket(ticket_id):
    ticket_data = db.get_or_404(Ticket, ticket_id)
    ticket_code = ticket_data.ticket_code
    service_id = request.form.get("service_id", type=int)
    status_filter = request.form.get("status", "active")
    redirect_args = {}
    if service_id is not None:
        redirect_args["service_id"] = service_id
    if status_filter in {"all", *TICKET_STATUSES} and status_filter != "active":
        redirect_args["status"] = status_filter

    db.session.delete(ticket_data)
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Failed to delete ticket %s.", ticket_id)
        flash("The ticket could not be deleted. Please try again.", "danger")
        return redirect(url_for("staff_dashboard", **redirect_args))

    flash(f"Ticket {ticket_code} was deleted.", "info")
    return redirect(url_for("staff_dashboard", **redirect_args))
