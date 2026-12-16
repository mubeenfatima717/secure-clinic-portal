# Secure Clinic Appointment and Doctor Notes System

CS-353 Information Security, Group 9, NUST SEECS.

A small clinic website. Patients register, book and cancel appointments, and read the notes their doctor wrote. Doctors see their own schedule, mark visits and write notes. Each security feature can be switched off in `config.py` to show the attack it stops.

Live site: *(link will be added after deployment)*

| Member | OWASP Top 10:2025 risk | Main files |
|---|---|---|
| Muhammad Saad (545897) | A01 Broken Access Control | `security/access.py`, `routes/doctor.py` |
| Mubeen Fatima (576677) | A04 Cryptographic Failures | `security/crypto.py`, `routes/patient.py` |
| Muhammad Asad Noor (542036) | A07 Authentication Failures | `security/lockout.py`, `security/audit.py`, `routes/auth.py` |

Built with Flask, SQLite, bcrypt, Fernet (cryptography), Flask-WTF and Flask-Limiter.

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
- `FERNET_KEY` (second command) encrypts the notes. If it changes, old notes cannot be read.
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
- Anti-hoarding cannot stop one person who makes many accounts.
- SQLite and a key in `.env` are fine for a class project, not for a real clinic.
- There is no email verification and no password reset.
- HTTPS comes from the host, not from the app.
