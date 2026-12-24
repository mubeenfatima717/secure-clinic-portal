import hashlib
import hmac
import json
from datetime import datetime
import config
from database import execute, get_db, query

_GENESIS_HASH = "GENESIS"


def _audit_key():
    secret = config.SECRET_KEY or "dev-audit-fallback-key"
    return secret.encode("utf-8")


def _compute_entry_hash(prev_hash, user_id, action, target_id, ip, time_str, email):
    # json keeps the fields apart, so typed text like "a|b" cannot pass as two fields
    payload = json.dumps([prev_hash, user_id, action, target_id, ip, time_str, email])
    return hmac.new(_audit_key(), payload.encode("utf-8"), hashlib.sha256).hexdigest()


# record an event in the audit_log table with an HMAC-SHA256 hash chain
# email is only used for failed logins on accounts that do not exist
# never pass a password or note text to this function
def log_event(user_id, action, target_id, ip, email=None):
    if email is not None:
        email = email[:100]
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    # lock the database first, so two requests cannot both link to the same last row
    # execute() below commits, which releases the lock
    get_db().execute("BEGIN IMMEDIATE")
    last = query(
        "SELECT entry_hash FROM audit_log ORDER BY id DESC LIMIT 1",
        one=True,
    )
    prev_hash = last["entry_hash"] if (last and last["entry_hash"]) else _GENESIS_HASH
    entry_hash = _compute_entry_hash(prev_hash, user_id, action, target_id, ip, now_str, email)
    execute(
        "INSERT INTO audit_log (user_id, action, target_id, ip, time, email, prev_hash, entry_hash) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (user_id, action, target_id, ip, now_str, email, prev_hash, entry_hash),
    )


# verify the integrity of the entire audit_log hash chain
def verify_audit_chain():
    rows = query(
        "SELECT id, user_id, action, target_id, ip, time, email, prev_hash, entry_hash "
        "FROM audit_log ORDER BY id ASC"
    )
    expected_prev = _GENESIS_HASH
    for row in rows:
        if row["prev_hash"] != expected_prev:
            return False, row["id"]
        expected_hash = _compute_entry_hash(
            row["prev_hash"],
            row["user_id"],
            row["action"],
            row["target_id"],
            row["ip"],
            row["time"],
            row["email"],
        )
        if not hmac.compare_digest(row["entry_hash"] or "", expected_hash):
            return False, row["id"]
        expected_prev = row["entry_hash"]
    return True, None
