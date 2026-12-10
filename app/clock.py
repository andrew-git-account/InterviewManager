from datetime import UTC, datetime

from flask import current_app


def now() -> datetime:
    """The current instant as an aware UTC datetime.

    Tests (and nothing else) set ``app.config["NOW"]`` to a callable returning a fixed instant.
    """
    override = current_app.config.get("NOW")
    value = override() if override else datetime.now(UTC)
    return value.astimezone(UTC)
