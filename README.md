# Secure Clinic Appointment & Doctor Notes Portal

CS-353 Information Security Project (Group 9, NUST SEECS).

## Stack
- **Backend:** Python, Flask, SQLite
- **Security:** `bcrypt`, `cryptography` (`ClinicChaff-v1` + `CDE-v1`/Fernet fallback), `Flask-Limiter`, `Flask-WTF` (CSRF)

## Security Features
1. **Access Control (OWASP A01:2025):** Role-based access control (`patient` / `doctor`) and server-side ownership checks (`owns_appointment`) on every record request.
2. **Cryptographic Protection (OWASP A04:2025):**
   - `bcrypt` password hashing.
   - **ClinicChaff-v1 (`CCV1:`):** Pads notes to 256-byte buckets to hide length, derives 3 independent 256-bit keys via `HKDF-SHA256`, cascades **AES-256-GCM** → **Keyed Fisher-Yates Chaff Interleaving** (64 random chaff bytes) → **ChaCha20-Poly1305**, and binds `(appointment_id, patient_id, doctor_id)` as Associated Authenticated Data (AAD) to prevent ciphertext transplant/swap attacks.
3. **Authentication & Availability (OWASP A07:2025):** 5-attempt account lockout (15 minutes), `10/min` IP rate limiting on login and booking, CSRF protection, and anti-hoarding booking limits.
4. **Tamper-Evident Audit Hash-Chain:** `audit_log` entries are chained with `HMAC-SHA256` (`prev_hash` -> `entry_hash`) and verifiable via `security.audit.verify_audit_chain()`.
5. **Before/After Demo Flags (`config.py`):** Toggle `ACCESS_CONTROL`, `ENCRYPTION`, `LOCKOUT`, and `ANTI_HOARDING`.

## Setup & Running Tests
```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python seed.py
python -m unittest discover -s tests -v
```
