# Secure Clinic Appointment and Doctor Notes System

CS-353 Information Security, Group 9, NUST SEECS.

A small clinic website. Patients register, book and cancel appointments, and read the notes their doctor wrote. Doctors see their own schedule, mark visits and write notes. Each security feature can be switched off in `config.py` to show the attack it stops.

Live site: *(link will be added after deployment)*

| Member | OWASP Top 10:2025 risk | Main files |
|---|---|---|
| Muhammad Saad (545897) | A01 Broken Access Control | `security/access.py`, `routes/doctor.py` |
| Mubeen Fatima (576677) | A04 Cryptographic Failures | `security/crypto.py`, `routes/patient.py` |
| Muhammad Asad Noor (542036) | A07 Authentication Failures | `security/lockout.py`, `security/audit.py`, `routes/auth.py` |

Built with Flask, SQLite, bcrypt, cryptography, Flask-WTF and Flask-Limiter.

## Security features

1. **Access control (A01).** Patients and doctors have separate roles, and every request for an appointment or note checks who owns it.
2. **Hashing and encryption (A04).** Passwords are bcrypt hashes. Notes use our ClinicChaff-v1 format: the note is padded to hide its length, encrypted with AES-256-GCM, mixed with 64 random bytes, then encrypted again with ChaCha20-Poly1305. The three keys come from `FERNET_KEY` through HKDF. A note is tied to its appointment, patient and doctor, so it cannot be copied onto another appointment. Older Fernet notes can still be read.
3. **Lockout and rate limits (A07).** 5 wrong passwords lock an account for 15 minutes. Login and booking allow 10 requests per minute from one IP.
4. **Audit log.** Failed logins, lockouts, notes opened or saved, and refused requests are recorded. Each row is linked to the one before it with an HMAC, so edits can be detected.
5. **Anti-hoarding.** Fast bookings, cancellations and no-shows lower a patient's booking limit.

## Interface

Every page has a turning 3D ring of photos at the top, made with Three.js in `static/ring.js`. It is only decoration: if the browser cannot run it, the pages still work. Pointing at a slot turns the ring to that doctor. The photos are free stock pictures of models (see `static/photos/SOURCES.txt`), and all files are served by the app, so nothing is loaded from other sites.

## Install

You need Python 3.12 or newer.

Windows (PowerShell):

```powershell
git clone https://github.com/mubeenfatima717/secure-clinic-portal
cd secure-clinic-portal
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

If PowerShell refuses to run `Activate.ps1`, run `Set-ExecutionPolicy -Scope Process RemoteSigned` first. It only affects that window.

Linux or macOS:

```bash
git clone https://github.com/mubeenfatima717/secure-clinic-portal
cd secure-clinic-portal
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

## Set up .env

Make the two keys and paste each one into `.env`:

```
python -c "import secrets; print(secrets.token_hex(32))"
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

- `SECRET_KEY` (first command) signs the session cookie and the CSRF tokens.
- `FERNET_KEY` (second command) protects the notes. If it changes, old notes cannot be read.
- `PRODUCTION=1` is for the live server only. It turns on the Secure cookie flag and reads the visitor IP from the host's proxy. On a laptop it would stop logins from working.

`.env` and the `.db` files are in `.gitignore` and must never be committed.

## Add the demo data

```
python seed.py
```

This makes the database with 2 doctors, 2 patients, 3 past appointments, 1 note and about 30 days of free slots. To start again, delete `protected.db` (and `plain.db` if it is there) and run it once more. Do the same after pulling a change to `schema.sql`.

## Run

```
flask run
```

Open http://127.0.0.1:5000. `python app.py` also works. It turns on debug mode, so use it only while coding.

## Tests

```
python -m unittest discover -s tests -v
```

The tests use a temporary database. To check the audit log of the real one for edits:

```
python -c "from app import app; from security.audit import verify_audit_chain; app.app_context().push(); print(verify_audit_chain())"
```

`(True, None)` means nothing was changed. Otherwise it gives the id of the first bad row.

## Test accounts

| Role | Email | Password |
|---|---|---|
| Doctor | ali@clinic.com | Demo-Doctor-353 |
| Doctor | sara@clinic.com | Demo-Doctor-353 |
| Patient | patient1@clinic.com | Demo-Patient-353 |
| Patient | patient2@clinic.com | Demo-Patient-353 |

These are fake people with throwaway passwords. Patient One already has a note from Dr. Ali. New accounts made on the website are always patients. Doctors are only added through `seed.py`.

## The four switches

They are in `config.py` and must all be `True` in every commit and on the live site.

| Switch | When True | When False |
|---|---|---|
| `ACCESS_CONTROL` | Checks the role and who owns the appointment. Others get a 403. | Any logged-in user can open doctor pages and other patients' notes |
| `ENCRYPTION` | Passwords are bcrypt hashes and notes are encrypted (`protected.db`) | Passwords and notes are plain text (`plain.db`) |
| `LOCKOUT` | 5 wrong passwords lock the account for 15 minutes. 10 logins and 10 bookings per minute from one IP. | Unlimited guesses and requests |
| `ANTI_HOARDING` | Fast bookings, cancellations and no-shows lower the booking limit | A patient can book as many slots as they like |

These are always on: login check, CSRF tokens, SQL parameters, escaped output, HttpOnly cookie, no caching of private pages, audit log.

## Before and after demo

Use a copy of the folder, so a switch set to `False` is never committed.

1. Copy the project folder with its `.env` (`venv` is not needed). In the terminal where the virtual environment is active, `cd` into the copy.
2. Set one switch to `False` in the copy's `config.py`.
3. For `ENCRYPTION`, run `python seed.py` again after each change, because it uses a different database file.
4. Start the app again and run the attack. It works.
5. Set the switch back to `True`, restart, and run the attack again. It is blocked.

| Switch | Attack to try |
|---|---|
| `ACCESS_CONTROL` | Log in as Patient Two and open `/notes/1`, which is Patient One's note |
| `ENCRYPTION` | Open the database file and read `users.password_hash` and `notes.content` |
| `LOCKOUT` | Enter 5 wrong passwords, then the right one. Use a new account, not a demo one. |
| `ANTI_HOARDING` | Book three slots within a minute, also with a new account |

## Limitations

- Someone can fail five logins on purpose and lock another person out for 15 minutes.
- The "account is locked" message shows that the account exists.
- Sessions are signed cookies. Logging out clears the cookie, but a copy made earlier still works.
- Rate limit counters are in memory, so they reset on restart and are not shared between processes.
- Requests stopped by the rate limit (429) are not written to the audit log.
- The audit check cannot see that the newest rows were deleted, and anyone who has `SECRET_KEY` could rebuild the chain.
- ClinicChaff-v1 is our own combination of standard ciphers and has not been reviewed by experts.
- Anti-hoarding cannot stop one person who makes many accounts.
- SQLite and a key in `.env` are fine for a class project, not for a real clinic.
- There is no email verification and no password reset.
- HTTPS comes from the host, not from the app.
