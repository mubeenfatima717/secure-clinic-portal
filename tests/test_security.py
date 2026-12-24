import base64
import os
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from cryptography.exceptions import InvalidTag
from cryptography.fernet import Fernet

import config

# Ensure keys exist before importing app
config.SECRET_KEY = config.SECRET_KEY or "test-secret-key-for-clinic-portal"
config.FERNET_KEY = config.FERNET_KEY or Fernet.generate_key().decode("utf-8")

import app as app_module
from database import execute, get_db, init_db, query
from security.audit import log_event, verify_audit_chain
from security.crypto import check_password, decrypt_note, encrypt_note, hash_password


class SecurityTestCase(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "test_clinic.db")

        config.ACCESS_CONTROL = True
        config.ENCRYPTION = True
        config.LOCKOUT = True
        config.ANTI_HOARDING = True
        config.DATABASE = self.db_path

        app_module.app.config.update(
            TESTING=True,
            DATABASE=self.db_path,
            WTF_CSRF_ENABLED=False,
        )
        if app_module.limiter is not None:
            app_module.limiter.reset()

        self.client = app_module.app.test_client()

        with app_module.app.app_context():
            init_db()
            self._seed_test_data()

    def tearDown(self):
        config.ACCESS_CONTROL = True
        config.ENCRYPTION = True
        config.LOCKOUT = True
        config.ANTI_HOARDING = True
        self.tmpdir.cleanup()

    def _seed_test_data(self):
        pw = hash_password("SecurePass123!")
        self.doc1_id = execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
            ("Dr. Ali", "ali@clinic.test", pw, "doctor"),
        )
        self.doc2_id = execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
            ("Dr. Sara", "sara@clinic.test", pw, "doctor"),
        )
        self.pat1_id = execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
            ("Patient One", "p1@clinic.test", pw, "patient"),
        )
        self.pat2_id = execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
            ("Patient Two", "p2@clinic.test", pw, "patient"),
        )

        now = datetime.now()
        past_time = (now - timedelta(hours=2)).strftime("%Y-%m-%d %H:%M:%S")
        self.future_times = [
            (now + timedelta(days=i + 1)).strftime("%Y-%m-%d %H:%M:%S")
            for i in range(5)
        ]

        self.past_slot_id = execute(
            "INSERT INTO slots (doctor_id, start_time) VALUES (?, ?)",
            (self.doc1_id, past_time),
        )
        self.past_slot_doc2_id = execute(
            "INSERT INTO slots (doctor_id, start_time) VALUES (?, ?)",
            (self.doc2_id, past_time),
        )
        self.future_slot_ids = [
            execute(
                "INSERT INTO slots (doctor_id, start_time) VALUES (?, ?)",
                (self.doc1_id, t),
            )
            for t in self.future_times
        ]

        self.appt1_id = execute(
            "INSERT INTO appointments (slot_id, patient_id, status, booked_at) VALUES (?, ?, 'booked', ?)",
            (self.past_slot_id, self.pat1_id, past_time),
        )
        self.appt2_id = execute(
            "INSERT INTO appointments (slot_id, patient_id, status, booked_at) VALUES (?, ?, 'booked', ?)",
            (self.past_slot_doc2_id, self.pat2_id, past_time),
        )

    def _login(self, email, password="SecurePass123!"):
        return self.client.post(
            "/login",
            data={"email": email, "password": password},
            follow_redirects=False,
        )

    # ------------------------------------------------------------------
    # 1. Authentication, Registration & Lockout (OWASP A07:2025)
    # ------------------------------------------------------------------
    def test_register_forces_patient_role_and_validates_password(self):
        # Short password rejected
        resp = self.client.post(
            "/register",
            data={"name": "Bad", "email": "short@clinic.test", "password": "123"},
        )
        self.assertEqual(resp.status_code, 200)
        with app_module.app.app_context():
            self.assertIsNone(
                query("SELECT id FROM users WHERE email = ?", ("short@clinic.test",), one=True)
            )

        # Role tampering in form is ignored; account is created as patient
        resp = self.client.post(
            "/register",
            data={
                "name": "Attacker",
                "email": "new@clinic.test",
                "password": "StrongPassword1!",
                "role": "doctor",
            },
            follow_redirects=False,
        )
        self.assertEqual(resp.status_code, 302)
        with app_module.app.app_context():
            user = query("SELECT role, password_hash FROM users WHERE email = ?", ("new@clinic.test",), one=True)
            self.assertEqual(user["role"], "patient")
            self.assertTrue(user["password_hash"].startswith("$2"))

    def test_account_lockout_after_five_failures(self):
        for _ in range(5):
            self._login("p1@clinic.test", "WrongPassword!")

        # 6th attempt must be blocked even with the correct password
        resp = self._login("p1@clinic.test", "SecurePass123!")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"temporarily locked", resp.data)

    def test_rate_limit_blocks_login_flood(self):
        for i in range(10):
            resp = self._login(f"nonexistent{i}@clinic.test", "WrongPass!")
            self.assertNotEqual(resp.status_code, 429)

        resp_11 = self._login("nonexistent10@clinic.test", "WrongPass!")
        self.assertEqual(resp_11.status_code, 429)

    # ------------------------------------------------------------------
    # 2. RBAC & IDOR Protection (OWASP A01:2025)
    # ------------------------------------------------------------------
    def test_unauthenticated_redirects_to_login(self):
        for path in ["/slots", "/appointments", "/schedule", f"/notes/{self.appt1_id}"]:
            resp = self.client.get(path, follow_redirects=False)
            self.assertEqual(resp.status_code, 302)
            self.assertIn("/login", resp.location)

    def test_rbac_blocks_cross_role_endpoints(self):
        self._login("p1@clinic.test")
        for method, path in [
            ("GET", "/schedule"),
            ("GET", f"/note/{self.appt1_id}/edit"),
            ("POST", f"/appointment/{self.appt1_id}/status"),
        ]:
            resp = self.client.open(path, method=method)
            self.assertEqual(resp.status_code, 403)

        self.client.post("/logout")
        self._login("ali@clinic.test")
        for method, path in [
            ("GET", "/slots"),
            ("POST", f"/book/{self.future_slot_ids[0]}"),
            ("GET", "/appointments"),
            ("POST", f"/cancel/{self.appt1_id}"),
        ]:
            resp = self.client.open(path, method=method)
            self.assertEqual(resp.status_code, 403)

    def test_idor_blocked_for_other_patient_and_other_doctor(self):
        # Doctor 1 writes a note on appt1
        self._login("ali@clinic.test")
        self.client.post(
            f"/note/{self.appt1_id}/edit",
            data={"content": "Confidential diagnosis: Hypertension"},
        )
        self.client.post("/logout")

        # Patient 2 tries to read Patient 1's note -> 403
        self._login("p2@clinic.test")
        resp = self.client.get(f"/notes/{self.appt1_id}")
        self.assertEqual(resp.status_code, 403)

        # Patient 2 tries to cancel Patient 1's appointment -> 403
        resp = self.client.post(f"/cancel/{self.appt1_id}")
        self.assertEqual(resp.status_code, 403)
        self.client.post("/logout")

        # Doctor 2 tries to view or edit Doctor 1's appointment note -> 403
        self._login("sara@clinic.test")
        self.assertEqual(self.client.get(f"/notes/{self.appt1_id}").status_code, 403)
        self.assertEqual(self.client.get(f"/note/{self.appt1_id}/edit").status_code, 403)

    def test_before_after_access_control_toggle(self):
        self._login("ali@clinic.test")
        self.client.post(
            f"/note/{self.appt1_id}/edit",
            data={"content": "Private clinical note"},
        )
        self.client.post("/logout")

        self._login("p2@clinic.test")
        # Protected build: blocked
        config.ACCESS_CONTROL = True
        self.assertEqual(self.client.get(f"/notes/{self.appt1_id}").status_code, 403)

        # Unprotected build: IDOR succeeds
        config.ACCESS_CONTROL = False
        resp = self.client.get(f"/notes/{self.appt1_id}")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Private clinical note", resp.data)

    # ------------------------------------------------------------------
    # 3. Cryptography & Novel CDE-v1 Dual-Cipher Envelope (OWASP A04:2025)
    # ------------------------------------------------------------------
    def test_notes_encrypted_with_cde1_in_database(self):
        secret_text = "Patient prescribed Lisinopril 10mg daily."
        self._login("ali@clinic.test")
        self.client.post(f"/note/{self.appt1_id}/edit", data={"content": secret_text})

        with app_module.app.app_context():
            row = query(
                "SELECT content FROM notes WHERE appointment_id = ?",
                (self.appt1_id,),
                one=True,
            )
            self.assertTrue(row["content"].startswith("CCV1:"))
            self.assertNotIn(secret_text, row["content"])

        # Assigned patient can read decrypted note
        self.client.post("/logout")
        self._login("p1@clinic.test")
        resp = self.client.get(f"/notes/{self.appt1_id}")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(secret_text.encode("utf-8"), resp.data)

    def test_cde1_blocks_ciphertext_transplant_and_tampering(self):
        ct = encrypt_note(
            "Sensitive psychiatric note",
            appointment_id=self.appt1_id,
            patient_id=self.pat1_id,
            doctor_id=self.doc1_id,
        )
        # Valid context decrypts
        self.assertEqual(
            decrypt_note(ct, self.appt1_id, self.pat1_id, self.doc1_id),
            "Sensitive psychiatric note",
        )

        # Transplanting ciphertext to another appointment/patient/doctor fails authentication
        with self.assertRaises(InvalidTag):
            decrypt_note(ct, self.appt2_id, self.pat2_id, self.doc2_id)

        # Bit-flip tampering fails authentication
        raw = bytearray(base64.urlsafe_b64decode(ct[len("CCV1:"):].encode("utf-8")))
        raw[-1] ^= 0x01
        tampered = "CCV1:" + base64.urlsafe_b64encode(bytes(raw)).decode("utf-8")
        with self.assertRaises(InvalidTag):
            decrypt_note(tampered, self.appt1_id, self.pat1_id, self.doc1_id)

    def test_ccv1_hides_note_length_and_handles_unicode(self):
        short_ct = encrypt_note("OK", 1, 2, 3)
        medium_ct = encrypt_note("Patient reports mild headache; prescribed rest and hydration.", 1, 2, 3)
        self.assertEqual(len(short_ct), len(medium_ct))

        long_unicode = "Diagnosis: 🩺 " + ("Follow-up in 2 weeks. " * 20)
        long_ct = encrypt_note(long_unicode, 1, 2, 3)
        self.assertEqual(decrypt_note(long_ct, 1, 2, 3), long_unicode)

    def test_legacy_fernet_backward_compatibility(self):
        legacy_token = Fernet(config.FERNET_KEY.encode("utf-8")).encrypt(b"Legacy note").decode("utf-8")
        self.assertEqual(decrypt_note(legacy_token, 1, 1, 1), "Legacy note")
        self.assertTrue(check_password("SecurePass123!", hash_password("SecurePass123!")))

    # ------------------------------------------------------------------
    # 4. Tamper-Evident Audit Hash-Chain
    # ------------------------------------------------------------------
    def test_audit_log_hash_chain_detects_tampering(self):
        with app_module.app.app_context():
            log_event(self.pat1_id, "note_viewed", self.appt1_id, "127.0.0.1")
            log_event(self.doc1_id, "note_saved", self.appt1_id, "127.0.0.1")
            log_event(self.pat2_id, "access_denied", self.appt1_id, "127.0.0.1")

            ok, bad_id = verify_audit_chain()
            self.assertTrue(ok)
            self.assertIsNone(bad_id)

            # Simulate attacker altering row 2 in SQLite
            execute("UPDATE audit_log SET action = 'login_ok' WHERE id = 2")
            ok, bad_id = verify_audit_chain()
            self.assertFalse(ok)
            self.assertEqual(bad_id, 2)

    def test_audit_chain_survives_parallel_requests(self):
        def write_rows():
            for _ in range(10):
                with app_module.app.app_context():
                    log_event(1, "note_viewed", 1, "127.0.0.1")

        threads = [threading.Thread(target=write_rows) for _ in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        with app_module.app.app_context():
            self.assertEqual(query("SELECT COUNT(*) AS cnt FROM audit_log", one=True)["cnt"], 60)
            self.assertEqual(verify_audit_chain(), (True, None))

    def test_long_password_is_refused_without_a_crash(self):
        resp = self.client.post(
            "/register",
            data={"name": "Long", "email": "long@clinic.test", "password": "a" * 80},
        )
        self.assertIn(b"Password is too long", resp.data)
        self.assertIn(b"Invalid email or password.", self._login("p1@clinic.test", "a" * 80).data)

    # ------------------------------------------------------------------
    # 5. CSRF, Double-Booking & Anti-Hoarding
    # ------------------------------------------------------------------
    def test_csrf_protection_rejects_missing_token(self):
        app_module.app.config["WTF_CSRF_ENABLED"] = True
        try:
            resp = self.client.post(
                "/login",
                data={"email": "p1@clinic.test", "password": "SecurePass123!"},
            )
            self.assertEqual(resp.status_code, 400)
        finally:
            app_module.app.config["WTF_CSRF_ENABLED"] = False

    def test_double_booking_and_anti_hoarding_limits(self):
        self._login("p1@clinic.test")
        # First two rapid bookings succeed
        for sid in self.future_slot_ids[:2]:
            resp = self.client.post(f"/book/{sid}", follow_redirects=True)
            self.assertIn(b"Appointment booked.", resp.data)

        # 3rd rapid booking within 60s raises anti-hoarding score to 4 -> max_active drops to 2
        resp = self.client.post(f"/book/{self.future_slot_ids[2]}", follow_redirects=True)
        self.assertIn(b"active booking limit (2)", resp.data)
        self.client.post("/logout")

        # Patient 2 cannot double-book slot already taken by Patient 1
        self._login("p2@clinic.test")
        resp = self.client.post(f"/book/{self.future_slot_ids[0]}", follow_redirects=True)
        self.assertIn(b"Slot already taken.", resp.data)


if __name__ == "__main__":
    unittest.main()
