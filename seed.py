from datetime import datetime, timedelta
from flask import Flask
import config
from database import init_db, execute, query, close_db
from security.crypto import hash_password, encrypt_note

# small flask app so database functions have an app context
app = Flask(__name__)
app.config.from_object(config)

# throwaway passwords for the demo accounts, never used anywhere else
DOCTOR_PASSWORD = "Demo-Doctor-353"
PATIENT_PASSWORD = "Demo-Patient-353"

def seed():
    if not config.SECRET_KEY or not config.FERNET_KEY:
        print("SECRET_KEY or FERNET_KEY is missing. Create the .env file first (see README.md).")
        return

    with app.app_context():
        init_db()

        # stop if the demo accounts are already there
        if query("SELECT id FROM users LIMIT 1", one=True):
            print("Database is already seeded, nothing was changed.")
            print("To start again, delete " + config.DATABASE + " and run seed.py once more.")
            return

        # add 2 doctors
        doc1_id = execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
            ("Dr. Ali", "ali@clinic.com", hash_password(DOCTOR_PASSWORD), "doctor"),
        )
        doc2_id = execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
            ("Dr. Sara", "sara@clinic.com", hash_password(DOCTOR_PASSWORD), "doctor"),
        )

        # add 2 patients
        pat1_id = execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
            ("Patient One", "patient1@clinic.com", hash_password(PATIENT_PASSWORD), "patient"),
        )
        pat2_id = execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
            ("Patient Two", "patient2@clinic.com", hash_password(PATIENT_PASSWORD), "patient"),
        )

        now = datetime.now()

        # add 3 past slots and 1 booked appointment on each for note, status, and idor demos
        past_1_dt = (now - timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
        past_2_dt = (now - timedelta(hours=3)).replace(minute=0, second=0, microsecond=0)
        past_3_dt = (now - timedelta(days=1)).replace(hour=14, minute=0, second=0, microsecond=0)

        past_slot_1 = execute(
            "INSERT INTO slots (doctor_id, start_time) VALUES (?, ?)",
            (doc1_id, past_1_dt.strftime("%Y-%m-%d %H:%M:%S")),
        )
        past_slot_2 = execute(
            "INSERT INTO slots (doctor_id, start_time) VALUES (?, ?)",
            (doc1_id, past_2_dt.strftime("%Y-%m-%d %H:%M:%S")),
        )
        past_slot_3 = execute(
            "INSERT INTO slots (doctor_id, start_time) VALUES (?, ?)",
            (doc2_id, past_3_dt.strftime("%Y-%m-%d %H:%M:%S")),
        )

        booked_1 = (past_1_dt - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
        booked_2 = (past_2_dt - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
        booked_3 = (past_3_dt - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")

        appt_1 = execute(
            "INSERT INTO appointments (slot_id, patient_id, status, booked_at) VALUES (?, ?, 'booked', ?)",
            (past_slot_1, pat1_id, booked_1),
        )
        execute(
            "INSERT INTO appointments (slot_id, patient_id, status, booked_at) VALUES (?, ?, 'booked', ?)",
            (past_slot_2, pat2_id, booked_2),
        )
        execute(
            "INSERT INTO appointments (slot_id, patient_id, status, booked_at) VALUES (?, ?, 'booked', ?)",
            (past_slot_3, pat1_id, booked_3),
        )

        # add one note, so patient one and dr. ali can open a note straight away
        execute(
            "INSERT INTO notes (appointment_id, content, updated_at) VALUES (?, ?, ?)",
            (
                appt_1,
                encrypt_note(
                    "Mild seasonal flu. Rest and plenty of water for five days. Come back if the fever returns.",
                    appointment_id=appt_1,
                    patient_id=pat1_id,
                    doctor_id=doc1_id,
                ),
                (past_1_dt + timedelta(minutes=20)).strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )

        # add 62 future slots (31 for each doctor), about 30 days ahead
        soon_1 = (now + timedelta(hours=6)).replace(minute=0, second=0).strftime("%Y-%m-%d %H:%M:%S")
        soon_2 = (now + timedelta(hours=8)).replace(minute=0, second=0).strftime("%Y-%m-%d %H:%M:%S")
        execute("INSERT INTO slots (doctor_id, start_time) VALUES (?, ?)", (doc1_id, soon_1))
        execute("INSERT INTO slots (doctor_id, start_time) VALUES (?, ?)", (doc2_id, soon_2))

        for day in range(1, 31):
            slot_1_dt = (now + timedelta(days=day)).replace(hour=10, minute=0, second=0, microsecond=0)
            slot_2_dt = (now + timedelta(days=day)).replace(hour=14, minute=0, second=0, microsecond=0)

            slot_1_str = slot_1_dt.strftime("%Y-%m-%d %H:%M:%S")
            slot_2_str = slot_2_dt.strftime("%Y-%m-%d %H:%M:%S")

            execute("INSERT INTO slots (doctor_id, start_time) VALUES (?, ?)", (doc1_id, slot_1_str))
            execute("INSERT INTO slots (doctor_id, start_time) VALUES (?, ?)", (doc2_id, slot_2_str))

        close_db()
        print("Database seeded.")

if __name__ == "__main__":
    seed()