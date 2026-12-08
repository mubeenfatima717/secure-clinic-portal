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
        execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
            ("Patient One", "patient1@clinic.com", hash_password("password123"), "patient"),
        )
        execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
            ("Patient Two", "patient2@clinic.com", hash_password("password123"), "patient"),
        )

        # add 12 future slots (6 for each doctor)
        now = datetime.now()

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