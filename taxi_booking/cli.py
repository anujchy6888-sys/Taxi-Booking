"""Text-based menu required by the assignment brief.

All user interaction goes through ``_input`` / ``display`` so the whole menu can
be driven by a script in tests.
"""

from __future__ import annotations

import re
import sys
from typing import Callable, Sequence, TextIO

from .config import DEFAULT_TRIP_DURATION_MINUTES
from .errors import TaxiError
from .models import BookingStatus, Role, User
from .services import TaxiSystem
from .utils import format_table


class CLI:
    def __init__(
        self,
        system: TaxiSystem,
        input_fn: Callable[[str], str] | None = None,
        output: TextIO | None = None,
    ) -> None:
        self.system = system
        self._input = input_fn or input
        self._output = output or sys.stdout
        self.current_user: User | None = None

    # ------------------------------------------------------------- I/O helpers
    def display(self, message: str = "") -> None:
        print(message, file=self._output)

    def prompt(self, message: str, default: str | None = None) -> str:
        """Ask for non-empty input; Enter accepts an optional default."""
        suffix = f" [{default}]" if default not in (None, "") else ""
        while True:
            value = self._input(f"{message}{suffix}: ").strip()
            if value:
                return value
            if default is not None:
                return default
            self.display("  ! Please enter a value.")

    def prompt_int(self, message: str, default: str | None = None) -> int:
        while True:
            value = self.prompt(message, default)
            try:
                return int(value)
            except ValueError:
                self.display("  ! Please enter a whole number.")

    def prompt_phone(self, message: str, default: str | None = None) -> str:
        while True:
            value = self.prompt(message, default)
            if not value:
                return value
            if value.isdigit() and len(value) == 10:
                return value
            self.display("  ! Phone number must contain exactly 10 digits.")

    def prompt_email(self, message: str, default: str | None = None) -> str:
        pattern = r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
        while True:
            value = self.prompt(message, default)
            if not value:
                return value
            if re.fullmatch(pattern, value):
                return value
            self.display("  ! Please enter a valid email address.")

    def confirm(self, message: str) -> bool:
        while True:
            value = self._input(f"{message} (y/n): ").strip().lower()
            if value in ("y", "yes"):
                return True
            if value in ("n", "no"):
                return False
            self.display("  ! Please answer 'y' or 'n'.")

    def menu(self, title: str, options: Sequence[tuple[str, str]]) -> str:
        self.display()
        self.display("=" * 60)
        self.display(title)
        self.display("=" * 60)
        for key, label in options:
            self.display(f"  {key}. {label}")
        keys = {key for key, _ in options}
        while True:
            choice = self._input("Select an option: ").strip()
            if choice in keys:
                return choice
            self.display("  ! Please choose one of: " + ", ".join(sorted(keys)))

    @staticmethod
    def _booking_rows(bookings) -> list[tuple[object, ...]]:
        return [
            (
                b.id,
                b.date.isoformat(),
                b.time.strftime("%H:%M"),
                f"{b.duration_minutes}m",
                b.customer_name,
                b.driver_name or "-",
                b.pickup,
                b.dropoff,
                str(b.status),
            )
            for b in bookings
        ]

    _BOOKING_HEADERS = (
        "ID",
        "Date",
        "Time",
        "Len",
        "Customer",
        "Driver",
        "From",
        "To",
        "Status",
    )

    def show_bookings(self, bookings, empty_message: str = "") -> None:
        if not bookings:
            self.display(empty_message or "No bookings to show.")
        else:
            self.display(format_table(self._BOOKING_HEADERS, self._booking_rows(bookings)))

    # -------------------------------------------------------------- main flow
    def run(self) -> None:
        self.display("Welcome to the City Taxi Booking System")
        try:
            while True:
                choice = self.menu(
                    "MAIN MENU",
                    [
                        ("1", "Register as a customer"),
                        ("2", "Customer login"),
                        ("3", "Driver login"),
                        ("4", "Administrator login"),
                        ("5", "Exit"),
                    ],
                )
                handlers = {
                    "1": self.register_customer,
                    "2": self.login_customer,
                    "3": self.login_driver,
                    "4": self.login_admin,
                    "5": self.quit,
                }
                handlers[choice]()
                if not self.current_user and choice == "5":
                    break
        except (EOFError, KeyboardInterrupt):
            self.display("\nSession ended. Goodbye!")

    def quit(self) -> None:
        self.display("Thank you for using City Taxis. Goodbye!")
        self.current_user = None

    # ------------------------------------------------------------------ login
    def register_customer(self) -> None:
        self.display("\n-- Customer registration --")
        try:
            user = self.system.auth.register_customer(
                full_name=self.prompt("Full name"),
                address=self.prompt("Address"),
                phone=self.prompt_phone("Phone number"),
                email=self.prompt_email("Email address"),
                username=self.prompt("Choose a username"),
                password=self.prompt("Choose a password (min 6 characters)"),
            )
        except TaxiError as exc:
            self.display(f"Error: {exc}")
            return
        self.display(f"Registered successfully. You can now log in as {user.username}.")

    def _login(self, role: Role) -> None:
        self.display(f"\n-- {role} login --")
        try:
            user = self.system.auth.authenticate(
                self.prompt("Username"), self.prompt("Password")
            )
            if user.role != role:
                raise TaxiError(f"This login is for {str(role).lower()} accounts only.")
        except TaxiError as exc:
            self.display(f"Error: {exc}")
            return
        self.current_user = user
        self.display(f"Welcome, {user.full_name}!")
        {
            Role.CUSTOMER: self.customer_menu,
            Role.DRIVER: self.driver_menu,
            Role.ADMIN: self.admin_menu,
        }[role]()

    def login_customer(self) -> None:
        self._login(Role.CUSTOMER)

    def login_driver(self) -> None:
        self._login(Role.DRIVER)

    def login_admin(self) -> None:
        self._login(Role.ADMIN)

    def logout(self) -> None:
        self.display(f"Goodbye, {self.current_user.full_name}.")  # type: ignore[union-attr]
        self.current_user = None

    def change_password(self) -> None:
        try:
            self.system.auth.change_password(
                self.current_user,  # type: ignore[arg-type]
                self.prompt("New password (min 6 characters)"),
            )
        except TaxiError as exc:
            self.display(f"Error: {exc}")
            return
        self.display("Password changed successfully.")

    def _show_overview(self) -> None:
        """One-line context summary shown when a role menu opens."""
        user = self.current_user
        if user is None:
            return
        if user.is_customer:
            bookings = self.system.bookings.list_customer_bookings(user.id)  # type: ignore[arg-type]
            pending = sum(1 for b in bookings if b.status == BookingStatus.PENDING)
            self.display(
                f"Your overview: {len(bookings)} booking(s), "
                f"{pending} awaiting a driver."
            )
        elif user.is_driver:
            trips = self.system.bookings.list_driver_trips(user.id)  # type: ignore[arg-type]
            self.display(f"Your overview: {len(trips)} assigned trip(s).")
        elif user.is_admin:
            bookings = self.system.bookings.list_all_bookings()
            pending = sum(1 for b in bookings if b.status == BookingStatus.PENDING)
            drivers = len(self.system.assignments.list_drivers())
            self.display(
                f"System overview: {len(bookings)} booking(s), {pending} pending, "
                f"{drivers} driver(s)."
            )

    # --------------------------------------------------------------- customer
    def customer_menu(self) -> None:
        self._show_overview()
        while self.current_user:
            choice = self.menu(
                "CUSTOMER MENU",
                [
                    ("1", "Book a taxi"),
                    ("2", "View my bookings"),
                    ("3", "Update a booking"),
                    ("4", "Cancel a booking"),
                    ("5", "Change password"),
                    ("6", "Log out"),
                ],
            )
            actions = {
                "1": self.book_taxi,
                "2": self.view_my_bookings,
                "3": self.update_booking,
                "4": self.cancel_booking,
                "5": self.change_password,
                "6": self.logout,
            }
            actions[choice]()

    def book_taxi(self) -> None:
        self.display("\n-- Book a taxi --")
        try:
            booking = self.system.bookings.create_booking(
                customer_id=self.current_user.id,  # type: ignore[union-attr]
                pickup=self.prompt("Pickup location"),
                dropoff=self.prompt("Drop-off location"),
                date_value=self.prompt("Date (YYYY-MM-DD)"),
                time_value=self.prompt("Time (HH:MM)"),
                duration=self.prompt(
                    "Estimated duration in minutes", str(DEFAULT_TRIP_DURATION_MINUTES)
                ),
            )
        except TaxiError as exc:
            self.display(f"Error: {exc}")
            return
        self.display(
            f"Booking #{booking.id} created. Status: {booking.status}. "
            "An administrator will assign a driver."
        )

    def view_my_bookings(self) -> None:
        bookings = self.system.bookings.list_customer_bookings(
            self.current_user.id  # type: ignore[union-attr]
        )
        self.show_bookings(bookings, "You have no bookings yet.")

    def update_booking(self) -> None:
        self.display("\n-- Update a booking --")
        self.view_my_bookings()
        try:
            booking_id = self.prompt_int("Booking ID to update")
            booking = next(
                (
                    b
                    for b in self.system.bookings.list_customer_bookings(
                        self.current_user.id  # type: ignore[union-attr]
                    )
                    if b.id == booking_id
                ),
                None,
            )
            if booking is None:
                self.display("Error: that booking ID is not one of your bookings.")
                return
            updated = self.system.bookings.update_booking(
                customer_id=self.current_user.id,  # type: ignore[union-attr]
                booking_id=booking_id,
                pickup=self.prompt("New pickup location", booking.pickup),
                dropoff=self.prompt("New drop-off location", booking.dropoff),
                date_value=self.prompt("New date (YYYY-MM-DD)", booking.date.isoformat()),
                time_value=self.prompt("New time (HH:MM)", booking.time.strftime("%H:%M")),
                duration=self.prompt(
                    "New duration in minutes", str(booking.duration_minutes)
                ),
            )
        except TaxiError as exc:
            self.display(f"Error: {exc}")
            return
        self.display(f"Booking #{updated.id} updated successfully.")

    def cancel_booking(self) -> None:
        self.display("\n-- Cancel a booking --")
        self.view_my_bookings()
        booking_id = self.prompt_int("Booking ID to cancel")
        if not self.confirm(f"Cancel booking #{booking_id}?"):
            self.display("Cancellation abandoned.")
            return
        try:
            self.system.bookings.cancel_booking(
                customer_id=self.current_user.id,  # type: ignore[union-attr]
                booking_id=booking_id,
            )
        except TaxiError as exc:
            self.display(f"Error: {exc}")
            return
        self.display(f"Booking #{booking_id} has been cancelled.")

    # ------------------------------------------------------------------ driver
    def driver_menu(self) -> None:
        self._show_overview()
        while self.current_user:
            choice = self.menu(
                "DRIVER MENU",
                [
                    ("1", "View my assigned trips"),
                    ("2", "Change password"),
                    ("3", "Log out"),
                ],
            )
            actions = {
                "1": self.view_assigned_trips,
                "2": self.change_password,
                "3": self.logout,
            }
            actions[choice]()

    def view_assigned_trips(self) -> None:
        trips = self.system.bookings.list_driver_trips(
            self.current_user.id  # type: ignore[union-attr]
        )
        self.show_bookings(trips, "You have no assigned trips yet.")

    # ------------------------------------------------------------------- admin
    def admin_menu(self) -> None:
        self._show_overview()
        while self.current_user:
            choice = self.menu(
                "ADMINISTRATOR MENU",
                [
                    ("1", "View all bookings"),
                    ("2", "Assign a driver to a booking"),
                    ("3", "Unassign a driver"),
                    ("4", "List available drivers for a booking"),
                    ("5", "Mark a booking complete"),
                    ("6", "Create a driver account"),
                    ("7", "Change password"),
                    ("8", "Log out"),
                ],
            )
            actions = {
                "1": self.view_all_bookings,
                "2": self.assign_driver,
                "3": self.unassign_driver,
                "4": self.list_available_drivers,
                "5": self.mark_complete,
                "6": self.create_driver,
                "7": self.change_password,
                "8": self.logout,
            }
            actions[choice]()

    def view_all_bookings(self) -> None:
        self.show_bookings(self.system.bookings.list_all_bookings(), "No bookings yet.")

    def assign_driver(self) -> None:
        self.display("\n-- Assign a driver --")
        pending = self.system.assignments.list_pending_bookings()
        self.show_bookings(pending, "There are no pending bookings.")
        if not pending:
            return
        try:
            booking_id = self.prompt_int("Booking ID")
            drivers = self.system.assignments.list_drivers()
            self.display(
                format_table(
                    ("Driver ID", "Name", "Username", "Phone"),
                    [(d.id, d.full_name, d.username, d.phone) for d in drivers],
                )
            )
            driver_id = self.prompt_int("Driver ID to assign")
            booking = self.system.assignments.assign_driver(
                booking_id=booking_id, driver_id=driver_id
            )
        except TaxiError as exc:
            self.display(f"Error: {exc}")
            return
        self.display(
            f"Booking #{booking.id} assigned to {booking.driver_name} successfully."
        )

    def unassign_driver(self) -> None:
        self.display("\n-- Unassign a driver --")
        booking_id = self.prompt_int("Booking ID")
        try:
            self.system.assignments.unassign_driver(booking_id)
        except TaxiError as exc:
            self.display(f"Error: {exc}")
            return
        self.display(f"Driver unassigned from booking #{booking_id}.")

    def list_available_drivers(self) -> None:
        booking_id = self.prompt_int("Booking ID")
        try:
            drivers = self.system.assignments.available_drivers(booking_id)
        except TaxiError as exc:
            self.display(f"Error: {exc}")
            return
        self.display(
            format_table(
                ("Driver ID", "Name", "Username"),
                [(d.id, d.full_name, d.username) for d in drivers],
            )
            if drivers
            else "No drivers are free for this booking."
        )

    def mark_complete(self) -> None:
        booking_id = self.prompt_int("Booking ID")
        try:
            self.system.assignments.mark_completed(booking_id)
        except TaxiError as exc:
            self.display(f"Error: {exc}")
            return
        self.display(f"Booking #{booking_id} marked as completed.")

    def create_driver(self) -> None:
        self.display("\n-- Create a driver account --")
        try:
            driver = self.system.auth.create_driver(
                username=self.prompt("Username"),
                password=self.prompt("Password (min 6 characters)"),
                full_name=self.prompt("Full name"),
                phone=self.prompt_phone("Phone number", ""),
                email=self.prompt_email("Email address", ""),
            )
        except TaxiError as exc:
            self.display(f"Error: {exc}")
            return
        self.display(f"Driver account '{driver.username}' created (ID {driver.id}).")
