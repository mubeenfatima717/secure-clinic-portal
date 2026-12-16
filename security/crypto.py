import bcrypt
from cryptography.fernet import Fernet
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
    # bcrypt raises an error above 72 bytes, so treat it as a wrong password
    if len(password_bytes) > 72:
        return False
    hashed_bytes = hashed.encode("utf-8")
    return bcrypt.checkpw(password_bytes, hashed_bytes)

# encrypt a note using fernet if encryption is enabled
def encrypt_note(text):
    if not config.ENCRYPTION:
        return text
    key = config.FERNET_KEY.encode("utf-8")
    fernet = Fernet(key)
    token = fernet.encrypt(text.encode("utf-8"))
    return token.decode("utf-8")

# decrypt a note using fernet if encryption is enabled
def decrypt_note(text):
    if not config.ENCRYPTION:
        return text
    key = config.FERNET_KEY.encode("utf-8")
    fernet = Fernet(key)
    plain_bytes = fernet.decrypt(text.encode("utf-8"))
    return plain_bytes.decode("utf-8")