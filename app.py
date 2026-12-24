from datetime import datetime
from flask import Flask, session, request, redirect, url_for, render_template
from flask_wtf.csrf import CSRFProtect
from werkzeug.middleware.proxy_fix import ProxyFix
import config
from database import close_db
from routes.auth import auth_bp
from routes.patient import patient_bp
from routes.doctor import doctor_bp
from security.lockout import setup_rate_limits

# create the flask app and load settings
app = Flask(__name__)
app.config.from_object(config)

# the live host puts a proxy in front, so read the visitor ip from the header it adds
# never do this without a proxy: anyone could fake the header and dodge the rate limit
if config.PRODUCTION:
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1)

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

# tell the browser not to keep logged-in pages, so Back after logout shows nothing
@app.after_request
def no_store(response):
    if session.get("user_id") and request.endpoint != "static":
        response.headers["Cache-Control"] = "no-store"
    return response

# show a stored time like 25 Dec 2026, 10:00 AM
@app.template_filter("nice_time")
def nice_time(value):
    return datetime.strptime(value, "%Y-%m-%d %H:%M:%S").strftime("%d %b %Y, %I:%M %p")

# show our own page when access control blocks a request
@app.errorhandler(403)
def forbidden(error):
    return render_template("403.html"), 403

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