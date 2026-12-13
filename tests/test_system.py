"""Service-level tests covering all requirements in the assignment brief."""

from __future__ import annotations

import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from taxi_booking.errors import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    NotFoundError,
    ValidationError,
)
from taxi_booking.models import BookingStatus, Role, User
from taxi_booking.services import TaxiSystem


class TaxiSystemTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test.db"
        self.system = TaxiSystem(str(self.db_path))
        self.tomorrow = date.today() + timedelta(days=1)
        self.later = date.today() + timedelta(days=2)

    def tearDown(self) -> None:
        self.system.close()
        self.tmp.cleanup()

    # --------------------------------------------------------------- fixtures
    def make_customer(self, username: str = "customer1") -> User:
        return self.system.auth.register_customer(
            username=username,
            password="password1",
            full_name=f"{username.title()} Customer",
            address="1 Test Street",
            phone="7123456789",
            email=f"{username}@example.com",
        )

    def make_driver(self, username: str = "driver1") -> User:
        return self.system.auth.create_driver(
            username=username,
            password="password1",
            full_name=f"{username.title()} Driver",
            phone="7987654321",
            email=f"{username}@example.com",
        )

    def make_booking(
        self,
        customer: User,
        *,
        day: date | None = None,
        start: str = "09:00",
        duration: int = 60,
    ):
        return self.system.bookings.create_booking(
            customer_id=customer.id,  # type: ignore[arg-type]
            pickup="Pickup Road",
            dropoff="Dropoff Avenue",
            date_value=(day or self.tomorrow).isoformat(),
            time_value=start,
            duration=duration,
        )

    # ------------------------------------------------------------ login / auth
    def test_default_admin_can_login(self) -> None:
        admin = self.system.auth.authenticate("admin", "admin123")
        self.assertEqual(admin.role, Role.ADMIN)
        self.assertTrue(admin.is_admin)

    def test_customer_registration_and_login(self) -> None:
        customer = self.make_customer()
        self.assertEqual(customer.role, Role.CUSTOMER)
        self.assertEqual(customer.address, "1 Test Street")
        logged_in = self.system.auth.authenticate("customer1", "password1")
        self.assertEqual(logged_in.id, customer.id)
        with self.assertRaises(AuthenticationError):
            self.system.auth.authenticate("customer1", "wrongpassword")
        with self.assertRaises(AuthenticationError):
            self.system.auth.authenticate("nobody", "password1")

    def test_driver_login(self) -> None:
        driver = self.make_driver()
        logged_in = self.system.auth.authenticate("driver1", "password1")
        self.assertEqual(logged_in.id, driver.id)
        self.assertTrue(logged_in.is_driver)

    def test_duplicate_username_rejected(self) -> None:
        self.make_customer("sameuser")
        with self.assertRaises(ValidationError):
            self.make_driver("sameuser")

    def test_customer_contact_validation(self) -> None:
        with self.assertRaises(ValidationError):
            self.system.auth.register_customer(
                username="badphone", password="password1", full_name="Bad Phone",
                address="1 Test Street", phone="12345", email="valid@example.com",
            )
        invalid_emails = (
            "invalid-email",
            "name@",
            "@example.com",
            "name@example",
            "name@example..com",
            ".name@example.com",
            "name.@example.com",
            "name@-example.com",
            "name@example-.com",
        )
        for index, email in enumerate(invalid_emails):
            with self.subTest(email=email):
                with self.assertRaises(ValidationError):
                    self.system.auth.register_customer(
                        username=f"bademail{index}",
                        password="password1",
                        full_name="Bad Email",
                        address="1 Test Street",
                        phone="7123456789",
                        email=email,
                    )

    def test_password_change(self) -> None:
        customer = self.make_customer()
        self.system.auth.change_password(customer, "newpassword")
        with self.assertRaises(AuthenticationError):
            self.system.auth.authenticate("customer1", "password1")
        self.assertEqual(
            self.system.auth.authenticate("customer1", "newpassword").id, customer.id
        )

    def test_passwords_are_not_stored_in_plain_text(self) -> None:
        customer = self.make_customer()
        self.assertNotEqual(customer.password_hash, "password1")
        self.assertTrue(customer.salt)

    # --------------------------------------------------------------- bookings
    def test_customer_can_book_view_update_and_cancel(self) -> None:
        customer = self.make_customer()
        booking = self.make_booking(customer, start="10:00")
        self.assertEqual(booking.status, BookingStatus.PENDING)
        self.assertEqual(len(self.system.bookings.list_customer_bookings(customer.id)), 1)

        updated = self.system.bookings.update_booking(
            customer_id=customer.id, booking_id=booking.id, pickup="New Pickup",
            time_value="11:30",
        )
        self.assertEqual(updated.pickup, "New Pickup")
        self.assertEqual(updated.time.strftime("%H:%M"), "11:30")

        cancelled = self.system.bookings.cancel_booking(
            customer_id=customer.id, booking_id=booking.id
        )
        self.assertEqual(cancelled.status, BookingStatus.CANCELLED)
        with self.assertRaises(ValidationError):
            self.system.bookings.cancel_booking(
                customer_id=customer.id, booking_id=booking.id
            )
        with self.assertRaises(ValidationError):
            self.system.bookings.update_booking(
                customer_id=customer.id, booking_id=booking.id, pickup="Again"
            )

    def test_booking_validation(self) -> None:
        customer = self.make_customer()
        with self.assertRaises(ValidationError):
            self.make_booking(customer, start="not-a-time")
        with self.assertRaises(ValidationError):
            self.make_booking(customer, day=date.today() - timedelta(days=1))
        with self.assertRaises(ValidationError):
            self.make_booking(customer, duration=5)
        with self.assertRaises(ValidationError):
            self.system.bookings.create_booking(
                customer_id=customer.id, pickup="", dropoff="B",
                date_value=self.tomorrow.isoformat(), time_value="09:00",
            )

    def test_customer_cannot_change_another_customers_booking(self) -> None:
        owner = self.make_customer("owner")
        other = self.make_customer("other")
        booking = self.make_booking(owner)
        with self.assertRaises(AuthorizationError):
            self.system.bookings.cancel_booking(
                customer_id=other.id, booking_id=booking.id
            )
        with self.assertRaises(NotFoundError):
            self.system.bookings.cancel_booking(
                customer_id=owner.id, booking_id=9999
            )

    # -------------------------------------------------------------- assignment
    def test_admin_assigns_driver_and_driver_sees_trip(self) -> None:
        customer = self.make_customer()
        driver = self.make_driver()
        other_driver = self.make_driver("driver2")
        booking = self.make_booking(customer)

        admin_bookings = self.system.bookings.list_all_bookings()
        self.assertEqual(len(admin_bookings), 1)
        assigned = self.system.assignments.assign_driver(
            booking_id=booking.id, driver_id=driver.id
        )
        self.assertEqual(assigned.status, BookingStatus.ASSIGNED)
        self.assertEqual(assigned.driver_id, driver.id)
        trips = self.system.bookings.list_driver_trips(driver.id)
        self.assertEqual([trip.id for trip in trips], [booking.id])
        self.assertEqual(self.system.bookings.list_driver_trips(other_driver.id), [])

    def test_overlapping_trips_are_rejected(self) -> None:
        customer = self.make_customer()
        driver = self.make_driver()
        other_driver = self.make_driver("driver2")
        first = self.make_booking(customer, start="09:00", duration=60)
        overlapping = self.make_booking(customer, start="09:30", duration=60)
        self.system.assignments.assign_driver(
            booking_id=first.id, driver_id=driver.id
        )
        with self.assertRaises(ConflictError):
            self.system.assignments.assign_driver(
                booking_id=overlapping.id, driver_id=driver.id
            )
        self.assertNotIn(driver, self.system.assignments.available_drivers(overlapping.id))
        # A different driver can take the trip.
        self.system.assignments.assign_driver(
            booking_id=overlapping.id, driver_id=other_driver.id
        )

    def test_back_to_back_trips_are_allowed(self) -> None:
        customer = self.make_customer()
        driver = self.make_driver()
        first = self.make_booking(customer, start="09:00", duration=60)
        second = self.make_booking(customer, start="10:00", duration=60)
        self.system.assignments.assign_driver(booking_id=first.id, driver_id=driver.id)
        self.system.assignments.assign_driver(booking_id=second.id, driver_id=driver.id)
        self.assertEqual(len(self.system.bookings.list_driver_trips(driver.id)), 2)

    def test_trips_on_different_days_are_allowed(self) -> None:
        customer = self.make_customer()
        driver = self.make_driver()
        first = self.make_booking(customer, day=self.tomorrow, start="09:00")
        second = self.make_booking(customer, day=self.later, start="09:00")
        self.system.assignments.assign_driver(booking_id=first.id, driver_id=driver.id)
        self.system.assignments.assign_driver(booking_id=second.id, driver_id=driver.id)

    def test_cancelled_trip_frees_the_driver(self) -> None:
        customer = self.make_customer()
        driver = self.make_driver()
        first = self.make_booking(customer, start="09:00")
        second = self.make_booking(customer, start="09:30")
        self.system.assignments.assign_driver(booking_id=first.id, driver_id=driver.id)
        self.system.bookings.cancel_booking(
            customer_id=customer.id, booking_id=first.id
        )
        self.system.assignments.assign_driver(booking_id=second.id, driver_id=driver.id)

    def test_updating_assigned_trip_cannot_create_overlap(self) -> None:
        customer = self.make_customer()
        driver1 = self.make_driver("driver1")
        first = self.make_booking(customer, start="09:00")
        second = self.make_booking(customer, start="13:00")
        self.system.assignments.assign_driver(booking_id=first.id, driver_id=driver1.id)
        self.system.assignments.assign_driver(booking_id=second.id, driver_id=driver1.id)
        with self.assertRaises(ConflictError):
            self.system.bookings.update_booking(
                customer_id=customer.id, booking_id=second.id, time_value="09:30"
            )

    def test_unassign_and_complete(self) -> None:
        customer = self.make_customer()
        driver = self.make_driver()
        booking = self.make_booking(customer)
        self.system.assignments.assign_driver(booking_id=booking.id, driver_id=driver.id)
        unassigned = self.system.assignments.unassign_driver(booking.id)
        self.assertIsNone(unassigned.driver_id)
        self.assertEqual(unassigned.status, BookingStatus.PENDING)
        self.system.assignments.assign_driver(booking_id=booking.id, driver_id=driver.id)
        completed = self.system.assignments.mark_completed(booking.id)
        self.assertEqual(completed.status, BookingStatus.COMPLETED)
        with self.assertRaises(ValidationError):
            self.system.assignments.assign_driver(
                booking_id=booking.id, driver_id=driver.id
            )

    def test_cancelled_booking_cannot_be_assigned(self) -> None:
        customer = self.make_customer()
        driver = self.make_driver()
        booking = self.make_booking(customer)
        self.system.bookings.cancel_booking(
            customer_id=customer.id, booking_id=booking.id
        )
        with self.assertRaises(ValidationError):
            self.system.assignments.assign_driver(
                booking_id=booking.id, driver_id=driver.id
            )

    # -------------------------------------------------------------- persistence
    def test_data_persists_after_restart(self) -> None:
        customer = self.make_customer()
        driver = self.make_driver()
        booking = self.make_booking(customer)
        self.system.assignments.assign_driver(booking_id=booking.id, driver_id=driver.id)
        self.system.close()

        reopened = TaxiSystem(str(self.db_path))
        try:
            found_customer = reopened.auth.authenticate("customer1", "password1")
            self.assertEqual(found_customer.id, customer.id)
            saved = reopened.repository.get_booking(booking.id)
            self.assertIsNotNone(saved)
            self.assertEqual(saved.status, BookingStatus.ASSIGNED)  # type: ignore[union-attr]
            self.assertEqual(saved.driver_id, driver.id)  # type: ignore[union-attr]
        finally:
            reopened.close()


if __name__ == "__main__":
    unittest.main()
