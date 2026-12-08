import os
from dotenv import load_dotenv

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY")
FERNET_KEY = os.getenv("FERNET_KEY")

ACCESS_CONTROL = True
ENCRYPTION = True
LOCKOUT = True
ANTI_HOARDING = True

DATABASE = "protected.db" if ENCRYPTION else "plain.db"