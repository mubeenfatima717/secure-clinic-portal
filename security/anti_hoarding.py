from datetime import datetime, timedelta
import config
from database import query

# calculate the patient's anti-hoarding score over the last 30 days
def get_score(patient_id):
    now = datetime.now()
    cutoff = now - timedelta(days=30)
    cutoff_str = cutoff.strftime("%Y-%m-%d %H:%M:%S")
    score = 0

    # count early cancels (+1) and late cancels (+2) in the last 30 days
    cancels = query(
        "SELECT appointments.cancelled_at, slots.start_time "
        "FROM appointments "
        "JOIN slots ON appointments.slot_id = slots.id "
        "WHERE appointments.patient_id = ? "
        "AND appointments.status = 'cancelled' "
        "AND appointments.cancelled_at >= ?",
        (patient_id, cutoff_str),
    )
    for row in cancels:
        cancel_dt = datetime.strptime(row["cancelled_at"], "%Y-%m-%d %H:%M:%S")
        slot_dt = datetime.strptime(row["start_time"], "%Y-%m-%d %H:%M:%S")
        seconds_before = (slot_dt - cancel_dt).total_seconds()
        if seconds_before < 24 * 3600:
            score = score + 2
        else:
            score = score + 1

    # count no-shows (+3) in the last 30 days
    no_shows = query(
        "SELECT COUNT(*) AS cnt "
        "FROM appointments "
        "JOIN slots ON appointments.slot_id = slots.id "
        "WHERE appointments.patient_id = ? "
        "AND appointments.status = 'no_show' "
        "AND slots.start_time >= ?",
        (patient_id, cutoff_str),
        one=True,
    )
    score = score + (no_shows["cnt"] * 3)

    # count rapid bookings (+2 for each booking within 60 seconds of the previous one)
    bookings = query(
        "SELECT booked_at "
        "FROM appointments "
        "WHERE patient_id = ? "
        "AND booked_at >= ? "
        "ORDER BY booked_at ASC, id ASC",
        (patient_id, cutoff_str),
    )
    prev_dt = None
    for row in bookings:
        booked_dt = datetime.strptime(row["booked_at"], "%Y-%m-%d %H:%M:%S")
        if prev_dt is not None:
            gap_seconds = (booked_dt - prev_dt).total_seconds()
            if gap_seconds <= 60:
                score = score + 2
        prev_dt = booked_dt

    return score

# check if the patient is allowed to book another slot right now
def can_book(patient_id):
    if not config.ANTI_HOARDING:
        return True, ""

    now = datetime.now()
    now_str = now.strftime("%Y-%m-%d %H:%M:%S")
    score = get_score(patient_id)

    # check the most recent booking time
    last_booking = query(
        "SELECT booked_at "
        "FROM appointments "
        "WHERE patient_id = ? "
        "ORDER BY booked_at DESC, id DESC "
        "LIMIT 1",
        (patient_id,),
        one=True,
    )

    last_dt = None
    if last_booking is not None:
        last_dt = datetime.strptime(last_booking["booked_at"], "%Y-%m-%d %H:%M:%S")
        seconds_since_last = (now - last_dt).total_seconds()
        if seconds_since_last < 60:
            score = score + 2

    # determine max active bookings allowed by score
    if score <= 3:
        max_active = 3
    elif score <= 7:
        max_active = 2
    else:
        max_active = 1

    # at score 8+, require 24 hours between bookings
    if score >= 8 and last_dt is not None:
        hours_since_last = (now - last_dt).total_seconds() / 3600
        if hours_since_last < 24:
            return False, "Booking limit reached. You must wait 24 hours between bookings."

    # count active future booked appointments
    active_row = query(
        "SELECT COUNT(*) AS cnt "
        "FROM appointments "
        "JOIN slots ON appointments.slot_id = slots.id "
        "WHERE appointments.patient_id = ? "
        "AND appointments.status = 'booked' "
        "AND slots.start_time > ?",
        (patient_id, now_str),
        one=True,
    )
    active_count = active_row["cnt"]

    if active_count >= max_active:
        return False, "You have reached your active booking limit (" + str(max_active) + ")."

    return True, ""