"""Run the whole test suite and save a UTF-8 log for the assignment report.

    python tests/run_tests.py
    python tests/run_tests.py --output docs/TEST_LOG.txt
"""

from __future__ import annotations

import argparse
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Tee:
    """Write to the console and a log file at the same time."""

    def __init__(self, *streams) -> None:
        self.streams = streams

    def write(self, text: str) -> None:
        for stream in self.streams:
            stream.write(text)

    def flush(self) -> None:
        for stream in self.streams:
            stream.flush()


def main() -> int:
    parser = argparse.ArgumentParser(description="Run tests and save the log")
    parser.add_argument(
        "--output", default=str(PROJECT_ROOT / "docs" / "TEST_LOG.txt")
    )
    args = parser.parse_args()

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    suite = unittest.defaultTestLoader.discover(
        str(PROJECT_ROOT / "tests"), top_level_dir=str(PROJECT_ROOT)
    )
    with output_path.open("w", encoding="utf-8") as log:
        log.write("CiS093-1 Taxi Booking System - automated test evidence\n")
        log.write("Command: python tests/run_tests.py\n")
        log.write("=" * 70 + "\n\n")
        runner = unittest.TextTestRunner(stream=Tee(sys.stdout, log), verbosity=2)
        result = runner.run(suite)
        log.write("\n" + "=" * 70 + "\n")
        log.write(
            f"RESULT: {result.testsRun} tests run, "
            f"{len(result.failures)} failures, {len(result.errors)} errors\n"
        )
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
