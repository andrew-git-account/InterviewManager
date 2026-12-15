"""Candidates are interview records with a status (SP-015).

A record starts as ``new`` (no interview arranged, no slot fields), becomes ``planned`` when HR
books a slot and later ``done`` or ``cancelled``. Only ``planned`` and ``done`` records hold a
slot, so only they take up an interviewer's time.
"""

from flask_babel import lazy_gettext as _

STATUS_NEW = "new"
STATUS_PLANNED = "planned"
STATUS_DONE = "done"
STATUS_CANCELLED = "cancelled"

STATUSES = (STATUS_NEW, STATUS_PLANNED, STATUS_DONE, STATUS_CANCELLED)

# The statuses of records that occupy time on an interviewer's calendar.
SCHEDULED_STATUSES = (STATUS_PLANNED, STATUS_DONE)
# The same, as an SQL condition on the interviews table (the values are constants, not input).
SCHEDULED_SQL = "status IN (" + ", ".join(f"'{status}'" for status in SCHEDULED_STATUSES) + ")"


# Shown in the status tabs and badges; lazy, so they follow the language of each request.
STATUS_LABELS = {
    STATUS_NEW: _("New"),
    STATUS_PLANNED: _("Planned"),
    STATUS_DONE: _("Done"),
    STATUS_CANCELLED: _("Cancelled"),
}
