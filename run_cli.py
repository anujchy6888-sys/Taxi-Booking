"""Launch the required text-based menu.

    python run_cli.py
    python run_cli.py --db path/to/other.db
"""

from __future__ import annotations

import argparse

from taxi_booking import __version__
from taxi_booking.cli import CLI
from taxi_booking.config import DEFAULT_DB_PATH
from taxi_booking.services import TaxiSystem


def main() -> None:
    parser = argparse.ArgumentParser(description="City Taxi Booking System (text menu)")
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="SQLite database file")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args()

    system = TaxiSystem(args.db)
    try:
        CLI(system).run()
    finally:
        system.close()


if __name__ == "__main__":
    main()
