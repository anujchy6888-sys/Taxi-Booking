"""Launch the optional Tkinter GUI.

    python run_gui.py
    python run_gui.py --db path/to/other.db
"""

from __future__ import annotations

import argparse

from taxi_booking.config import DEFAULT_DB_PATH
from taxi_booking.gui import launch
from taxi_booking.services import TaxiSystem


def main() -> None:
    parser = argparse.ArgumentParser(description="City Taxi Booking System (GUI)")
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="SQLite database file")
    args = parser.parse_args()

    system = TaxiSystem(args.db)
    try:
        launch(system)
    finally:
        system.close()


if __name__ == "__main__":
    main()
