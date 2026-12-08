from flask import Flask, session, redirect, url_for
from flask_wtf.csrf import CSRFProtect
import config
from database import close_db
from routes.auth import auth_bp
from routes.patient import patient_bp
from routes.doctor import doctor_bp
from security.lockout import setup_rate_limits

# create the flask app and load settings
app = Flask(__name__)
app.config.from_object(config)

# turn on csrf protection for all post forms
csrf = CSRFProtect(app)

# close database connection after each request
app.teardown_appcontext(close_db)

# register all blueprints
app.register_blueprint(auth_bp)
app.register_blueprint(patient_bp)
app.register_blueprint(doctor_bp)

# apply rate limits after blueprints are registered
limiter = setup_rate_limits(app)

# redirect home page by user role or to login
@app.route("/")
def index():
    role = session.get("role")
    if role == "doctor":
        return redirect("/schedule")
    if role == "patient":
        return redirect("/slots")
    return redirect(url_for("auth.login"))

if __name__ == "__main__":
    app.run(debug=True)