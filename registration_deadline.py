"""Time-based closure for new seller registrations."""

from datetime import datetime, timezone
from typing import NamedTuple
from zoneinfo import ZoneInfo


EVENT_TIMEZONE = ZoneInfo("Europe/Stockholm")


class SellerRegistrationStatus(NamedTuple):
    is_open: bool
    deadline: datetime | None

    @property
    def deadline_display(self):
        return self.deadline.astimezone(EVENT_TIMEZONE).strftime("%Y-%m-%d kl. %H:%M") if self.deadline else None


def parse_local_deadline(value):
    """Convert a local form value to UTC, excluding ambiguous or skipped times."""
    if not value:
        return None

    try:
        local_time = datetime.strptime(value, "%Y-%m-%dT%H:%M")
    except ValueError as error:
        raise ValueError("Ange ett giltigt datum och klockslag.") from error
    possible_times = set()
    for fold in (0, 1):
        try:
            instant = local_time.replace(tzinfo=EVENT_TIMEZONE, fold=fold).astimezone(timezone.utc)
        except OverflowError as error:
            raise ValueError("Ange ett giltigt datum och klockslag.") from error
        if instant.astimezone(EVENT_TIMEZONE).replace(tzinfo=None) == local_time:
            possible_times.add(instant)
    if len(possible_times) != 1:
        raise ValueError("Välj en tid utanför omställningen mellan sommar- och vintertid.")
    return possible_times.pop().isoformat()


def get_seller_registration_status(conn):
    row = conn.execute("SELECT registration_open, registration_deadline_utc FROM auction_info").fetchone()
    if row is None:
        return SellerRegistrationStatus(False, None)

    manually_open, stored_deadline = row
    deadline = datetime.fromisoformat(stored_deadline) if stored_deadline else None
    before_deadline = deadline is None or datetime.now(timezone.utc) < deadline
    return SellerRegistrationStatus(manually_open == "yes" and before_deadline, deadline)
