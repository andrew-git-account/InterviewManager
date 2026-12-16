import os

# Single time zone used for all dates and times in the application.
TIMEZONE = os.environ.get("INTERVIEW_TIMEZONE", "Europe/Warsaw")

# The signed session cookie must not be sent on cross-site POSTs (login and logout are POSTs).
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_HTTPONLY = True

# The database file is instance/interviews.sqlite unless the environment variable
# INTERVIEW_DATABASE gives another path (read in create_app).

# SECRET_KEY comes from the environment or, if unset, from instance/secret_key (see create_app).
SECRET_KEY = os.environ.get("SECRET_KEY")
