import os

# Single time zone used for all dates and times in the application.
TIMEZONE = os.environ.get("INTERVIEW_TIMEZONE", "Europe/Warsaw")

# Replace via environment for any real deployment; the default is for local development only.
SECRET_KEY = os.environ.get("SECRET_KEY", "dev")
