import sqlite3
from datetime import datetime
from flask import Blueprint, render_template, redirect, url_for, flash, session, request, abort
from database import query, execute
from security.access import login_required, role_required, owns_appointment
from security.anti_hoarding import can_book
from security.audit import log_event
from security.crypto import decrypt_note

patient_bp = Blueprint("patient", __name__)

# show future slots that do not have an active appointment
@patient_bp.route("/slots")
@login_required
@role_required("patient")
def slots():
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    free_slots = query(
        "SELECT slots.id, slots.start_time, users.name AS doctor_name "
        "FROM slots "
        "JOIN users ON slots.doctor_id = users.id "
        "WHERE slots.start_time > ? "
        "AND slots.id NOT IN (SELECT slot_id FROM appointments WHERE status != 'cancelled') "
        "ORDER BY slots.start_time ASC",
        (now_str,),
    )
    return render_template("slots.html", slots=free_slots)

# book an available future slot
@patient_bp.route("/book/<int:slot_id>", methods=["POST"])
@login_required
@role_required("patient")
def book(slot_id):
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    slot = query("SELECT * FROM slots WHERE id = ?", (slot_id,), one=True)

    if slot is None or slot["start_time"] <= now_str:
        flash("Slot is not available.")
        return redirect(url_for("patient.slots"))

    taken = query(
        "SELECT id FROM appointments WHERE slot_id = ? AND status != 'cancelled'",
        (slot_id,),
        one=True,
    )
    if taken:
        flash("Slot already taken.")
        return redirect(url_for("patient.slots"))

    patient_id = session["user_id"]
    allowed, reason = can_book(patient_id)
    if not allowed:
        flash(reason)
        return redirect(url_for("patient.slots"))

    try:
        execute(
            "INSERT INTO appointments (slot_id, patient_id, status, booked_at) VALUES (?, ?, 'booked', ?)",
            (slot_id, patient_id, now_str),
        )
        flash("Appointment booked.", "success")
    except sqlite3.IntegrityError:
        flash("Slot already taken.")
        return redirect(url_for("patient.slots"))

    return redirect(url_for("patient.appointments"))

# show the logged-in patient's appointments
@patient_bp.route("/appointments")
@login_required
@role_required("patient")
def appointments():
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    patient_id = session["user_id"]
    my_appointments = query(
        "SELECT appointments.id, appointments.status, appointments.booked_at, appointments.cancelled_at, "
        "slots.start_time, users.name AS doctor_name "
        "FROM appointments "
        "JOIN slots ON appointments.slot_id = slots.id "
        "JOIN users ON slots.doctor_id = users.id "
        "WHERE appointments.patient_id = ? "
        "ORDER BY slots.start_time DESC",
        (patient_id,),
    )
    return render_template("appointments.html", appointments=my_appointments, now=now_str)

# cancel a future booked appointment owned by this patient
@patient_bp.route("/cancel/<int:appointment_id>", methods=["POST"])
@login_required
@role_required("patient")
def cancel(appointment_id):
    user_id = session["user_id"]
    if not owns_appointment(user_id, appointment_id):
        log_event(user_id, "access_denied", appointment_id, request.remote_addr)
        abort(403)

    appt = query(
        "SELECT appointments.id, appointments.status, slots.start_time "
        "FROM appointments "
        "JOIN slots ON appointments.slot_id = slots.id "
        "WHERE appointments.id = ?",
        (appointment_id,),
        one=True,
    )
    if appt is None:
        flash("Appointment not found.")
        return redirect(url_for("patient.appointments"))

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if appt["status"] != "booked" or appt["start_time"] <= now_str:
        flash("Only future booked appointments can be cancelled.")
        return redirect(url_for("patient.appointments"))

    execute(
        "UPDATE appointments SET status = 'cancelled', cancelled_at = ? WHERE id = ?",
        (now_str, appointment_id),
    )
    flash("Appointment cancelled.", "success")
    return redirect(url_for("patient.appointments"))


# view the note for an appointment (patient or assigned doctor)
@patient_bp.route("/notes/<int:appointment_id>")
@login_required
def view_note(appointment_id):
    user_id = session["user_id"]
    if not owns_appointment(user_id, appointment_id):
        log_event(user_id, "access_denied", appointment_id, request.remote_addr)
        abort(403)

    appt = query(
        "SELECT appointments.id, appointments.status, appointments.patient_id, "
        "slots.doctor_id, slots.start_time, "
        "patients.name AS patient_name, doctors.name AS doctor_name "
        "FROM appointments "
        "JOIN slots ON appointments.slot_id = slots.id "
        "JOIN users AS patients ON appointments.patient_id = patients.id "
        "JOIN users AS doctors ON slots.doctor_id = doctors.id "
        "WHERE appointments.id = ?",
        (appointment_id,),
        one=True,
    )
    if appt is None:
        flash("Appointment not found.")
        if session.get("role") == "doctor":
            return redirect(url_for("doctor.schedule"))
        return redirect(url_for("patient.appointments"))

    note = query(
        "SELECT * FROM notes WHERE appointment_id = ?",
        (appointment_id,),
        one=True,
    )

    content = ""
    updated_at = ""
    if note:
        content = decrypt_note(
            note["content"],
            appointment_id=appointment_id,
            patient_id=appt["patient_id"],
            doctor_id=appt["doctor_id"],
        )
        updated_at = note["updated_at"]
        log_event(user_id, "note_viewed", appointment_id, request.remote_addr)

    return render_template(
        "note_view.html",
        appointment=appt,
        note=note,
        content=content,
        updated_at=updated_at,
    )