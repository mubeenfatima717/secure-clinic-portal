from functools import wraps
from flask import session, redirect, url_for, request, abort
import config
from database import query
from security.audit import log_event

# always require the user to be logged in
def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("auth.login"))
        return f(*args, **kwargs)
    return wrapper

# require a specific role unless ACCESS_CONTROL is off
def role_required(role):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            if config.ACCESS_CONTROL:
                if session.get("role") != role:
                    target_id = kwargs.get("appointment_id")
                    log_event(session.get("user_id"), "access_denied", target_id, request.remote_addr)
                    abort(403)
            return f(*args, **kwargs)
        return wrapper
    return decorator

# check if user is the appointment's patient or assigned doctor
def owns_appointment(user_id, appointment_id):
    if not config.ACCESS_CONTROL:
        return True

    row = query(
        "SELECT appointments.patient_id, slots.doctor_id "
        "FROM appointments "
        "JOIN slots ON appointments.slot_id = slots.id "
        "WHERE appointments.id = ?",
        (appointment_id,),
        one=True,
    )
    if row is None:
        return False

    if row["patient_id"] == user_id or row["doctor_id"] == user_id:
        return True

    return False