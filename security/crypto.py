import bcrypt
import config

# hash a password using bcrypt if encryption is enabled
def hash_password(password):
    if not config.ENCRYPTION:
        return password
    password_bytes = password.encode("utf-8")
    salt = bcrypt.gensalt()
    hashed_bytes = bcrypt.hashpw(password_bytes, salt)
    return hashed_bytes.decode("utf-8")

# check a password against the saved hash
def check_password(password, hashed):
    if not config.ENCRYPTION:
        return password == hashed
    password_bytes = password.encode("utf-8")
    hashed_bytes = hashed.encode("utf-8")
    return bcrypt.checkpw(password_bytes, hashed_bytes)

# temporary version returns note text unchanged
def encrypt_note(text):
    return text

# temporary version returns note text unchanged
def decrypt_note(text):
    return text