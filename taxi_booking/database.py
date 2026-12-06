"""SQLite persistence layer.

The connection is opened when the application starts, the schema is created if
necessary, and every write is committed immediately.  This satisfies the brief's
requirement that data is saved when the system closes and reloaded when it
starts.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

from .errors import NotFoundError, ValidationError
from .models import Booking, Role, User

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    salt          TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('CUSTOMER', 'DRIVER', 'ADMIN')),
    full_name     TEXT NOT NULL,
    phone         TEXT NOT NULL DEFAULT '',
    email         TEXT NOT NULL DEFAULT '',
    address       TEXT NOT NULL DEFAULT '',
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS bookings (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    driver_id        INTEGER REFERENCES users(id) ON DELETE SET NULL,
    pickup           TEXT NOT NULL,
    dropoff          TEXT NOT NULL,
    date             TEXT NOT NULL,
    time             TEXT NOT NULL,
    duration_minutes INTEGER NOT NULL DEFAULT 60
                     CHECK (duration_minutes BETWEEN 15 AND 480),
    status           TEXT NOT NULL DEFAULT 'PENDING'
                     CHECK (status IN ('PENDING', 'ASSIGNED', 'COMPLETED', 'CANCELLED')),
    created_at       TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at       TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_bookings_customer ON bookings(customer_id);
CREATE INDEX IF NOT EXISTS idx_bookings_driver ON bookings(driver_id, date, time);
"""


class Database:
    """Owns the SQLite connection and creates the schema on first run."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection: sqlite3.Connection | None = sqlite3.connect(
            self.path, check_same_thread=False
        )
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.initialize()

    def initialize(self) -> None:
        self.connection.executescript(SCHEMA)
        self.connection.commit()

    def close(self) -> None:
        """Commit and close. Safe to call more than once."""
        if self.connection is None:
            return
        try:
            self.connection.commit()
        finally:
            self.connection.close()
            self.connection = None


class Repository:
    """Data-access class: the only place that knows the SQL statements."""

    def __init__(self, database: Database):
        self.db = database

    # ------------------------------------------------------------------ users
    @staticmethod
    def _user_from_row(row: sqlite3.Row) -> User:
        return User(
            username=row["username"],
            role=Role(row["role"]),
            full_name=row["full_name"],
            password_hash=row["password_hash"],
            salt=row["salt"],
            phone=row["phone"],
            email=row["email"],
            address=row["address"],
            id=row["id"],
            created_at=row["created_at"],
        )

    def add_user(
        self,
        *,
        username: str,
        password_hash: str,
        salt: str,
        role: Role,
        full_name: str,
        phone: str = "",
        email: str = "",
        address: str = "",
    ) -> int:
        with self.db.connection:
            cursor = self.db.connection.execute(
                """INSERT INTO users
                   (username, password_hash, salt, role, full_name, phone, email, address)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    username,
                    password_hash,
                    salt,
                    role.value,
                    full_name,
                    phone,
                    email,
                    address,
                ),
            )
        return int(cursor.lastrowid)

    def get_user_by_username(self, username: str) -> User | None:
        row = self.db.connection.execute(
            "SELECT * FROM users WHERE username = ? COLLATE NOCASE", (username.strip(),)
        ).fetchone()
        return self._user_from_row(row) if row else None

    def get_user_by_id(self, user_id: int) -> User | None:
        row = self.db.connection.execute(
            "SELECT * FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        return self._user_from_row(row) if row else None

    def list_users(self, role: Role | None = None) -> list[User]:
        if role is None:
            rows = self.db.connection.execute(
                "SELECT * FROM users ORDER BY full_name, username"
            ).fetchall()
        else:
            rows = self.db.connection.execute(
                "SELECT * FROM users WHERE role = ? ORDER BY full_name, username",
                (role.value,),
            ).fetchall()
        return [self._user_from_row(row) for row in rows]

    def update_password(self, user_id: int, password_hash: str, salt: str) -> None:
        with self.db.connection:
            self.db.connection.execute(
                "UPDATE users SET password_hash = ?, salt = ? WHERE id = ?",
                (password_hash, salt, user_id),
            )

    # --------------------------------------------------------------- bookings
    _BOOKING_SELECT = """
        SELECT b.*, c.full_name AS customer_name, d.full_name AS driver_name
        FROM bookings b
        JOIN users c ON c.id = b.customer_id
        LEFT JOIN users d ON d.id = b.driver_id
    """

    @staticmethod
    def _booking_from_row(row: sqlite3.Row) -> Booking:
        return Booking(
            id=row["id"],
            customer_id=row["customer_id"],
            customer_name=row["customer_name"],
            driver_id=row["driver_id"],
            driver_name=row["driver_name"] or "",
            pickup=row["pickup"],
            dropoff=row["dropoff"],
            date=row["date"],
            time=row["time"],
            duration_minutes=row["duration_minutes"],
            status=row["status"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def add_booking(self, booking: Booking) -> int:
        with self.db.connection:
            cursor = self.db.connection.execute(
                """INSERT INTO bookings
                   (customer_id, pickup, dropoff, date, time, duration_minutes,
                    status, driver_id)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    booking.customer_id,
                    booking.pickup,
                    booking.dropoff,
                    booking.date.isoformat(),
                    booking.time.strftime("%H:%M"),
                    booking.duration_minutes,
                    booking.status.value,
                    booking.driver_id,
                ),
            )
        return int(cursor.lastrowid)

    def get_booking(self, booking_id: int) -> Booking | None:
        row = self.db.connection.execute(
            self._BOOKING_SELECT + " WHERE b.id = ?", (booking_id,)
        ).fetchone()
        return self._booking_from_row(row) if row else None

    def list_bookings(
        self,
        *,
        customer_id: int | None = None,
        driver_id: int | None = None,
        statuses: list | None = None,
    ) -> list[Booking]:
        clauses: list[str] = []
        params: list[object] = []
        if customer_id is not None:
            clauses.append("b.customer_id = ?")
            params.append(customer_id)
        if driver_id is not None:
            clauses.append("b.driver_id = ?")
            params.append(driver_id)
        if statuses:
            markers = ", ".join("?" for _ in statuses)
            clauses.append(f"b.status IN ({markers})")
            params.extend(s.value if hasattr(s, "value") else s for s in statuses)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        rows = self.db.connection.execute(
            self._BOOKING_SELECT + where + " ORDER BY b.date, b.time, b.id", params
        ).fetchall()
        return [self._booking_from_row(row) for row in rows]

    def update_booking(self, booking_id: int, **changes: object) -> None:
        allowed = {
            "pickup",
            "dropoff",
            "date",
            "time",
            "duration_minutes",
            "status",
            "driver_id",
        }
        invalid = set(changes) - allowed
        if invalid:
            raise ValidationError(f"Unknown booking fields: {', '.join(sorted(invalid))}")
        if not changes:
            raise ValidationError("No changes were supplied.")

        assignments = []
        params: list[object] = []
        for field, value in changes.items():
            if value is None and field == "driver_id":
                assignments.append("driver_id = NULL")
                continue
            if field in ("date", "time") and isinstance(value, str):
                value = value[:10] if field == "date" else value[:5]
            if hasattr(value, "value"):  # enums
                value = value.value
            if hasattr(value, "isoformat"):  # date / time objects
                value = value.isoformat()
            assignments.append(f"{field} = ?")
            params.append(value)
        assignments.append("updated_at = ?")
        params.append(datetime.now().isoformat(timespec="seconds"))
        params.append(booking_id)

        with self.db.connection:
            cursor = self.db.connection.execute(
                f"UPDATE bookings SET {', '.join(assignments)} WHERE id = ?", params
            )
        if cursor.rowcount == 0:
            raise NotFoundError(f"Booking #{booking_id} was not found.")
