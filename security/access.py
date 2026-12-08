from functools import wraps
from flask import session, redirect, url_for

# block access and send to login if user is not logged in
def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("auth.login"))
        return f(*args, **kwargs)
    return wrapper

# temporary version lets everyone through
def role_required(role):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            return f(*args, **kwargs)
        return wrapper
    return decorator

# temporary version always returns True
def owns_appointment(user_id, appointment_id):
    return True