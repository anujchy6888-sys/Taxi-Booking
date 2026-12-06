"""Optional sample data for demonstrating and testing the system."""

from __future__ import annotations

from datetime import date, timedelta

from .models import Booking, BookingStatus
from .services import TaxiSystem

DEMO_USERS = [
    ("alice", "alice123", "Alice Johnson", "CUSTOMER", "07700 900101",
     "alice@example.com", "12 High Street, Luton"),
    ("bob", "bob123", "Bob Smith", "CUSTOMER", "07700 900102",
     "bob@example.com", "8 Station Road, Luton"),
    ("driver1", "driver123", "Daniel Driver", "DRIVER", "07700 900201",
     "daniel@example.com", ""),
    ("driver2", "driver123", "Daisy Driver", "DRIVER", "07700 900202",
     "daisy@example.com", ""),
]


def seed_demo(system: TaxiSystem) -> None:
    """Insert demo users and bookings; safe to run more than once."""
    created_users: dict[str, int] = {}
    for username, password, full_name, role, phone, email, address in DEMO_USERS:
        existing = system.repository.get_user_by_username(username)
        if existing:
            created_users[username] = existing.id  # type: ignore[assignment]
            continue
        if role == "CUSTOMER":
            user = system.auth.register_customer(
                username=username,
                password=password,
                full_name=full_name,
                address=address,
                phone=phone,
                email=email,
            )
        else:
            user = system.auth.create_driver(
                username=username,
                password=password,
                full_name=full_name,
                phone=phone,
                email=email,
            )
        created_users[username] = user.id  # type: ignore[assignment]

    if system.repository.list_bookings():
        return  # bookings already seeded

    tomorrow = date.today() + timedelta(days=1)
    later = date.today() + timedelta(days=2)
    samples = [
        (created_users["alice"], "Home", "Airport", tomorrow, "09:00", 60,
         BookingStatus.ASSIGNED, created_users["driver1"]),
        (created_users["bob"], "Station", "Town Hall", tomorrow, "10:00", 60,
         BookingStatus.ASSIGNED, created_users["driver1"]),
        (created_users["alice"], "University", "Shopping Centre", tomorrow,
         "11:30", 60, BookingStatus.ASSIGNED, created_users["driver2"]),
        (created_users["bob"], "Airport", "Home", later, "14:00", 90,
         BookingStatus.PENDING, None),
    ]
    for customer_id, pickup, dropoff, day, start, minutes, status, driver_id in samples:
        system.repository.add_booking(
            Booking(
                customer_id=customer_id,
                pickup=pickup,
                dropoff=dropoff,
                date=day,
                time=start,
                duration_minutes=minutes,
                status=status,
                driver_id=driver_id,
            )
        )
