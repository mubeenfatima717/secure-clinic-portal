import os
from dotenv import load_dotenv

# full paths, so the app works no matter which folder it is started from
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

SECRET_KEY = os.getenv("SECRET_KEY")
FERNET_KEY = os.getenv("FERNET_KEY")

# set PRODUCTION=1 in .env on the live server only
PRODUCTION = os.getenv("PRODUCTION") == "1"

ACCESS_CONTROL = True
ENCRYPTION = True
LOCKOUT = True
ANTI_HOARDING = True

DATABASE = os.path.join(BASE_DIR, "protected.db" if ENCRYPTION else "plain.db")

# session cookie: hidden from javascript, not sent with form posts from other sites
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
# secure cookies only work over https, so this is off on a laptop
SESSION_COOKIE_SECURE = PRODUCTION
