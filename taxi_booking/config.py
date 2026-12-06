"""Application-wide configuration constants."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "taxi_booking.db"

DEFAULT_ADMIN_USERNAME = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
DEFAULT_ADMIN_NAME = "System Administrator"

# A trip is assumed to last 60 minutes unless a different duration is supplied.
DEFAULT_TRIP_DURATION_MINUTES = 60
MIN_TRIP_DURATION_MINUTES = 15
MAX_TRIP_DURATION_MINUTES = 480

# Extra minutes added after a trip before the same driver can take another one.
TURNAROUND_MINUTES = 0
