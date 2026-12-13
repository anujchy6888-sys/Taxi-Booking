"""Optional Tkinter desktop GUI.

A polished, role-based dashboard built on the same service layer as the text
menu.  No business rules are duplicated here: every button calls a service.
"""

from __future__ import annotations

import tkinter as tk
from datetime import date, datetime, timedelta
from tkinter import messagebox, ttk
from typing import Callable

from .config import DEFAULT_TRIP_DURATION_MINUTES
from .errors import TaxiError, ValidationError
from .models import BookingStatus, Role, User
from .services import TaxiSystem
from .utils import valid_email

FONT = "Segoe UI"

PALETTES = {
    "light": {
        "bg": "#F1F5F9",
        "card": "#FFFFFF",
        "text": "#0F172A",
        "muted": "#64748B",
        "border": "#E2E8F0",
        "primary": "#2563EB",
        "primary_button": "#2563EB",
        "primary_dark": "#1D4ED8",
        "header": "#1E3A8A",
        "header_text": "#E0E7FF",
        "button_bg": "#FFFFFF",
        "success": "#15803D",
        "success_bg": "#DCFCE7",
        "warning": "#92400E",
        "warning_bg": "#FEF3C7",
        "info": "#3730A3",
        "info_bg": "#E0E7FF",
        "danger": "#B91C1C",
        "danger_bg": "#FEE2E2",
        "stripe": "#F8FAFC",
    },
    "dark": {
        "bg": "#0F172A",
        "card": "#1E293B",
        "text": "#E2E8F0",
        "muted": "#94A3B8",
        "border": "#334155",
        "primary": "#60A5FA",
        "primary_button": "#1D4ED8",
        "primary_dark": "#1E40AF",
        "header": "#172554",
        "header_text": "#BFDBFE",
        "button_bg": "#334155",
        "success": "#86EFAC",
        "success_bg": "#14532D",
        "warning": "#FDE68A",
        "warning_bg": "#78350F",
        "info": "#C7D2FE",
        "info_bg": "#312E81",
        "danger": "#FCA5A5",
        "danger_bg": "#7F1D1D",
        "stripe": "#253347",
    },
}


def _center_dialog(dialog: tk.Toplevel, parent: tk.Misc) -> None:
    dialog.update_idletasks()
    width = dialog.winfo_width()
    height = dialog.winfo_height()
    x = parent.winfo_rootx() + max(0, (parent.winfo_width() - width) // 2)
    y = parent.winfo_rooty() + max(0, (parent.winfo_height() - height) // 2)
    dialog.geometry(f"+{x}+{y}")


class DriverPicker(tk.Toplevel):
    """Assignment dialog showing every driver and why some are unavailable."""

    def __init__(self, parent: tk.Misc, system: TaxiSystem, booking_id: int,
                 on_assign: Callable[[int], None],
                 palette: dict[str, str] | None = None) -> None:
        super().__init__(parent)
        p = palette or PALETTES["light"]
        self.title("Assign a driver")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        self.configure(bg=p["card"])

        booking = system.repository.get_booking(booking_id)
        summary = (
            f"Booking #{booking_id}  •  {booking.date} at {booking.time:%H:%M}  •  "
            f"{booking.pickup} → {booking.dropoff}  •  {booking.duration_minutes} min"
            if booking else f"Booking #{booking_id}"
        )
        tk.Label(
            self, text="Choose a driver", font=(FONT, 15, "bold"),
            bg=p["card"], fg=p["text"],
        ).pack(anchor=tk.W, padx=18, pady=(16, 2))
        tk.Label(
            self, text=summary, font=(FONT, 9),
            bg=p["card"], fg=p["muted"],
        ).pack(anchor=tk.W, padx=18, pady=(0, 12))

        frame = tk.Frame(self, bg=p["card"])
        frame.pack(padx=18, pady=4)
        tree = ttk.Treeview(
            frame,
            columns=("id", "name", "username", "phone", "trips", "status"),
            show="headings",
            height=9,
        )
        for column, heading, width in zip(
            ("id", "name", "username", "phone", "trips", "status"),
            ("ID", "Name", "Username", "Phone", "Active trips", "Availability"),
            (50, 160, 130, 130, 100, 115),
        ):
            tree.heading(column, text=heading)
            tree.column(column, width=width, anchor=tk.W)
        tree.tag_configure("Free", background=p["success_bg"],
                           foreground=p["success"])
        tree.tag_configure("Busy", background=p["danger_bg"],
                           foreground=p["danger"])
        scrollbar = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.driver_ids: dict[str, int] = {}
        for driver in system.assignments.list_drivers():
            if driver.id is None:
                continue
            free = system.assignments.is_driver_available(booking_id, driver.id)
            trips = len(system.bookings.list_driver_trips(driver.id))
            item = tree.insert(
                "", tk.END,
                values=(
                    driver.id, driver.full_name, driver.username,
                    driver.phone or "-", trips, "Free" if free else "Busy",
                ),
                tags=("Free" if free else "Busy",),
            )
            if free:
                self.driver_ids[item] = driver.id

        error = tk.Label(
            self, text="", font=(FONT, 9), bg=p["card"],
            fg=p["danger"],
        )
        error.pack(anchor=tk.W, padx=18, pady=(8, 0))

        def confirm() -> None:
            selection = tree.selection()
            if not selection:
                error.config(text="Select a driver marked 'Free' first.")
                return
            item = selection[0]
            if item not in self.driver_ids:
                error.config(text="That driver has an overlapping trip.")
                return
            on_assign(self.driver_ids[item])
            self.destroy()

        buttons = tk.Frame(self, bg=p["card"])
        buttons.pack(pady=(10, 18))
        ttk.Button(buttons, text="Assign driver", style="Primary.TButton",
                   command=confirm).pack(side=tk.LEFT, padx=4)
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(
            side=tk.LEFT, padx=4
        )
        tree.bind("<Double-1>", lambda _event: confirm())
        _center_dialog(self, parent)


class CreateDriverDialog(tk.Toplevel):
    """Polished driver registration form with inline validation."""

    FIELDS = (
        ("Full name", "full_name", False),
        ("Username", "username", False),
        ("Password", "password", True),
        ("Phone", "phone", False),
        ("Email", "email", False),
    )

    def __init__(self, parent: tk.Misc,
                 on_create: Callable[[dict[str, str]], None],
                 palette: dict[str, str] | None = None) -> None:
        super().__init__(parent)
        self.title("Create driver account")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        palette = palette or PALETTES["light"]
        self.configure(bg=palette["card"])

        tk.Label(
            self, text="New driver", font=(FONT, 15, "bold"),
            bg=palette["card"], fg=palette["text"],
        ).pack(anchor=tk.W, padx=20, pady=(18, 2))
        tk.Label(
            self, text="Drivers can sign in and see their assigned trips.",
            font=(FONT, 9), bg=palette["card"], fg=palette["muted"],
        ).pack(anchor=tk.W, padx=20, pady=(0, 14))

        self.entries: dict[str, ttk.Entry] = {}
        for label_text, key, secret in self.FIELDS:
            row = tk.Frame(self, bg=palette["card"])
            row.pack(fill=tk.X, padx=20, pady=4)
            tk.Label(
                row, text=label_text, width=12, anchor=tk.W,
                font=(FONT, 10), bg=palette["card"], fg=palette["text"],
            ).pack(side=tk.LEFT)
            entry = ttk.Entry(row, width=26, show="*" if secret else None)
            entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
            self.entries[key] = entry

        show_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            self, text="Show password", variable=show_var,
            command=lambda: self.entries["password"].configure(
                show="" if show_var.get() else "*"
            ),
        ).pack(anchor=tk.W, padx=20, pady=(4, 0))

        error = tk.Label(
            self, text="", font=(FONT, 9), bg=palette["card"], fg=palette["danger"]
        )
        error.pack(anchor=tk.W, padx=20, pady=(8, 0))

        def submit() -> None:
            values = {key: entry.get().strip() for key, entry in self.entries.items()}
            try:
                on_create(values)
            except TaxiError as exc:
                error.config(text=str(exc))
                return
            self.destroy()

        buttons = tk.Frame(self, bg=palette["card"])
        buttons.pack(pady=(10, 20))
        ttk.Button(buttons, text="Create account", style="Primary.TButton",
                   command=submit).pack(side=tk.LEFT, padx=4)
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(
            side=tk.LEFT, padx=4
        )
        self.bind("<Return>", lambda _event: submit())
        self.entries["full_name"].focus_set()
        _center_dialog(self, parent)


class TaxiApp:
    """Root application window with role-specific dashboard screens."""

    _BOOKING_COLUMNS = (
        "id", "date", "time", "customer", "driver", "pickup", "dropoff", "status"
    )
    _BOOKING_HEADINGS = (
        "ID", "Date", "Time", "Customer", "Driver", "From", "To", "Status"
    )

    def __init__(self, root: tk.Tk, system: TaxiSystem) -> None:
        self.root = root
        self.system = system
        self.user: User | None = None
        self.dark_mode = False
        self.palette = PALETTES["light"]
        self.current_screen: Callable[[], None] | None = None

        self.root.title("City Taxis · Booking System")
        self.root.geometry("1280x780")
        self.root.minsize(1080, 660)
        self.root.configure(bg=self.palette["bg"])
        self._configure_styles()

        self.header = tk.Frame(self.root, bg=self.palette["header"], height=78)
        self.header.pack(fill=tk.X)
        self.header.pack_propagate(False)

        self.body = tk.Frame(self.root, bg=self.palette["bg"])
        self.body.pack(fill=tk.BOTH, expand=True, padx=18, pady=16)

        self.footer = tk.Frame(self.root, bg=self.palette["card"], height=34)
        self.footer.pack(fill=tk.X)
        self.footer.pack_propagate(False)
        self.status_var = tk.StringVar(value="Ready")
        self.status_label = tk.Label(
            self.footer, textvariable=self.status_var, anchor=tk.W,
            font=(FONT, 9), bg=self.palette["card"], fg=self.palette["muted"],
        )
        self.status_label.pack(side=tk.LEFT, padx=18)
        self.clock_var = tk.StringVar()
        tk.Label(
            self.footer, textvariable=self.clock_var, anchor=tk.E,
            font=(FONT, 9), bg=self.palette["card"], fg=self.palette["muted"],
        ).pack(side=tk.RIGHT, padx=18)
        self._tick_clock()

        self.show_login()

    # ------------------------------------------------------------ shell/theme
    def _configure_styles(self) -> None:
        p = self.palette
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(".", font=(FONT, 10), background=p["bg"],
                        foreground=p["text"])
        style.configure("App.TFrame", background=p["bg"])
        style.configure("Card.TFrame", background=p["card"])
        style.configure("Header.TFrame", background=p["header"])
        style.configure("Header.TLabel", background=p["header"],
                        foreground="#FFFFFF", font=(FONT, 16, "bold"))
        style.configure("HeaderSub.TLabel", background=p["header"],
                        foreground=p["header_text"], font=(FONT, 9))
        style.configure("CardTitle.TLabel", background=p["card"],
                        foreground=p["text"], font=(FONT, 12, "bold"))
        style.configure("Muted.TLabel", background=p["card"],
                        foreground=p["muted"], font=(FONT, 9))
        style.configure("Primary.TButton", background=p["primary_button"],
                        foreground="#FFFFFF", font=(FONT, 10, "bold"),
                        padding=(14, 8), borderwidth=0)
        style.map("Primary.TButton", background=[("active", p["primary_dark"])])
        style.configure("Danger.TButton", background=p["danger"],
                        foreground="#FFFFFF", font=(FONT, 10, "bold"),
                        padding=(12, 8), borderwidth=0)
        style.configure("Light.TButton", background=p["button_bg"],
                        foreground=p["text"], font=(FONT, 10),
                        padding=(12, 8))
        style.configure("Treeview", background=p["card"],
                        fieldbackground=p["card"], foreground=p["text"],
                        rowheight=30, font=(FONT, 9), borderwidth=0)
        style.configure("Treeview.Heading", background=p["bg"],
                        foreground=p["text"], font=(FONT, 9, "bold"),
                        padding=(6, 6))
        style.map("Treeview.Heading", background=[("active", p["border"])])
        style.configure("TNotebook", background=p["bg"], borderwidth=0)
        style.configure("TNotebook.Tab", background=p["bg"],
                        foreground=p["text"], font=(FONT, 10, "bold"),
                        padding=(16, 8))
        style.map("TNotebook.Tab", background=[("selected", p["card"])])
        style.configure("TEntry", padding=6, foreground=p["text"],
                        fieldbackground=p["card"])
        style.configure("TCombobox", foreground=p["text"],
                        fieldbackground=p["card"], background=p["card"],
                        arrowcolor=p["text"])
        style.map("TCombobox", foreground=[("readonly", p["text"])],
                  fieldbackground=[("readonly", p["card"])])

    def _tick_clock(self) -> None:
        self.clock_var.set(datetime.now().strftime("%a %d %b %Y   %H:%M"))
        self.root.after(30_000, self._tick_clock)

    def _set_status(self, message: str, kind: str = "info") -> None:
        color = {
            "info": self.palette["muted"],
            "success": self.palette["success"],
            "error": self.palette["danger"],
        }.get(kind, self.palette["muted"])
        self.status_var.set(message)
        self.status_label.configure(fg=color)

    def _toggle_theme(self) -> None:
        self.dark_mode = not self.dark_mode
        self.palette = PALETTES["dark" if self.dark_mode else "light"]
        self.root.configure(bg=self.palette["bg"])
        self.header.configure(bg=self.palette["header"])
        self.body.configure(bg=self.palette["bg"])
        self.footer.configure(bg=self.palette["card"])
        self.status_label.configure(bg=self.palette["card"],
                                    fg=self.palette["muted"])
        self._configure_styles()
        if self.current_screen:
            self.current_screen()
        self._set_status("Appearance updated")

    def _clear(self) -> None:
        """Clear the working area (used by tests and screen changes)."""
        for child in self.body.winfo_children():
            child.destroy()

    def _clear_header(self) -> None:
        for child in self.header.winfo_children():
            child.destroy()

    def _top_bar(self, title: str, subtitle: str) -> None:
        self._clear_header()
        left = tk.Frame(self.header, bg=self.palette["header"])
        left.pack(side=tk.LEFT, padx=20)
        tk.Label(left, text=title, font=(FONT, 16, "bold"),
                 bg=self.palette["header"], fg="#FFFFFF").pack(anchor=tk.W)
        tk.Label(left, text=subtitle, font=(FONT, 9),
                 bg=self.palette["header"],
                 fg=self.palette["header_text"]).pack(anchor=tk.W)
        right = tk.Frame(self.header, bg=self.palette["header"])
        right.pack(side=tk.RIGHT, padx=20)
        if self.user:
            tk.Label(
                right,
                text=f"{self.user.full_name}   ·   {self.user.role}",
                font=(FONT, 10, "bold"), bg=self.palette["header"],
                fg="#FFFFFF",
            ).pack(side=tk.LEFT, padx=12)
            ttk.Button(right, text="Log out", command=self.show_login).pack(
                side=tk.LEFT, padx=4
            )
        ttk.Button(right,
                   text="Dark mode" if not self.dark_mode else "Light mode",
                   command=self._toggle_theme).pack(side=tk.LEFT, padx=4)

    def _action(self, operation: Callable[[], None],
                success: str | None = None) -> bool:
        try:
            operation()
        except TaxiError as exc:
            self._set_status(str(exc), "error")
            messagebox.showerror("Could not complete action", str(exc))
            return False
        if success:
            self._set_status(success, "success")
        return True

    def _card(self, parent: tk.Misc, title: str | None = None,
              subtitle: str | None = None) -> tk.Frame:
        p = self.palette
        card = tk.Frame(parent, bg=p["card"], highlightbackground=p["border"],
                        highlightthickness=1)
        if title:
            tk.Label(card, text=title, font=(FONT, 12, "bold"),
                     bg=p["card"], fg=p["text"]).pack(anchor=tk.W,
                                                      padx=16, pady=(14, 0))
        if subtitle:
            tk.Label(card, text=subtitle, font=(FONT, 9), bg=p["card"],
                     fg=p["muted"]).pack(anchor=tk.W, padx=16, pady=(2, 0))
        return card

    def _stat_card(self, parent: tk.Misc, label: str, value: object,
                   accent: str) -> tk.Frame:
        p = self.palette
        card = tk.Frame(parent, bg=p["card"], highlightbackground=p["border"],
                        highlightthickness=1, width=200, height=78)
        card.pack_propagate(False)
        tk.Label(card, text=str(value), font=(FONT, 20, "bold"), bg=p["card"],
                 fg=accent).pack(anchor=tk.W, padx=14, pady=(10, 0))
        tk.Label(card, text=label.upper(), font=(FONT, 8, "bold"),
                 bg=p["card"], fg=p["muted"]).pack(anchor=tk.W, padx=14)
        return card

    def _stats_row(self, parent: tk.Misc,
                   stats: list[tuple[str, object, str]]) -> dict[str, tk.Label]:
        row = tk.Frame(parent, bg=self.palette["bg"])
        row.pack(fill=tk.X, pady=(0, 14))
        labels: dict[str, tk.Label] = {}
        for label, value, accent in stats:
            card = self._stat_card(row, label, value, accent)
            card.pack(side=tk.LEFT, padx=(0, 12))
            labels[label] = card.winfo_children()[0]
        return labels

    def _booking_tree(self, parent: tk.Misc) -> ttk.Treeview:
        wrapper = tk.Frame(parent, bg=self.palette["card"])
        wrapper.pack(fill=tk.BOTH, expand=True)
        tree = ttk.Treeview(
            wrapper, columns=self._BOOKING_COLUMNS, show="headings", height=12
        )
        widths = (55, 100, 65, 140, 130, 150, 150, 105)
        for column, heading, width in zip(
            self._BOOKING_COLUMNS, self._BOOKING_HEADINGS, widths
        ):
            tree.heading(column, text=heading,
                         command=lambda c=column: self._sort_tree(tree, c))
            tree.column(column, width=width, anchor=tk.W)
        self._apply_tree_tags(tree)
        scrollbar = ttk.Scrollbar(wrapper, orient=tk.VERTICAL, command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(12, 0), pady=8)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y, pady=8, padx=(0, 12))
        return tree

    def _apply_tree_tags(self, tree: ttk.Treeview) -> None:
        p = self.palette
        tree.tag_configure("ODD", background=p["stripe"])
        tree.tag_configure("PENDING", background=p["warning_bg"],
                           foreground=p["warning"])
        tree.tag_configure("ASSIGNED", background=p["success_bg"],
                           foreground=p["success"])
        tree.tag_configure("COMPLETED", background=p["info_bg"],
                           foreground=p["info"])
        tree.tag_configure("CANCELLED", background=p["danger_bg"],
                           foreground=p["danger"])

    def _fill_tree(self, tree: ttk.Treeview, bookings) -> None:
        self._apply_tree_tags(tree)
        for item in tree.get_children():
            tree.delete(item)
        for index, booking in enumerate(bookings):
            tags = [booking.status.value]
            if index % 2:
                tags.append("ODD")
            tree.insert(
                "", tk.END, iid=str(booking.id),
                values=(
                    booking.id, booking.date.isoformat(),
                    booking.time.strftime("%H:%M"), booking.customer_name,
                    booking.driver_name or "Unassigned", booking.pickup,
                    booking.dropoff, str(booking.status),
                ),
                tags=tuple(tags),
            )

    @staticmethod
    def _sort_tree(tree: ttk.Treeview, column: str) -> None:
        reverse = bool(tree.heading(column)["text"].endswith(" ▲"))
        for heading in tree["columns"]:
            original = HEADING_TEXT.get(heading, heading.title())
            tree.heading(heading, text=original)
        rows = [(tree.set(item, column), item) for item in tree.get_children()]

        def sort_key(pair: tuple[str, str]):
            value = pair[0]
            try:
                return (0, float(value))
            except ValueError:
                return (1, value.lower())

        rows.sort(key=sort_key, reverse=reverse)
        for index, (_value, item) in enumerate(rows):
            tree.move(item, "", index)
        tree.heading(column, text=f"{HEADING_TEXT.get(column, column.title())} "
                                  f"{'▼' if reverse else '▲'}")

    def _selected_booking_id(self, tree: ttk.Treeview) -> int | None:
        selection = tree.selection()
        if not selection:
            self._set_status("Select a booking first.", "error")
            messagebox.showwarning("No selection", "Please select a booking first.")
            return None
        return int(selection[0])

    def _search_toolbar(self, parent: tk.Misc, search_var: tk.StringVar,
                        status_var: tk.StringVar,
                        statuses: tuple[str, ...], on_change: Callable[[], None],
                        extra_buttons: tuple[tuple[str, Callable[[], None], str], ...] = ()
                        ) -> None:
        bar = tk.Frame(parent, bg=self.palette["card"])
        bar.pack(fill=tk.X, padx=12, pady=(10, 4))
        tk.Label(bar, text="Search", font=(FONT, 9), bg=self.palette["card"],
                 fg=self.palette["muted"]).pack(side=tk.LEFT)
        entry = ttk.Entry(bar, textvariable=search_var, width=22)
        entry.pack(side=tk.LEFT, padx=(6, 12))
        entry.bind("<KeyRelease>", lambda _event: on_change())
        tk.Label(bar, text="Status", font=(FONT, 9), bg=self.palette["card"],
                 fg=self.palette["muted"]).pack(side=tk.LEFT)
        combo = ttk.Combobox(bar, textvariable=status_var, values=statuses,
                             state="readonly", width=12)
        combo.current(0)
        combo.pack(side=tk.LEFT, padx=(6, 10))
        combo.bind("<<ComboboxSelected>>", lambda _event: on_change())
        for label, command, style_name in extra_buttons:
            ttk.Button(bar, text=label, command=command,
                       style=style_name).pack(side=tk.RIGHT, padx=4)

    @staticmethod
    def _matches(booking, search: str, status: str) -> bool:
        if status != "All" and str(booking.status).title() != status:
            return False
        if not search:
            return True
        haystack = " ".join(str(value) for value in (
            booking.id, booking.customer_name, booking.driver_name,
            booking.pickup, booking.dropoff, booking.date,
        )).lower()
        return search.lower() in haystack

    # ------------------------------------------------------------------- login
    def show_login(self) -> None:
        self.user = None
        self.current_screen = self.show_login
        self._clear()
        self._top_bar("Welcome to City Taxis",
                      "Sign in to manage bookings and drivers")
        p = self.palette
        center = tk.Frame(self.body, bg=p["bg"])
        center.place(relx=0.5, rely=0.5, anchor=tk.CENTER)

        brand = tk.Frame(center, bg=p["header"], width=360)
        brand.pack(side=tk.LEFT, fill=tk.BOTH)
        tk.Label(brand, text="CITY\nTAXIS", font=(FONT, 34, "bold"),
                 bg=p["header"], fg="#FFFFFF", justify=tk.LEFT).pack(
            anchor=tk.W, padx=32, pady=(48, 10))
        tk.Label(brand, text="Reliable rides, simply managed.",
                 font=(FONT, 11), bg=p["header"], fg=p["header_text"],
                 wraplength=280, justify=tk.LEFT).pack(anchor=tk.W, padx=32)
        for bullet in ("• Book and track trips in seconds",
                       "• Smart driver assignment",
                       "• No double-booked drivers"):
            tk.Label(brand, text=bullet, font=(FONT, 10), bg=p["header"],
                     fg="#FFFFFF").pack(anchor=tk.W, padx=32, pady=8)
        form = tk.Frame(center, bg=p["card"], padx=34, pady=34)
        form.pack(side=tk.LEFT, fill=tk.BOTH)
        tk.Label(form, text="Sign in", font=(FONT, 20, "bold"),
                 bg=p["card"], fg=p["text"]).pack(anchor=tk.W)
        tk.Label(form, text="Choose your role and enter your credentials.",
                 font=(FONT, 9), bg=p["card"], fg=p["muted"]).pack(
            anchor=tk.W, pady=(2, 20))

        tk.Label(form, text="ROLE", font=(FONT, 8, "bold"), bg=p["card"],
                 fg=p["text"]).pack(anchor=tk.W)
        role_box = ttk.Combobox(
            form, values=[role.value.title() for role in Role],
            state="readonly", width=30,
        )
        role_box.current(0)
        role_box.pack(fill=tk.X, pady=(4, 14))

        tk.Label(form, text="USERNAME", font=(FONT, 8, "bold"), bg=p["card"],
                 fg=p["text"]).pack(anchor=tk.W)
        username = ttk.Entry(form, width=30)
        username.pack(fill=tk.X, pady=(4, 14))

        tk.Label(form, text="PASSWORD", font=(FONT, 8, "bold"), bg=p["card"],
                 fg=p["text"]).pack(anchor=tk.W)
        password = ttk.Entry(form, width=30, show="*")
        password.pack(fill=tk.X, pady=(4, 4))
        show_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            form, text="Show password", variable=show_var,
            command=lambda: password.configure(show="" if show_var.get() else "*"),
        ).pack(anchor=tk.W)

        error = tk.Label(form, text="", font=(FONT, 9), bg=p["card"],
                         fg=p["danger"], wraplength=320, justify=tk.LEFT)
        error.pack(anchor=tk.W, pady=(10, 0))

        def login() -> None:
            error.config(text="")
            try:
                role = Role(role_box.get().upper())
                user = self.system.auth.authenticate(username.get(), password.get())
                if user.role != role:
                    raise TaxiError(
                        f"This account is a {str(user.role).lower()}, "
                        f"not a {str(role).lower()}."
                    )
            except (TaxiError, ValueError) as exc:
                message = str(exc) or "Please choose a valid role."
                error.config(text=message)
                self._set_status(message, "error")
                return
            self.user = user
            self._set_status(f"Signed in as {user.full_name}", "success")
            {
                Role.CUSTOMER: self.show_customer_screen,
                Role.DRIVER: self.show_driver_screen,
                Role.ADMIN: self.show_admin_screen,
            }[role]()

        ttk.Button(form, text="Sign in", style="Primary.TButton",
                   command=login).pack(fill=tk.X, pady=(12, 4))
        ttk.Button(form, text="New here? Register as a customer",
                   command=self.show_registration).pack(fill=tk.X, pady=(2, 0))
        form.bind("<Return>", lambda _event: login())

        def quick_fill(role_index: int, name: str, secret: str) -> None:
            role_box.current(role_index)
            username.delete(0, tk.END)
            username.insert(0, name)
            password.delete(0, tk.END)
            password.insert(0, secret)
            error.config(text="")

        demo = tk.Frame(form, bg=p["card"])
        demo.pack(fill=tk.X, pady=(18, 0))
        tk.Label(demo, text="Quick demo access", font=(FONT, 8, "bold"),
                 bg=p["card"], fg=p["muted"]).pack(anchor=tk.W)
        for index, (label, name, secret) in enumerate((
            ("Admin", "admin", "admin123"),
            ("Driver", "driver1", "driver123"),
            ("Customer", "alice", "alice123"),
        )):
            ttk.Button(demo, text=label,
                       command=lambda i=index, n=name, s=secret: quick_fill(i, n, s)
                       ).pack(side=tk.LEFT, padx=(0, 6), pady=6)
        username.focus_set()

    def show_registration(self) -> None:
        """Open the customer registration dialog from the login screen."""
        from tkinter import messagebox as mb

        dialog = tk.Toplevel(self.root)
        dialog.title("Create customer account")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()
        p = self.palette
        dialog.configure(bg=p["card"])
        labels = (
            ("Full name", "full_name"), ("Address", "address"),
            ("Phone", "phone"), ("Email", "email"),
            ("Username", "username"), ("Password", "password"),
        )
        entries: dict[str, ttk.Entry] = {}
        for index, (label_text, key) in enumerate(labels):
            row = tk.Frame(dialog, bg=p["card"])
            row.pack(fill=tk.X, padx=20, pady=4)
            tk.Label(row, text=label_text, width=12, anchor=tk.W,
                     font=(FONT, 10), bg=p["card"], fg=p["text"]).pack(side=tk.LEFT)
            entry = ttk.Entry(row, width=26, show="*" if key == "password" else None)
            entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
            entries[key] = entry
        email_hint = tk.Label(
            dialog, text="", font=(FONT, 9), bg=p["card"], fg=p["muted"]
        )
        email_hint.pack(anchor=tk.W, padx=20)

        def validate_email_live(*_args) -> None:
            value = entries["email"].get().strip()
            if not value:
                email_hint.config(text="Required: enter an email address.", fg=p["danger"])
                return
            try:
                valid_email(value, required=True)
            except ValidationError as exc:
                email_hint.config(text=str(exc), fg=p["danger"])
            else:
                email_hint.config(text="Valid email address.", fg=p["success"])

        entries["email"].bind("<KeyRelease>", validate_email_live)
        error = tk.Label(dialog, text="", font=(FONT, 9), bg=p["card"],
                         fg=p["danger"])
        error.pack(anchor=tk.W, padx=20, pady=6)

        def submit() -> None:
            values = {key: entry.get().strip() for key, entry in entries.items()}
            try:
                valid_email(values["email"], required=True)
            except ValidationError as exc:
                error.config(text=str(exc))
                entries["email"].focus_set()
                validate_email_live()
                return
            try:
                self.system.auth.register_customer(**values)  # type: ignore[arg-type]
            except TaxiError as exc:
                error.config(text=str(exc))
                return
            dialog.destroy()
            mb.showinfo("Success", "Account created. You can now sign in.")
            self._set_status("Customer account created", "success")

        ttk.Button(dialog, text="Register", style="Primary.TButton",
                   command=submit).pack(pady=(8, 20))
        _center_dialog(dialog, self.root)

    # ---------------------------------------------------------------- customer
    def show_customer_screen(self) -> None:
        if not self.user:
            return
        self.current_screen = self.show_customer_screen
        self._clear()
        self._top_bar("My bookings", "Book a taxi and manage your trips")
        p = self.palette

        bookings = self.system.bookings.list_customer_bookings(self.user.id)  # type: ignore[arg-type]
        counts = {
            status: sum(1 for b in bookings if b.status == status)
            for status in BookingStatus
        }
        self._stats_row(self.body, [
            ("Total bookings", len(bookings), p["primary"]),
            ("Pending", counts[BookingStatus.PENDING], p["warning"]),
            ("Assigned", counts[BookingStatus.ASSIGNED], p["success"]),
            ("Cancelled", counts[BookingStatus.CANCELLED], p["danger"]),
        ])

        content = tk.Frame(self.body, bg=p["bg"])
        content.pack(fill=tk.BOTH, expand=True)
        form = self._card(content, "Trip details", "Fields marked * are required")
        form.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 14))
        form_inner = tk.Frame(form, bg=p["card"])
        form_inner.pack(fill=tk.BOTH, expand=True, padx=16, pady=14)

        self.booking_fields: dict[str, ttk.Entry] = {}
        labels = (
            ("Pickup location *", "pickup"), ("Drop-off location *", "dropoff"),
            ("Date (YYYY-MM-DD)", "date"), ("Time (HH:MM)", "time"),
            ("Duration (minutes)", "duration"),
        )
        for row_index, (label_text, key) in enumerate(labels):
            tk.Label(form_inner, text=label_text, font=(FONT, 9, "bold"),
                     bg=p["card"], fg=p["muted"]).grid(row=row_index * 2,
                                                       column=0, sticky=tk.W)
            entry = ttk.Entry(form_inner, width=32)
            entry.grid(row=row_index * 2 + 1, column=0, sticky=tk.EW, pady=(2, 10))
            self.booking_fields[key] = entry
        self.booking_fields["date"].insert(
            0, (date.today() + timedelta(days=1)).isoformat()
        )
        self.booking_fields["time"].insert(0, "09:00")
        self.booking_fields["duration"].insert(0, str(DEFAULT_TRIP_DURATION_MINUTES))

        quick = tk.Frame(form_inner, bg=p["card"])
        quick.grid(row=len(labels) * 2, column=0, sticky=tk.EW)
        ttk.Button(quick, text="Tomorrow", command=lambda: self._set_form_date(1)
                   ).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(quick, text="Next week", command=lambda: self._set_form_date(7)
                   ).pack(side=tk.LEFT)

        self.form_status = tk.Label(form_inner, text="", font=(FONT, 9),
                                    bg=p["card"], fg=p["muted"], wraplength=300)
        self.form_status.grid(row=len(labels) * 2 + 1, column=0, sticky=tk.W,
                              pady=(10, 4))
        self.submit_button = ttk.Button(
            form_inner, text="Book taxi", style="Primary.TButton",
            command=self._submit_booking
        )
        self.submit_button.grid(row=len(labels) * 2 + 2, column=0, sticky=tk.EW)
        ttk.Button(form_inner, text="Clear form", command=self._reset_booking_form
                   ).grid(row=len(labels) * 2 + 3, column=0, sticky=tk.EW, pady=6)
        self.editing_booking_id: int | None = None

        listing = self._card(content, "My bookings",
                             "Select a row to edit it; double-click for quick edit")
        listing.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.customer_search = tk.StringVar()
        self.customer_status = tk.StringVar(value="All")
        self._search_toolbar(
            listing, self.customer_search, self.customer_status,
            ("All", "Pending", "Assigned", "Completed", "Cancelled"),
            self._apply_customer_filter,
        )
        self.customer_tree = self._booking_tree(listing)
        actions = tk.Frame(listing, bg=p["card"])
        actions.pack(fill=tk.X, padx=12, pady=(0, 12))
        ttk.Button(actions, text="Edit selected", style="Light.TButton",
                   command=self._populate_form_from_selection).pack(side=tk.LEFT, padx=4)
        ttk.Button(actions, text="Cancel selected", style="Danger.TButton",
                   command=self._cancel_customer).pack(side=tk.LEFT, padx=4)
        ttk.Button(actions, text="Refresh", command=self.refresh_customer).pack(
            side=tk.RIGHT, padx=4)
        self.customer_tree.bind("<Double-1>",
                                lambda _event: self._populate_form_from_selection())
        self.refresh_customer()

    def _set_form_date(self, days_ahead: int) -> None:
        self.booking_fields["date"].delete(0, tk.END)
        self.booking_fields["date"].insert(
            0, (date.today() + timedelta(days=days_ahead)).isoformat()
        )

    def _apply_customer_filter(self) -> None:
        if not hasattr(self, "customer_tree"):
            return
        self._fill_tree(
            self.customer_tree,
            [
                b for b in getattr(self, "_customer_bookings", [])
                if self._matches(b, self.customer_search.get(),
                                 self.customer_status.get())
            ],
        )

    def _current_form_values(self) -> dict[str, str]:
        return {key: entry.get().strip() for key, entry in self.booking_fields.items()}

    def _submit_booking(self) -> None:
        values = self._current_form_values()
        assert self.user is not None
        user_id = self.user.id  # type: ignore[arg-type]

        def operation() -> None:
            if self.editing_booking_id is None:
                self.system.bookings.create_booking(
                    customer_id=user_id, pickup=values["pickup"],
                    dropoff=values["dropoff"], date_value=values["date"],
                    time_value=values["time"], duration=values["duration"],
                )
                message = "Booking created — waiting for driver assignment."
            else:
                self.system.bookings.update_booking(
                    customer_id=user_id, booking_id=self.editing_booking_id,
                    pickup=values["pickup"], dropoff=values["dropoff"],
                    date_value=values["date"], time_value=values["time"],
                    duration=values["duration"],
                )
                message = "Booking updated."
            self._reset_booking_form()
            self.refresh_customer()
            self._set_status(message, "success")

        try:
            operation()
            self.form_status.config(text="Saved successfully.",
                                    fg=self.palette["success"])
        except TaxiError as exc:
            self.form_status.config(text=str(exc), fg=self.palette["danger"])
            self._set_status(str(exc), "error")

    def _reset_booking_form(self) -> None:
        for entry in self.booking_fields.values():
            entry.delete(0, tk.END)
        self._set_form_date(1)
        self.booking_fields["time"].insert(0, "09:00")
        self.booking_fields["duration"].insert(0, str(DEFAULT_TRIP_DURATION_MINUTES))
        self.editing_booking_id = None
        self.submit_button.config(text="Book taxi")
        self.form_status.config(text="", fg=self.palette["muted"])

    def _populate_form_from_selection(self) -> None:
        booking_id = self._selected_booking_id(self.customer_tree)
        if booking_id is None:
            return
        booking = next(
            (b for b in getattr(self, "_customer_bookings", [])
             if b.id == booking_id), None,
        )
        if booking is None or booking.status in (
            BookingStatus.CANCELLED, BookingStatus.COMPLETED
        ):
            self.form_status.config(text="Only pending or assigned trips can be edited.",
                                    fg=self.palette["warning"])
            return
        values = {
            "pickup": booking.pickup, "dropoff": booking.dropoff,
            "date": booking.date.isoformat(),
            "time": booking.time.strftime("%H:%M"),
            "duration": str(booking.duration_minutes),
        }
        for key, value in values.items():
            self.booking_fields[key].delete(0, tk.END)
            self.booking_fields[key].insert(0, value)
        self.editing_booking_id = booking_id
        self.submit_button.config(text="Save changes")
        self.form_status.config(text=f"Editing booking #{booking_id}",
                                fg=self.palette["primary"])

    def refresh_customer(self) -> None:
        if not self.user:
            return
        self._customer_bookings = self.system.bookings.list_customer_bookings(
            self.user.id  # type: ignore[arg-type]
        )
        self._apply_customer_filter()

    def _cancel_customer(self) -> None:
        booking_id = self._selected_booking_id(self.customer_tree)
        if booking_id is None:
            return
        if not messagebox.askyesno("Confirm cancellation",
                                   f"Cancel booking #{booking_id}?"):
            return
        self._action(
            lambda: self.system.bookings.cancel_booking(
                customer_id=self.user.id,  # type: ignore[union-attr]
                booking_id=booking_id,
            ),
            f"Booking #{booking_id} cancelled.",
        )
        self.refresh_customer()

    # ------------------------------------------------------------------ driver
    def show_driver_screen(self) -> None:
        if not self.user:
            return
        self.current_screen = self.show_driver_screen
        self._clear()
        self._top_bar("My trips", "Trips assigned to you")
        p = self.palette
        trips = self.system.bookings.list_driver_trips(self.user.id)  # type: ignore[arg-type]
        today = date.today()
        upcoming = [t for t in trips if t.date >= today and t.status == BookingStatus.ASSIGNED]
        completed = [t for t in trips if t.status == BookingStatus.COMPLETED]
        self._stats_row(self.body, [
            ("Assigned trips", len(upcoming), p["success"]),
            ("Completed", len(completed), p["info"]),
            ("Today", sum(1 for t in upcoming if t.date == today), p["primary"]),
            ("Next trip", upcoming[0].time.strftime("%H:%M") if upcoming else "—",
             p["warning"]),
        ])

        content = tk.Frame(self.body, bg=p["bg"])
        content.pack(fill=tk.BOTH, expand=True)
        highlight = self._card(content, "Your next trip")
        highlight.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 14))
        self.next_trip_text = tk.StringVar(
            value="No upcoming trips assigned."
        )
        tk.Label(highlight, textvariable=self.next_trip_text, font=(FONT, 11),
                 bg=p["card"], fg=p["text"], wraplength=300, justify=tk.LEFT
                 ).pack(anchor=tk.W, padx=16, pady=16)

        listing = self._card(content, "Assigned trips", "All trips allocated to you")
        listing.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.driver_search = tk.StringVar()
        self.driver_status = tk.StringVar(value="All")
        self._search_toolbar(
            listing, self.driver_search, self.driver_status,
            ("All", "Assigned", "Completed"), self._apply_driver_filter,
            (("Refresh", self.refresh_driver, "Light.TButton"),),
        )
        self.driver_tree = self._booking_tree(listing)
        self.refresh_driver()

    def _apply_driver_filter(self) -> None:
        if not hasattr(self, "driver_tree"):
            return
        self._fill_tree(
            self.driver_tree,
            [
                b for b in getattr(self, "_driver_trips", [])
                if self._matches(b, self.driver_search.get(),
                                 self.driver_status.get())
            ],
        )

    def refresh_driver(self) -> None:
        if not self.user:
            return
        self._driver_trips = self.system.bookings.list_driver_trips(
            self.user.id  # type: ignore[arg-type]
        )
        upcoming = [
            t for t in self._driver_trips
            if t.status == BookingStatus.ASSIGNED and t.date >= date.today()
        ]
        if upcoming:
            next_trip = upcoming[0]
            self.next_trip_text.set(
                f"{next_trip.date} at {next_trip.time:%H:%M}\n\n"
                f"{next_trip.pickup}  →  {next_trip.dropoff}\n\n"
                f"Passenger: {next_trip.customer_name}\n"
                f"Duration: {next_trip.duration_minutes} minutes"
            )
        else:
            self.next_trip_text.set("No upcoming trips assigned.")
        self._apply_driver_filter()

    # ------------------------------------------------------------------- admin
    def show_admin_screen(self) -> None:
        if not self.user:
            return
        self.current_screen = self.show_admin_screen
        self._clear()
        self._top_bar("Control centre", "Manage bookings, drivers and assignments")
        p = self.palette
        bookings = self.system.bookings.list_all_bookings()
        counts = {
            status: sum(1 for b in bookings if b.status == status)
            for status in BookingStatus
        }
        self._stats_row(self.body, [
            ("Total bookings", len(bookings), p["primary"]),
            ("Pending", counts[BookingStatus.PENDING], p["warning"]),
            ("Assigned", counts[BookingStatus.ASSIGNED], p["success"]),
            ("Drivers", len(self.system.assignments.list_drivers()), p["info"]),
        ])

        notebook = ttk.Notebook(self.body)
        notebook.pack(fill=tk.BOTH, expand=True)
        bookings_tab = tk.Frame(notebook, bg=p["card"])
        drivers_tab = tk.Frame(notebook, bg=p["card"])
        notebook.add(bookings_tab, text="Bookings")
        notebook.add(drivers_tab, text="Drivers")

        self.admin_search = tk.StringVar()
        self.admin_status = tk.StringVar(value="All")
        self._search_toolbar(
            bookings_tab, self.admin_search, self.admin_status,
            ("All", "Pending", "Assigned", "Completed", "Cancelled"),
            self._apply_admin_filter,
            (("Refresh", self.refresh_admin, "Light.TButton"),),
        )
        self.admin_tree = self._booking_tree(bookings_tab)
        actions = tk.Frame(bookings_tab, bg=p["card"])
        actions.pack(fill=tk.X, padx=12, pady=(0, 12))
        ttk.Button(actions, text="Assign driver", style="Primary.TButton",
                   command=self._assign_driver).pack(side=tk.LEFT, padx=4)
        ttk.Button(actions, text="Unassign", style="Light.TButton",
                   command=self._unassign_driver).pack(side=tk.LEFT, padx=4)
        ttk.Button(actions, text="Mark complete", style="Light.TButton",
                   command=self._complete_booking).pack(side=tk.LEFT, padx=4)
        self.admin_tree.bind("<Double-1>", lambda _event: self._assign_driver())

        driver_toolbar = tk.Frame(drivers_tab, bg=p["card"])
        driver_toolbar.pack(fill=tk.X, padx=12, pady=(10, 4))
        ttk.Button(driver_toolbar, text="Create driver", style="Primary.TButton",
                   command=self._create_driver).pack(side=tk.LEFT)
        ttk.Button(driver_toolbar, text="Refresh", command=self.refresh_admin_drivers
                   ).pack(side=tk.RIGHT)

        driver_frame = tk.Frame(drivers_tab, bg=p["card"])
        driver_frame.pack(fill=tk.BOTH, expand=True, padx=12, pady=8)
        self.driver_list_tree = ttk.Treeview(
            driver_frame,
            columns=("id", "name", "username", "phone", "trips", "next"),
            show="headings", height=8,
        )
        for column, heading, width in zip(
            ("id", "name", "username", "phone", "trips", "next"),
            ("ID", "Name", "Username", "Phone", "Trips", "Next trip"),
            (55, 170, 140, 140, 80, 180),
        ):
            self.driver_list_tree.heading(column, text=heading)
            self.driver_list_tree.column(column, width=width, anchor=tk.W)
        scroll = ttk.Scrollbar(driver_frame, orient=tk.VERTICAL,
                               command=self.driver_list_tree.yview)
        self.driver_list_tree.configure(yscrollcommand=scroll.set)
        self.driver_list_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)

        tk.Label(drivers_tab, text="Upcoming trips for selected driver",
                 font=(FONT, 10, "bold"), bg=p["card"], fg=p["muted"]
                 ).pack(anchor=tk.W, padx=12, pady=(4, 0))
        self.driver_detail = tk.Listbox(drivers_tab, height=6,
                                        bg=p["card"], fg=p["text"],
                                        highlightbackground=p["border"])
        self.driver_detail.pack(fill=tk.X, padx=12, pady=(4, 12))
        self.driver_list_tree.bind(
            "<<TreeviewSelect>>", lambda _event: self._show_driver_detail()
        )
        self.refresh_admin()

    def _apply_admin_filter(self) -> None:
        if not hasattr(self, "admin_tree"):
            return
        self._fill_tree(
            self.admin_tree,
            [
                b for b in getattr(self, "_all_bookings", [])
                if self._matches(b, self.admin_search.get(), self.admin_status.get())
            ],
        )

    def refresh_admin(self) -> None:
        self._all_bookings = self.system.bookings.list_all_bookings()
        self._apply_admin_filter()
        self.refresh_admin_drivers()

    def refresh_admin_drivers(self) -> None:
        if not hasattr(self, "driver_list_tree"):
            return
        for item in self.driver_list_tree.get_children():
            self.driver_list_tree.delete(item)
        for driver in self.system.assignments.list_drivers():
            if driver.id is None:
                continue
            trips = self.system.bookings.list_driver_trips(driver.id)
            upcoming = [t for t in trips if t.date >= date.today()]
            self.driver_list_tree.insert(
                "", tk.END, iid=str(driver.id),
                values=(
                    driver.id, driver.full_name, driver.username,
                    driver.phone or "-", len(trips),
                    (f"{upcoming[0].date} {upcoming[0].time:%H:%M}"
                     if upcoming else "—"),
                ),
            )

    def _show_driver_detail(self) -> None:
        selection = self.driver_list_tree.selection()
        if not selection or not hasattr(self, "driver_detail"):
            return
        driver_id = int(selection[0])
        self.driver_detail.delete(0, tk.END)
        trips = self.system.bookings.list_driver_trips(driver_id)
        if not trips:
            self.driver_detail.insert(tk.END, "No assigned trips yet.")
        for trip in trips:
            self.driver_detail.insert(
                tk.END,
                f"#{trip.id}  {trip.date} {trip.time:%H:%M}  "
                f"{trip.pickup} → {trip.dropoff}  [{trip.status}]",
            )

    def _assign_driver(self) -> None:
        booking_id = self._selected_booking_id(self.admin_tree)
        if booking_id is None:
            return
        booking = self.system.repository.get_booking(booking_id)
        if booking is None or booking.status in (
            BookingStatus.COMPLETED, BookingStatus.CANCELLED
        ):
            self._set_status("Only pending or assigned bookings can be assigned.",
                             "error")
            return

        def assign(driver_id: int) -> None:
            self._action(
                lambda: self.system.assignments.assign_driver(
                    booking_id=booking_id, driver_id=driver_id
                ),
                f"Driver assigned to booking #{booking_id}.",
            )
            self.refresh_admin()

        DriverPicker(self.root, self.system, booking_id, assign,
                     palette=self.palette)

    def _unassign_driver(self) -> None:
        booking_id = self._selected_booking_id(self.admin_tree)
        if booking_id is None:
            return
        self._action(
            lambda: self.system.assignments.unassign_driver(booking_id),
            f"Driver unassigned from booking #{booking_id}.",
        )
        self.refresh_admin()

    def _complete_booking(self) -> None:
        booking_id = self._selected_booking_id(self.admin_tree)
        if booking_id is None:
            return
        self._action(
            lambda: self.system.assignments.mark_completed(booking_id),
            f"Booking #{booking_id} completed.",
        )
        self.refresh_admin()

    def _create_driver(self) -> None:
        def create(values: dict[str, str]) -> None:
            self.system.auth.create_driver(**values)  # type: ignore[arg-type]
            self._set_status("Driver account created.", "success")
            self.refresh_admin_drivers()

        CreateDriverDialog(self.root, create, palette=self.palette)


HEADING_TEXT = dict(zip(TaxiApp._BOOKING_COLUMNS, TaxiApp._BOOKING_HEADINGS))


def launch(system: TaxiSystem) -> None:
    """Open the GUI window and start the Tk event loop."""
    root = tk.Tk()
    TaxiApp(root, system)
    root.mainloop()
