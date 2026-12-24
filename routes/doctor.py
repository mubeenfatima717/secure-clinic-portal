from datetime import datetime
from flask import Blueprint, render_template, redirect, url_for, flash, session, request, abort
from database import query, execute
from security.access import login_required, role_required, owns_appointment
from security.crypto import encrypt_note, decrypt_note
from security.audit import log_event

doctor_bp = Blueprint("doctor", __name__)

# show all appointments for the logged-in doctor
@doctor_bp.route("/schedule")
@login_required
@role_required("doctor")
def schedule():
    doctor_id = session["user_id"]
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    appts = query(
        "SELECT appointments.id, appointments.status, appointments.booked_at, "
        "slots.start_time, users.name AS patient_name "
        "FROM appointments "
        "JOIN slots ON appointments.slot_id = slots.id "
        "JOIN users ON appointments.patient_id = users.id "
        "WHERE slots.doctor_id = ? "
        "ORDER BY slots.start_time ASC",
        (doctor_id,),
    )
    return render_template("schedule.html", appointments=appts, now=now_str)

# write or edit a medical note for an appointment
@doctor_bp.route("/note/<int:appointment_id>/edit", methods=["GET", "POST"])
@login_required
@role_required("doctor")
def write_note(appointment_id):
    user_id = session["user_id"]
    if not owns_appointment(user_id, appointment_id):
        log_event(user_id, "access_denied", appointment_id, request.remote_addr)
        abort(403)

    appt = query(
        "SELECT appointments.id, appointments.status, appointments.patient_id, "
        "slots.doctor_id, slots.start_time, users.name AS patient_name "
        "FROM appointments "
        "JOIN slots ON appointments.slot_id = slots.id "
        "JOIN users ON appointments.patient_id = users.id "
        "WHERE appointments.id = ?",
        (appointment_id,),
        one=True,
    )
    if appt is None:
        flash("Appointment not found.")
        return redirect(url_for("doctor.schedule"))

    if appt["status"] == "cancelled":
        flash("Cannot write a note for a cancelled appointment.")
        return redirect(url_for("doctor.schedule"))

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if appt["start_time"] > now_str:
        flash("Appointment hasn't started yet")
        return redirect(url_for("doctor.schedule"))

    existing_note = query(
        "SELECT * FROM notes WHERE appointment_id = ?",
        (appointment_id,),
        one=True,
    )

    if request.method == "POST":
        content = request.form.get("content", "").strip()
        if not content:
            flash("Note content cannot be empty.")
            return render_template("note_form.html", appointment=appt, content="")

        encrypted = encrypt_note(
            content,
            appointment_id=appointment_id,
            patient_id=appt["patient_id"],
            doctor_id=appt["doctor_id"],
        )
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        if existing_note:
            execute(
                "UPDATE notes SET content = ?, updated_at = ? WHERE appointment_id = ?",
                (encrypted, now_str, appointment_id),
            )
        else:
            execute(
                "INSERT INTO notes (appointment_id, content, updated_at) VALUES (?, ?, ?)",
                (appointment_id, encrypted, now_str),
            )

        log_event(user_id, "note_saved", appointment_id, request.remote_addr)
        flash("Note saved.", "success")
        return redirect(url_for("doctor.schedule"))

    plain_content = ""
    if existing_note:
        plain_content = decrypt_note(
            existing_note["content"],
            appointment_id=appointment_id,
            patient_id=appt["patient_id"],
            doctor_id=appt["doctor_id"],
        )

    return render_template("note_form.html", appointment=appt, content=plain_content)

# mark a booked appointment as completed or no_show
@doctor_bp.route("/appointment/<int:appointment_id>/status", methods=["POST"])
@login_required
@role_required("doctor")
def mark_status(appointment_id):
    user_id = session["user_id"]
    if not owns_appointment(user_id, appointment_id):
        log_event(user_id, "access_denied", appointment_id, request.remote_addr)
        abort(403)

    new_status = request.form.get("status", "")
    if new_status != "completed" and new_status != "no_show":
        flash("Invalid status.")
        return redirect(url_for("doctor.schedule"))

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
        return redirect(url_for("doctor.schedule"))

    if appt["status"] != "booked":
        flash("Only booked appointments can be updated.")
        return redirect(url_for("doctor.schedule"))

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if appt["start_time"] > now_str:
        flash("Appointment hasn't started yet")
        return redirect(url_for("doctor.schedule"))

    execute(
        "UPDATE appointments SET status = ? WHERE id = ?",
        (new_status, appointment_id),
    )
    flash("Appointment status updated.", "success")
    return redirect(url_for("doctor.schedule"))