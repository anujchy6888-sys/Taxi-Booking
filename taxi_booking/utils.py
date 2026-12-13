"""Small reusable helpers: validation, hashing and text formatting."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import date, time
from typing import Iterable, Sequence

from .config import (
    MAX_TRIP_DURATION_MINUTES,
    MIN_TRIP_DURATION_MINUTES,
)
from .errors import ValidationError

PBKDF2_ITERATIONS = 200_000


def hash_password(password: str, salt: bytes | None = None) -> tuple[str, str]:
    """Return (password_hash, salt) as hex strings using PBKDF2-HMAC-SHA256."""
    salt = salt if salt is not None else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS
    )
    return digest.hex(), salt.hex()


def verify_password(password: str, salt_hex: str, expected_hash: str) -> bool:
    """Check a password against a stored hash in constant time."""
    try:
        salt = bytes.fromhex(salt_hex)
    except ValueError:
        return False
    actual_hash, _ = hash_password(password, salt)
    return hmac.compare_digest(actual_hash, expected_hash)


def required_text(value: str, label: str) -> str:
    """Strip whitespace and reject empty values."""
    text = (value or "").strip()
    if not text:
        raise ValidationError(f"{label} cannot be empty.")
    return text


def valid_password(password: str) -> str:
    password = password or ""
    if len(password) < 6:
        raise ValidationError("Password must be at least 6 characters long.")
    return password


def valid_phone(phone: str, *, required: bool = False) -> str:
    phone = (phone or "").strip()
    if not phone:
        if required:
            raise ValidationError("Phone number cannot be empty.")
        return ""
    if not re.fullmatch(r"[0-9]{10}", phone):
        raise ValidationError("Phone number must contain exactly 10 digits.")
    return phone


def valid_email(email: str, *, required: bool = False) -> str:
    email = (email or "").strip()
    if not email:
        if required:
            raise ValidationError("Email address cannot be empty.")
        return ""

    if len(email) > 254 or email.count("@") != 1:
        raise ValidationError("Please enter a valid email address.")

    local, domain = email.rsplit("@", 1)
    if (
        not local
        or len(local) > 64
        or local.startswith(".")
        or local.endswith(".")
        or ".." in local
        or not re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+", local)
    ):
        raise ValidationError("Please enter a valid email address.")

    domain = domain.lower()
    labels = domain.split(".")
    if (
        len(labels) < 2
        or any(
            not label
            or len(label) > 63
            or label.startswith("-")
            or label.endswith("-")
            or not re.fullmatch(r"[A-Za-z0-9-]+", label)
            for label in labels
        )
    ):
        raise ValidationError("Please enter a valid email address.")

    top_level = labels[-1]
    if len(top_level) < 2 or not re.fullmatch(r"[A-Za-z]{2,63}|xn--[A-Za-z0-9-]+", top_level):
        raise ValidationError("Please enter a valid email address.")
    return email


def parse_date(value: str, label: str = "Date") -> date:
    """Parse a date in ISO format YYYY-MM-DD."""
    text = required_text(value, label)
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise ValidationError(f"{label} must be in YYYY-MM-DD format.") from exc


def parse_time(value: str, label: str = "Time") -> time:
    """Parse a time as HH:MM (seconds are also accepted)."""
    text = required_text(value, label)
    for pattern in ("%H:%M", "%H:%M:%S"):
        try:
            from datetime import datetime

            return datetime.strptime(text, pattern).time()
        except ValueError:
            continue
    raise ValidationError(f"{label} must be in HH:MM format (24-hour clock).")


def parse_duration(value: str | int, label: str = "Duration") -> int:
    """Parse and bound the estimated trip length in minutes."""
    try:
        duration = int(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{label} must be a whole number of minutes.") from exc
    if not MIN_TRIP_DURATION_MINUTES <= duration <= MAX_TRIP_DURATION_MINUTES:
        raise ValidationError(
            f"{label} must be between {MIN_TRIP_DURATION_MINUTES} and "
            f"{MAX_TRIP_DURATION_MINUTES} minutes."
        )
    return duration


def format_table(headers: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    """Build a simple aligned plain-text table for the text-based menu."""
    rows = list(rows)
    widths = [len(str(header)) for header in headers]
    string_rows = []
    for row in rows:
        string_row = [str(cell) for cell in row]
        string_rows.append(string_row)
        for index, cell in enumerate(string_row):
            if index < len(widths):
                widths[index] = max(widths[index], len(cell))

    def render(row: Sequence[str]) -> str:
        return "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)).rstrip()

    lines = [render([str(h) for h in headers]), "  ".join("-" * w for w in widths)]
    lines.extend(render(row) for row in string_rows)
    if not rows:
        lines.append("(no records found)")
    return "\n".join(lines)
