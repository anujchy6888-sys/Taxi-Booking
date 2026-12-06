"""Populate the database with sample users and bookings for the demo/video.

    python seed_demo.py
    python seed_demo.py --db path/to/other.db
"""

from __future__ import annotations

import argparse

from taxi_booking.config import DEFAULT_DB_PATH
from taxi_booking.demo_data import seed_demo
from taxi_booking.services import TaxiSystem


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed demo data")
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="SQLite database file")
    args = parser.parse_args()

    system = TaxiSystem(args.db)
    try:
        seed_demo(system)
    finally:
        system.close()
    print("Demo data ready. Accounts: admin/admin123, alice/alice123, "
          "bob/bob123, driver1/driver123, driver2/driver123")


if __name__ == "__main__":
    main()
