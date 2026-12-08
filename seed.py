from datetime import datetime, timedelta
from flask import Flask
import config
from database import init_db, execute, close_db
from security.crypto import hash_password

# small flask app so database functions have an app context
app = Flask(__name__)
app.config.from_object(config)

def seed():
    with app.app_context():
        init_db()

        # add 2 doctors
        doc1_id = execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
            ("Dr. Ali", "ali@clinic.com", hash_password("password123"), "doctor"),
        )
        doc2_id = execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
            ("Dr. Sara", "sara@clinic.com", hash_password("password123"), "doctor"),
        )

        # add 2 patients
        pat1_id = execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
            ("Patient One", "patient1@clinic.com", hash_password("password123"), "patient"),
        )
        pat2_id = execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
            ("Patient Two", "patient2@clinic.com", hash_password("password123"), "patient"),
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

        execute(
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

        # add 12 future slots (6 for each doctor)
        soon_1 = (now + timedelta(hours=6)).strftime("%Y-%m-%d %H:%M:%S")
        soon_2 = (now + timedelta(hours=8)).strftime("%Y-%m-%d %H:%M:%S")
        execute("INSERT INTO slots (doctor_id, start_time) VALUES (?, ?)", (doc1_id, soon_1))
        execute("INSERT INTO slots (doctor_id, start_time) VALUES (?, ?)", (doc2_id, soon_2))

        for day in range(1, 6):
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