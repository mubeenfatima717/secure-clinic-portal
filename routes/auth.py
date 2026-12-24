from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from database import query, execute
from security.crypto import hash_password, check_password
from security.lockout import is_locked, record_failure, reset_failures
from security.audit import log_event
from security.access import login_required

auth_bp = Blueprint("auth", __name__)

# register a new patient account
@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not name or not email or not password:
            flash("All fields are required.")
            return render_template("register.html")

        if len(password) < 8:
            flash("Password must be at least 8 characters.")
            return render_template("register.html")

        # bcrypt only accepts 72 bytes, and some characters take more than one byte
        if len(password.encode("utf-8")) > 72:
            flash("Password is too long. The limit is 72 bytes (72 plain English characters).")
            return render_template("register.html")

        existing = query("SELECT id FROM users WHERE email = ?", (email,), one=True)
        if existing:
            flash("Email is already registered.")
            return render_template("register.html")

        password_hash = hash_password(password)
        execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
            (name, email, password_hash, "patient"),
        )
        flash("Account created. You can log in now.", "success")
        return redirect(url_for("auth.login"))

    return render_template("register.html")

# log in a patient or doctor
@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = query("SELECT * FROM users WHERE email = ?", (email,), one=True)

        # a locked account refuses every login, even with the right password
        if is_locked(email):
            log_event(user["id"], "login_while_locked", user["id"], request.remote_addr)
            flash("Account is temporarily locked. Try again later.")
            return render_template("login.html")

        # no such account, so save the email that was tried
        if user is None:
            log_event(None, "login_failed", None, request.remote_addr, email)
            flash("Invalid email or password.")
            return render_template("login.html")

        if not check_password(password, user["password_hash"]):
            locked_now = record_failure(email)
            log_event(user["id"], "login_failed", user["id"], request.remote_addr)
            if locked_now:
                log_event(user["id"], "account_locked", user["id"], request.remote_addr)
            flash("Invalid email or password.")
            return render_template("login.html")

        reset_failures(email)
        session.clear()
        session["user_id"] = user["id"]
        session["role"] = user["role"]
        session["name"] = user["name"]

        if user["role"] == "doctor":
            return redirect("/schedule")
        return redirect("/slots")

    return render_template("login.html")

# log out the current user
@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("auth.login"))