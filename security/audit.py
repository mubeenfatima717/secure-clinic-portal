from datetime import datetime
from database import execute

# record an event in the audit_log table
# email is only used for failed logins on accounts that do not exist
# never pass a password or note text to this function
def log_event(user_id, action, target_id, ip, email=None):
    if email is not None:
        email = email[:100]
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    execute(
        "INSERT INTO audit_log (user_id, action, target_id, ip, time, email) VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, action, target_id, ip, now_str, email),
    )