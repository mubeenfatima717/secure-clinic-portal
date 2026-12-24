from datetime import datetime, timedelta
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
import config
from database import query, execute

# return True while the account lock time is still in the future
def is_locked(email):
    if not config.LOCKOUT:
        return False

    user = query(
        "SELECT locked_until FROM users WHERE email = ?",
        (email,),
        one=True,
    )
    if user is None or user["locked_until"] is None:
        return False

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if user["locked_until"] > now_str:
        return True

    return False

# increase failed attempts and lock for 15 minutes at 5 failures
# return True only when this failure locked the account
def record_failure(email):
    if not config.LOCKOUT:
        return False

    user = query(
        "SELECT id, failed_attempts FROM users WHERE email = ?",
        (email,),
        one=True,
    )
    if user is None:
        return False

    attempts = user["failed_attempts"] + 1
    if attempts >= 5:
        locked_until = (datetime.now() + timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M:%S")
        execute(
            "UPDATE users SET failed_attempts = 0, locked_until = ? WHERE id = ?",
            (locked_until, user["id"]),
        )
        return True

    execute(
        "UPDATE users SET failed_attempts = ? WHERE id = ?",
        (attempts, user["id"]),
    )
    return False

# clear failed attempts and lock time after a successful login
def reset_failures(email):
    if not config.LOCKOUT:
        return

    execute(
        "UPDATE users SET failed_attempts = 0, locked_until = NULL WHERE email = ?",
        (email,),
    )

# set up ip rate limiting for login and booking post routes
def setup_rate_limits(app):
    if not config.LOCKOUT:
        return None

    limiter = Limiter(
        key_func=get_remote_address,
        app=app,
        storage_uri="memory://",
    )

    if "auth.login" in app.view_functions:
        limited_login = limiter.limit("10 per minute", methods=["POST"])(app.view_functions["auth.login"])
        app.view_functions["auth.login"] = limited_login

    if "patient.book" in app.view_functions:
        limited_book = limiter.limit("10 per minute", methods=["POST"])(app.view_functions["patient.book"])
        app.view_functions["patient.book"] = limited_book

    return limiter