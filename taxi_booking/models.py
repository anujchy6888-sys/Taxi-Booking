"""Domain entities for the taxi booking system.

Only the essential data identified during abstraction is stored here: who the
users are, and the trips that they request / drive.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from enum import Enum

from .config import DEFAULT_TRIP_DURATION_MINUTES
from .errors import ValidationError


class Role(str, Enum):
    CUSTOMER = "CUSTOMER"
    DRIVER = "DRIVER"
    ADMIN = "ADMIN"

    def __str__(self) -> str:
        return self.value.title()


class BookingStatus(str, Enum):
    PENDING = "PENDING"
    ASSIGNED = "ASSIGNED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"

    def __str__(self) -> str:
        return self.value.title()


@dataclass
class User:
    """A registered user. Role decides which menu / features are available."""

    username: str
    role: Role
    full_name: str
    password_hash: str = ""
    salt: str = ""
    phone: str = ""
    email: str = ""
    address: str = ""
    id: int | None = None
    created_at: str = ""

    def __post_init__(self) -> None:
        if isinstance(self.role, str):
            try:
                self.role = Role(self.role.upper())
            except ValueError as exc:
                raise ValidationError(f"Unknown role: {self.role}") from exc

    @property
    def is_customer(self) -> bool:
        return self.role == Role.CUSTOMER

    @property
    def is_driver(self) -> bool:
        return self.role == Role.DRIVER

    @property
    def is_admin(self) -> bool:
        return self.role == Role.ADMIN


@dataclass
class Booking:
    """A taxi request, optionally assigned to a driver."""

    customer_id: int
    pickup: str
    dropoff: str
    date: date
    time: time
    duration_minutes: int = DEFAULT_TRIP_DURATION_MINUTES
    status: BookingStatus = BookingStatus.PENDING
    driver_id: int | None = None
    customer_name: str = ""
    driver_name: str = ""
    id: int | None = None
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self) -> None:
        if isinstance(self.date, str):
            self.date = date.fromisoformat(self.date)
        if isinstance(self.time, str):
            self.time = time.fromisoformat(self.time)
        if isinstance(self.status, str):
            try:
                self.status = BookingStatus(self.status.upper())
            except ValueError as exc:
                raise ValidationError(f"Unknown booking status: {self.status}") from exc

    @property
    def start(self) -> datetime:
        """The date and time at which the trip begins."""
        return datetime.combine(self.date, self.time)

    @property
    def end(self) -> datetime:
        """The date and time at which the trip finishes."""
        return self.start + timedelta(minutes=self.duration_minutes)

    @property
    def is_active(self) -> bool:
        """Cancelled bookings do not reserve a driver's time."""
        return self.status not in (BookingStatus.CANCELLED,)

    def overlaps_with(self, other: "Booking") -> bool:
        """True when two trips share any part of the same time interval.

        Two trips that touch exactly (one ends when the other starts) do NOT
        overlap.  A configurable turnaround buffer can be added in config.py.
        """
        from .config import TURNAROUND_MINUTES

        return (
            self.start < other.end + timedelta(minutes=TURNAROUND_MINUTES)
            and other.start < self.end + timedelta(minutes=TURNAROUND_MINUTES)
        )
