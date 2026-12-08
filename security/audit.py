from datetime import datetime
from database import execute

# record an event in the audit_log table
def log_event(user_id, action, target_id, ip):
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    execute(
        "INSERT INTO audit_log (user_id, action, target_id, ip, time) VALUES (?, ?, ?, ?, ?)",
        (user_id, action, target_id, ip, now_str),
    )