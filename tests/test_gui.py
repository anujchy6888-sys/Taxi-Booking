"""Smoke and interaction tests for the GUI (no event loop, no window shown)."""

from __future__ import annotations

import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from tkinter import Label, TclError, Toplevel, ttk

from taxi_booking.errors import TaxiError
from taxi_booking.services import TaxiSystem


def find_widget(parent, widget_type, predicate=lambda _widget: True):
    """Find a nested widget in a Tk widget tree."""
    for child in parent.winfo_children():
        if isinstance(child, widget_type) and predicate(child):
            return child
        found = find_widget(child, widget_type, predicate)
        if found is not None:
            return found
    return None


class GUITests(unittest.TestCase):
    def setUp(self) -> None:
        try:
            import tkinter as tk

            self.root = tk.Tk()
            self.root.withdraw()
        except (ImportError, TclError) as exc:
            self.skipTest(f"Tkinter display unavailable: {exc}")
        self.tmp = tempfile.TemporaryDirectory()
        self.system = TaxiSystem(str(Path(self.tmp.name) / "gui.db"))

    def tearDown(self) -> None:
        for child in list(self.root.winfo_children()):
            if isinstance(child, Toplevel):
                child.destroy()
        self.system.close()
        self.tmp.cleanup()
        self.root.destroy()

    def _users(self):
        customer = self.system.auth.register_customer(
            username="gui_customer", password="password1", full_name="GUI Customer",
            address="1 Road", phone="7123456700", email="gui@example.com",
        )
        driver = self.system.auth.create_driver(
            username="gui_driver", password="password1", full_name="GUI Driver"
        )
        return customer, driver

    def test_all_role_screens_build(self) -> None:
        from taxi_booking.gui import TaxiApp

        customer, driver = self._users()
        app = TaxiApp(self.root, self.system)

        # The login screen is rendered when the app is constructed.
        self.assertGreater(len(app.body.winfo_children()), 0)

        app.user = customer
        app.show_customer_screen()
        self.assertEqual(len(app.customer_tree["columns"]), 8)
        self.assertEqual(app.submit_button.cget("text"), "Book taxi")

        app.user = driver
        app.show_driver_screen()
        self.assertEqual(len(app.driver_tree["columns"]), 8)

        app.user = self.system.auth.authenticate("admin", "admin123")
        app.show_admin_screen()
        self.assertEqual(len(app.admin_tree["columns"]), 8)

        app.show_login()
        self.assertIsNone(app.user)
        self.assertIsNone(find_widget(
            app.body, Label,
            lambda widget: "CiS093-1" in str(widget.cget("text")),
        ))

    def test_dark_mode_text_and_primary_button_have_sufficient_contrast(self) -> None:
        from taxi_booking.gui import TaxiApp

        def luminance(color: str) -> float:
            channels = [
                int(color[index:index + 2], 16) / 255
                for index in (1, 3, 5)
            ]
            linear = [
                channel / 12.92 if channel <= 0.04045
                else ((channel + 0.055) / 1.055) ** 2.4
                for channel in channels
            ]
            return sum(value * weight for value, weight in zip(
                linear, (0.2126, 0.7152, 0.0722)
            ))

        def contrast(foreground: str, background: str) -> float:
            bright, dark = sorted(
                (luminance(foreground), luminance(background)), reverse=True
            )
            return (bright + 0.05) / (dark + 0.05)

        app = TaxiApp(self.root, self.system)
        app._toggle_theme()
        self.assertGreaterEqual(
            contrast(app.palette["primary"], app.palette["card"]), 4.5
        )
        for label in ("ROLE", "USERNAME", "PASSWORD"):
            widget = find_widget(
                app.body, Label,
                lambda candidate: candidate.cget("text") == label,
            )
            self.assertIsNotNone(widget)
            self.assertGreaterEqual(
                contrast(widget.cget("fg"), widget.cget("bg")), 4.5
            )
        style = ttk.Style(self.root)
        self.assertGreaterEqual(
            contrast("#FFFFFF", style.lookup("Primary.TButton", "background")),
            4.5,
        )
        for widget_style in ("TEntry", "TCombobox"):
            self.assertEqual(
                style.lookup(widget_style, "foreground"), app.palette["text"]
            )
            self.assertEqual(
                style.lookup(widget_style, "fieldbackground"), app.palette["card"]
            )
        self.assertEqual(
            style.lookup("TCombobox", "foreground", ("readonly",)),
            app.palette["text"],
        )

    def test_customer_can_book_through_gui_form(self) -> None:
        from taxi_booking.gui import TaxiApp

        customer, _driver = self._users()
        app = TaxiApp(self.root, self.system)
        app.user = customer
        app.show_customer_screen()

        app.booking_fields["pickup"].insert(0, "Home")
        app.booking_fields["dropoff"].insert(0, "Airport")
        app.booking_fields["date"].delete(0, "end")
        app.booking_fields["date"].insert(
            0, (date.today() + timedelta(days=1)).isoformat()
        )
        app.booking_fields["time"].delete(0, "end")
        app.booking_fields["time"].insert(0, "10:30")
        app._submit_booking()

        bookings = self.system.bookings.list_customer_bookings(customer.id)
        self.assertEqual(len(bookings), 1)
        self.assertEqual(bookings[0].pickup, "Home")
        self.assertEqual(len(app.customer_tree.get_children()), 1)

    def test_filters_and_theme_toggle(self) -> None:
        from taxi_booking.gui import TaxiApp

        customer, _driver = self._users()
        booking = self.system.bookings.create_booking(
            customer_id=customer.id, pickup="Unique Pickup", dropoff="Work",
            date_value=(date.today() + timedelta(days=1)).isoformat(),
            time_value="09:00",
        )
        app = TaxiApp(self.root, self.system)
        app.user = customer
        app.show_customer_screen()

        app.customer_search.set("Unique Pickup")
        app._apply_customer_filter()
        self.assertEqual(len(app.customer_tree.get_children()), 1)
        app.customer_status.set("Assigned")
        app._apply_customer_filter()
        self.assertEqual(len(app.customer_tree.get_children()), 0)
        self.assertEqual(booking.status.value, "PENDING")

        app._toggle_theme()
        self.assertTrue(app.dark_mode)
        self.assertEqual(len(app.customer_tree.get_children()), 1)

    def test_assignment_dialog_lists_free_and_busy_drivers(self) -> None:
        from taxi_booking.gui import DriverPicker

        customer, driver = self._users()
        other = self.system.auth.create_driver(
            username="busy_driver", password="password1", full_name="Busy Driver"
        )
        booking = self.system.bookings.create_booking(
            customer_id=customer.id, pickup="A", dropoff="B",
            date_value=(date.today() + timedelta(days=1)).isoformat(),
            time_value="09:00",
        )
        clash = self.system.bookings.create_booking(
            customer_id=customer.id, pickup="C", dropoff="D",
            date_value=(date.today() + timedelta(days=1)).isoformat(),
            time_value="09:30",
        )
        self.system.assignments.assign_driver(booking_id=booking.id,
                                              driver_id=other.id)

        assigned: list[int] = []
        dialog = DriverPicker(self.root, self.system, clash.id,
                              lambda driver_id: assigned.append(driver_id))
        tree = find_widget(dialog, ttk.Treeview)
        self.assertIsNotNone(tree)
        statuses = [tree.item(item, "values")[-1] for item in tree.get_children()]
        self.assertEqual(sorted(statuses), ["Busy", "Free"])
        self.assertEqual(len(dialog.driver_ids), 1)
        dialog.destroy()

    def test_completed_or_cancelled_booking_cannot_open_assignment_dialog(self) -> None:
        from taxi_booking.gui import TaxiApp

        customer, driver = self._users()
        booking = self.system.bookings.create_booking(
            customer_id=customer.id, pickup="A", dropoff="B",
            date_value=(date.today() + timedelta(days=1)).isoformat(),
            time_value="09:00",
        )
        self.system.bookings.cancel_booking(customer_id=customer.id,
                                            booking_id=booking.id)
        app = TaxiApp(self.root, self.system)
        app.user = self.system.auth.authenticate("admin", "admin123")
        app.show_admin_screen()
        app.admin_tree.selection_set(str(booking.id))
        app._assign_driver()
        self.assertFalse([c for c in self.root.winfo_children()
                          if isinstance(c, Toplevel)])
        self.assertIn("Only pending", app.status_var.get())

    def test_create_driver_dialog_reports_validation_errors(self) -> None:
        from taxi_booking.gui import CreateDriverDialog

        captured: list[dict[str, str]] = []

        def reject(values: dict[str, str]) -> None:
            captured.append(values)
            raise TaxiError("Username already taken.")

        dialog = CreateDriverDialog(self.root, reject)
        dialog.entries["username"].insert(0, "taken")
        submit = find_widget(
            dialog, ttk.Button, lambda widget: widget.cget("text") == "Create account"
        )
        self.assertIsNotNone(submit)
        submit.invoke()
        self.assertEqual(len(captured), 1)
        error_label = find_widget(
            dialog, Label,
            lambda widget: "already taken" in str(widget.cget("text")),
        )
        self.assertIsNotNone(error_label)
        dialog.destroy()


if __name__ == "__main__":
    unittest.main()
