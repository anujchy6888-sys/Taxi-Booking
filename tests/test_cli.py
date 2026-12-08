"""End-to-end tests that drive the text menu exactly as a user would."""

from __future__ import annotations

import tempfile
import unittest
from datetime import date, timedelta
from io import StringIO
from pathlib import Path

from taxi_booking.cli import CLI
from taxi_booking.services import TaxiSystem


class CLITests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "cli.db"
        self.system = TaxiSystem(str(self.db_path))
        self.tomorrow = (date.today() + timedelta(days=1)).isoformat()

    def tearDown(self) -> None:
        self.system.close()
        self.tmp.cleanup()

    def run_script(self, script: list[str]) -> str:
        inputs = iter(script)
        output = StringIO()
        CLI(self.system, input_fn=lambda _: next(inputs), output=output).run()
        return output.getvalue()

    def test_register_login_book_and_view(self) -> None:
        output = self.run_script(
            [
                "1", "Test Customer", "5 High Street", "7123456789",
                "customer@test.com", "testcustomer", "password1",
                "2", "testcustomer", "password1",
                "1", "Home", "Station", self.tomorrow, "10:00", "60",
                "2", "6", "5",
            ]
        )
        self.assertIn("Registered successfully", output)
        self.assertIn("Welcome, Test Customer!", output)
        self.assertIn("Booking #1 created", output)
        self.assertIn("Station", output)
        self.assertIn("Thank you for using City Taxis", output)

    def test_admin_assigns_driver_through_menu(self) -> None:
        customer = self.system.auth.register_customer(
            username="customera", password="password1", full_name="A Customer",
            address="A Road", phone="7123456701", email="a@test.com",
        )
        driver = self.system.auth.create_driver(
            username="drivera", password="password1", full_name="A Driver"
        )
        self.system.bookings.create_booking(
            customer_id=customer.id, pickup="Home", dropoff="Work",
            date_value=self.tomorrow, time_value="09:00",
        )
        output = self.run_script(
            [
                "4", "admin", "admin123",
                "1",                 # view all bookings
                "2", "1", str(driver.id),  # assign driver to booking 1
                "1",                 # confirm assignment in listing
                "8", "5",
            ]
        )
        self.assertIn("A Driver", output)
        self.assertIn("assigned to A Driver successfully", output)
        booking = self.system.repository.get_booking(1)
        self.assertEqual(booking.driver_id, driver.id)  # type: ignore[union-attr]

    def test_driver_views_only_assigned_trips_through_menu(self) -> None:
        customer = self.system.auth.register_customer(
            username="customerb", password="password1", full_name="B Customer",
            address="B Road", phone="7123456702", email="b@test.com",
        )
        driver = self.system.auth.create_driver(
            username="driverb", password="password1", full_name="B Driver"
        )
        booking = self.system.bookings.create_booking(
            customer_id=customer.id, pickup="Home", dropoff="Airport",
            date_value=self.tomorrow, time_value="12:00",
        )
        self.system.assignments.assign_driver(
            booking_id=booking.id, driver_id=driver.id
        )
        output = self.run_script(["3", "driverb", "password1", "1", "3", "5"])
        self.assertIn("Welcome, B Driver!", output)
        self.assertIn("Airport", output)

    def test_invalid_menu_choice_is_rejected(self) -> None:
        output = self.run_script(["9", "x", "5"])
        self.assertIn("Please choose one of", output)
        self.assertIn("Goodbye", output)

    def test_gui_module_is_importable(self) -> None:
        from taxi_booking.gui import TaxiApp, TaxiSystem as SystemAlias

        self.assertTrue(callable(TaxiApp))
        self.assertIs(SystemAlias, TaxiSystem)


if __name__ == "__main__":
    unittest.main()
