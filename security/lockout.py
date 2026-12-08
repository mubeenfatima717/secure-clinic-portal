# temporary version never locks accounts
def is_locked(email):
    return False

# temporary version does nothing
def record_failure(email):
    pass

# temporary version does nothing
def reset_failures(email):
    pass

# temporary version does not add rate limits
def setup_rate_limits(app):
    return None