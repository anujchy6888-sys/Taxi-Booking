"""Business logic for the taxi booking system.

Services are deliberately separate from the console / GUI so that the same
rules are enforced whichever interface is used.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from typing import Any

from .config import (
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    DEFAULT_ADMIN_USERNAME,
    DEFAULT_TRIP_DURATION_MINUTES,
    TURNAROUND_MINUTES,
)
from .database import Database, Repository
from .errors import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    NotFoundError,
    ValidationError,
)
from .models import Booking, BookingStatus, Role, User
from .utils import (
    hash_password,
    parse_date,
    parse_duration,
    parse_time,
    required_text,
    valid_email,
    valid_password,
    valid_phone,
    verify_password,
)

_UNSET = object()


def _validate_username(username: str) -> str:
    username = required_text(username, "Username")
    if len(username) < 3:
        raise ValidationError("Username must be at least 3 characters long.")
    if any(char.isspace() for char in username):
        raise ValidationError("Username cannot contain spaces.")
    return username


def _assert_driver_free(
    repository: Repository,
    driver_id: int,
    start: datetime,
    end: datetime,
    exclude_booking_id: int | None = None,
) -> None:
    """Business rule: a driver may not have two overlapping trips.

    Cancelled trips are ignored because they no longer reserve the driver.
    Completed trips are included so historical times remain consistent.
    """
    buffer = timedelta(minutes=TURNAROUND_MINUTES)
    for existing in repository.list_bookings(
        driver_id=driver_id,
        statuses=[BookingStatus.ASSIGNED, BookingStatus.COMPLETED],
    ):
        if existing.id == exclude_booking_id:
            continue
        if start < existing.end + buffer and existing.start < end + buffer:
            raise ConflictError(
                f"Driver is already booked from {existing.date} {existing.time:%H:%M} "
                f"to {existing.end:%H:%M} (booking #{existing.id})."
            )


class AuthService:
    """Registration, login and password changes."""

    def __init__(self, repository: Repository):
        self.repository = repository

    def _register(
        self,
        *,
        role: Role,
        username: str,
        password: str,
        full_name: str,
        phone: str = "",
        email: str = "",
        address: str = "",
    ) -> User:
        username = _validate_username(username)
        password = valid_password(password)
        full_name = required_text(full_name, "Name")
        phone = valid_phone(phone, required=role == Role.CUSTOMER)
        email = valid_email(email, required=role == Role.CUSTOMER)
        if self.repository.get_user_by_username(username):
            raise ValidationError(f"Username '{username}' is already taken.")
        password_hash, salt = hash_password(password)
        try:
            user_id = self.repository.add_user(
                username=username,
                password_hash=password_hash,
                salt=salt,
                role=role,
                full_name=full_name,
                phone=phone.strip(),
                email=email.strip(),
                address=address.strip(),
            )
        except sqlite3.IntegrityError as exc:
            raise ValidationError(f"Username '{username}' is already taken.") from exc
        user = self.repository.get_user_by_id(user_id)
        assert user is not None
        return user

    def register_customer(
        self,
        *,
        username: str,
        password: str,
        full_name: str,
        address: str,
        phone: str,
        email: str,
    ) -> User:
        return self._register(
            role=Role.CUSTOMER,
            username=username,
            password=password,
            full_name=full_name,
            address=address,
            phone=phone,
            email=email,
        )

    def create_driver(
        self,
        *,
        username: str,
        password: str,
        full_name: str,
        phone: str = "",
        email: str = "",
    ) -> User:
        return self._register(
            role=Role.DRIVER,
            username=username,
            password=password,
            full_name=full_name,
            phone=phone,
            email=email,
        )

    def create_admin(self, *, username: str, password: str, full_name: str) -> User:
        return self._register(
            role=Role.ADMIN, username=username, password=password, full_name=full_name
        )

    def authenticate(self, username: str, password: str) -> User:
        """Reusable login logic for all three roles (pattern recognition)."""
        user = self.repository.get_user_by_username(username)
        if user is None or not verify_password(password, user.salt, user.password_hash):
            raise AuthenticationError("Invalid username or password.")
        return user

    def change_password(self, user: User, new_password: str) -> None:
        new_password = valid_password(new_password)
        password_hash, salt = hash_password(new_password)
        self.repository.update_password(user.id, password_hash, salt)  # type: ignore[arg-type]
        user.password_hash, user.salt = password_hash, salt


class BookingService:
    """Customer booking operations used by both interfaces."""

    def __init__(self, repository: Repository):
        self.repository = repository

    def _get_customer(self, customer_id: int) -> User:
        user = self.repository.get_user_by_id(customer_id)
        if user is None or not user.is_customer:
            raise AuthorizationError("A customer account is required for this action.")
        return user

    def create_booking(
        self,
        *,
        customer_id: int,
        pickup: str,
        dropoff: str,
        date_value: str,
        time_value: str,
        duration: str | int = DEFAULT_TRIP_DURATION_MINUTES,
    ) -> Booking:
        self._get_customer(customer_id)
        pickup = required_text(pickup, "Pickup location")
        dropoff = required_text(dropoff, "Drop-off location")
        trip_date = parse_date(date_value)
        trip_time = parse_time(time_value)
        minutes = parse_duration(duration)
        if datetime.combine(trip_date, trip_time) <= datetime.now():
            raise ValidationError("The pickup date and time must be in the future.")
        booking = Booking(
            customer_id=customer_id,
            pickup=pickup,
            dropoff=dropoff,
            date=trip_date,
            time=trip_time,
            duration_minutes=minutes,
            status=BookingStatus.PENDING,
        )
        booking.id = self.repository.add_booking(booking)
        created = self.repository.get_booking(booking.id)
        assert created is not None
        return created

    def _owned_booking(self, customer_id: int, booking_id: int) -> Booking:
        booking = self.repository.get_booking(booking_id)
        if booking is None:
            raise NotFoundError(f"Booking #{booking_id} was not found.")
        if booking.customer_id != customer_id:
            raise AuthorizationError("This booking belongs to another customer.")
        return booking

    def update_booking(
        self,
        *,
        customer_id: int,
        booking_id: int,
        pickup: str | object = _UNSET,
        dropoff: str | object = _UNSET,
        date_value: str | object = _UNSET,
        time_value: str | object = _UNSET,
        duration: str | int | object = _UNSET,
    ) -> Booking:
        booking = self._owned_booking(customer_id, booking_id)
        if booking.status in (BookingStatus.CANCELLED, BookingStatus.COMPLETED):
            raise ValidationError(
                f"A {str(booking.status).lower()} booking cannot be updated."
            )

        changes: dict[str, Any] = {}
        if pickup is not _UNSET:
            changes["pickup"] = required_text(str(pickup), "Pickup location")
        if dropoff is not _UNSET:
            changes["dropoff"] = required_text(str(dropoff), "Drop-off location")
        if date_value is not _UNSET:
            changes["date"] = parse_date(str(date_value))
        if time_value is not _UNSET:
            changes["time"] = parse_time(str(time_value))
        if duration is not _UNSET:
            changes["duration_minutes"] = parse_duration(duration)
        if not changes:
            raise ValidationError("No changes were entered.")

        if booking.driver_id is not None:
            candidate = Booking(
                customer_id=booking.customer_id,
                pickup=str(changes.get("pickup", booking.pickup)),
                dropoff=str(changes.get("dropoff", booking.dropoff)),
                date=changes.get("date", booking.date),
                time=changes.get("time", booking.time),
                duration_minutes=int(
                    changes.get("duration_minutes", booking.duration_minutes)
                ),
            )
            _assert_driver_free(
                self.repository,
                booking.driver_id,
                candidate.start,
                candidate.end,
                exclude_booking_id=booking.id,
            )

        self.repository.update_booking(booking_id, **changes)
        updated = self.repository.get_booking(booking_id)
        assert updated is not None
        return updated

    def cancel_booking(self, *, customer_id: int, booking_id: int) -> Booking:
        booking = self._owned_booking(customer_id, booking_id)
        if booking.status == BookingStatus.CANCELLED:
            raise ValidationError("This booking has already been cancelled.")
        self.repository.update_booking(booking_id, status=BookingStatus.CANCELLED)
        updated = self.repository.get_booking(booking_id)
        assert updated is not None
        return updated

    def list_customer_bookings(self, customer_id: int) -> list[Booking]:
        self._get_customer(customer_id)
        return self.repository.list_bookings(customer_id=customer_id)

    def list_all_bookings(self) -> list[Booking]:
        return self.repository.list_bookings()

    def list_driver_trips(self, driver_id: int) -> list[Booking]:
        driver = self.repository.get_user_by_id(driver_id)
        if driver is None or not driver.is_driver:
            raise AuthorizationError("A driver account is required for this action.")
        return self.repository.list_bookings(
            driver_id=driver_id,
            statuses=[BookingStatus.ASSIGNED, BookingStatus.COMPLETED],
        )


class AssignmentService:
    """Administrator operations for allocating drivers to trips."""

    def __init__(self, repository: Repository):
        self.repository = repository

    def list_pending_bookings(self) -> list[Booking]:
        return self.repository.list_bookings(statuses=[BookingStatus.PENDING])

    def list_drivers(self) -> list[User]:
        return self.repository.list_users(Role.DRIVER)

    def _assignable_booking(self, booking_id: int) -> Booking:
        booking = self.repository.get_booking(booking_id)
        if booking is None:
            raise NotFoundError(f"Booking #{booking_id} was not found.")
        if booking.status in (BookingStatus.CANCELLED, BookingStatus.COMPLETED):
            raise ValidationError(
                f"A {str(booking.status).lower()} booking cannot be assigned."
            )
        return booking

    def _get_driver(self, driver_id: int) -> User:
        driver = self.repository.get_user_by_id(driver_id)
        if driver is None or not driver.is_driver:
            raise ValidationError(f"Driver #{driver_id} does not exist.")
        return driver

    def is_driver_available(self, booking_id: int, driver_id: int) -> bool:
        booking = self._assignable_booking(booking_id)
        self._get_driver(driver_id)
        try:
            _assert_driver_free(
                self.repository, driver_id, booking.start, booking.end, booking.id
            )
        except ConflictError:
            return False
        return True

    def available_drivers(self, booking_id: int) -> list[User]:
        return [
            driver
            for driver in self.list_drivers()
            if self.is_driver_available(booking_id, driver.id)  # type: ignore[arg-type]
        ]

    def assign_driver(self, *, booking_id: int, driver_id: int) -> Booking:
        booking = self._assignable_booking(booking_id)
        driver = self._get_driver(driver_id)
        _assert_driver_free(
            self.repository, driver_id, booking.start, booking.end, booking.id
        )
        self.repository.update_booking(
            booking_id, driver_id=driver.id, status=BookingStatus.ASSIGNED
        )
        assigned = self.repository.get_booking(booking_id)
        assert assigned is not None
        assigned.driver_name = driver.full_name
        return assigned

    def unassign_driver(self, booking_id: int) -> Booking:
        booking = self._assignable_booking(booking_id)
        if booking.driver_id is None:
            raise ValidationError("This booking does not have a driver assigned.")
        new_status = (
            BookingStatus.COMPLETED
            if booking.status == BookingStatus.COMPLETED
            else BookingStatus.PENDING
        )
        self.repository.update_booking(
            booking_id, driver_id=None, status=new_status
        )
        updated = self.repository.get_booking(booking_id)
        assert updated is not None
        return updated

    def mark_completed(self, booking_id: int) -> Booking:
        booking = self.repository.get_booking(booking_id)
        if booking is None:
            raise NotFoundError(f"Booking #{booking_id} was not found.")
        if booking.driver_id is None:
            raise ValidationError("Assign a driver before completing a booking.")
        if booking.status == BookingStatus.COMPLETED:
            raise ValidationError("This booking is already completed.")
        if booking.status == BookingStatus.CANCELLED:
            raise ValidationError("A cancelled booking cannot be completed.")
        self.repository.update_booking(booking_id, status=BookingStatus.COMPLETED)
        updated = self.repository.get_booking(booking_id)
        assert updated is not None
        return updated


class TaxiSystem:
    """Facade that composes the database and all three services."""

    def __init__(self, db_path: str | None = None):
        from .config import DEFAULT_DB_PATH

        self.database = Database(db_path or DEFAULT_DB_PATH)
        self.repository = Repository(self.database)
        self.auth = AuthService(self.repository)
        self.bookings = BookingService(self.repository)
        self.assignments = AssignmentService(self.repository)
        self._ensure_default_admin()

    def _ensure_default_admin(self) -> None:
        if self.repository.get_user_by_username(DEFAULT_ADMIN_USERNAME) is None:
            self.auth.create_admin(
                username=DEFAULT_ADMIN_USERNAME,
                password=DEFAULT_ADMIN_PASSWORD,
                full_name=DEFAULT_ADMIN_NAME,
            )

    def close(self) -> None:
        self.database.close()

    def __enter__(self) -> "TaxiSystem":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()
