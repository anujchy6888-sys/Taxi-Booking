# Taxi Booking System — CiS093-1 Assignment

A complete Python taxi booking application built against the assignment brief:
three roles (customer, driver, administrator), login, booking management, driver
assignment with overlap prevention, persistent SQLite storage, a required text
menu, and an optional Tkinter GUI.

> **Academic integrity note:** the brief states that generative AI is *not
> permitted* except for code debugging. Use this code as a reference/demo, and
> make sure the report and any submitted code reflect your own understanding and
> your university's rules.

## Quick start

No third-party packages are needed — Python 3.10+ standard library only.

```bash
python run_cli.py          # text-based menu (required by the brief)
python run_gui.py          # optional desktop GUI (rubric: 10%)
python seed_demo.py        # optional sample users and bookings
python tests/run_tests.py  # 29 automated tests + docs/TEST_LOG.txt
```

On first start the database is created at `data/taxi_booking.db` and a default
administrator account is added:

| Role | Username | Password |
| --- | --- | --- |
| Administrator | `admin` | `admin123` |
| Customer (demo) | `alice` | `alice123` |
| Customer (demo) | `bob` | `bob123` |
| Driver (demo) | `driver1` | `driver123` |
| Driver (demo) | `driver2` | `driver123` |

The demo accounts only exist after running `python seed_demo.py`. Change the
default admin password after logging in (menu option **5** in the admin menu).

## Using the text menu

**Customer:** register → log in → book a taxi (pickup, drop-off, date, time,
duration) → view bookings → update or cancel a booking.

**Driver:** log in → view assigned trips (only trips assigned to that driver).

**Administrator:** log in → view all bookings → create driver accounts →
assign a driver to a pending booking → see which drivers are free → unassign or
complete bookings. Assignment is refused when the driver already has an
overlapping trip.

## Using the GUI

`python run_gui.py` opens a dashboard-style desktop app (custom-styled Tkinter,
no third-party theme required). See `docs/GUI.md` for a full walkthrough.

* **Sign in** — branded login with role selector, show/hide password, quick-fill
  demo accounts, inline errors and Enter-to-submit. Customers can also register
  from a dialog.
* **Customer dashboard** — booking statistics, a guided trip form with date
  shortcuts and inline validation, searchable/filterable bookings table,
  colour-coded statuses, sortable columns, double-click-to-edit and cancellation.
* **Driver dashboard** — "next trip" highlight card, statistics and a filterable
  list of assigned/completed trips.
* **Admin control centre** — bookings and drivers tabs, overview statistics,
  search/status filters, an assignment dialog showing **why** a driver is busy,
  unassign/complete actions and a driver creation dialog with inline validation.
* **Appearance** — light/dark theme toggle, status bar with feedback messages and
  a live clock.

Both interfaces call the same `services.py` layer, so behaviour and validation
are identical.

## How the brief is covered

| Brief requirement | Implementation |
| --- | --- |
| Three user types, login for all roles | `AuthService.authenticate`, role-specific menus/screens |
| Customer registration (name, address, phone, email) | `AuthService.register_customer`, CLI option 1 / GUI registration |
| Customer books by pickup, drop-off, date, time | `BookingService.create_booking` |
| Customer views / updates / cancels bookings | `BookingService` + customer CLI menu / GUI |
| Driver views assigned trips | `BookingService.list_driver_trips` |
| Admin views all bookings and assigns drivers | `AssignmentService`, admin CLI menu / GUI |
| No overlapping trips for one driver | `_assert_driver_free` in `services.py` (interval check) |
| Text-based menu | `run_cli.py` / `taxi_booking/cli.py` |
| Text files or SQLite, saved on close and reloaded on start | SQLite via `database.py`; commits on every change |
| Decomposition, pattern recognition, abstraction, algorithm design | See `docs/DESIGN.md` |
| Use case, activity, class UML diagrams | `docs/uml/` (Mermaid sources + ready-to-use SVGs/PNGs) |
| Database design (ERM/ERD, users/bookings, skeleton tables) | `docs/uml/erd.*`, `docs/Taxi_Booking_Project_Report.docx` sections 7–10 |
| Testing: login all roles, admin assignment, evidence | `tests/`, `docs/TEST_LOG.txt`, `docs/DEMO_TRANSCRIPT.md`, `docs/Taxi_Booking_Project_Report.docx` section 12 |
| Optional GUI | `run_gui.py` / `taxi_booking/gui.py` |

## Project structure

```text
run_cli.py            text-menu entry point
run_gui.py            GUI entry point
seed_demo.py          sample data loader
taxi_booking/
  config.py           constants (paths, defaults, overlap buffer)
  errors.py           application exceptions
  models.py           User, Booking, Role, BookingStatus
  database.py         SQLite schema + Repository (SQL only)
  services.py         AuthService, BookingService, AssignmentService, TaxiSystem
  cli.py              text-based menu
  gui.py              Tkinter GUI
  utils.py            validation, password hashing, table formatting
  demo_data.py        optional sample data
tests/
  test_system.py      service and business-rule tests
  test_cli.py         scripted end-to-end menu tests
  run_tests.py        writes docs/TEST_LOG.txt
  demo_transcript.py  writes docs/DEMO_TRANSCRIPT.md
docs/
  Taxi_Booking_Project_Report.docx  final Word report with diagrams + screenshots
  DESIGN.md           computational thinking + design rationale
  TESTING.md          test plan and evidence index
  GUI.md              interface features and demo walkthrough
  TEST_LOG.txt        full verbose test output (29 passing tests)
  DEMO_TRANSCRIPT.md  step-by-step manual PASS evidence
  screenshots/        seven real application screenshots
  uml/                Mermaid sources, rendered SVGs and PNGs
data/                 SQLite database (created automatically)
```

## Project report for submission

**Submit `docs/Taxi_Booking_Project_Report.docx`.** It follows the format of the
supplied FSE sample PDF: US Letter with 1-inch margins, a title page with
**STUDENT / MODULE DETAILS / SUBMISSION DETAILS** blocks in Times New Roman 12,
a **Contents** page whose entries and page numbers are already visible with
dotted leaders (no “Update Field” instruction), Arial 11 justified body text and
plain Arial Bold 14 headings. The content is the Taxi Booking System written to the
section order in the CiS093-1 notice: functional, technical and usability
requirements, the UML diagrams, the ERM/ERD, user and booking database designs,
skeleton tables, 8-column data dictionaries, OOP/Tkinter implementation and
testing, followed by References. There is no declaration, figure/table list,
appendix or running header/footer.

**Before submitting:** the title page is already filled with the details from
your sample report. If those details are not yours, edit them before uploading.
If Word asks to refresh the page numbers, accept it; the entries are already
visible before refreshing. SQL/code blocks are left-aligned, lightly shaded and
set in Consolas 10 so the indentation stays intact. Export to PDF with
*File → Save as PDF* if your portal requires PDF.

The Word file is the final submission artefact; all diagrams, screenshots,
tables and test evidence are already embedded. No regeneration scripts are kept
in `docs/`.

## Data storage and reset

All data lives in one SQLite file, `data/taxi_booking.db`. To start again, stop
the application and delete that file; the admin account and schema are recreated
automatically on the next launch.

## Algorithm: preventing double-booked drivers

Each booking stores a date, start time and estimated duration (default 60
minutes), giving a `[start, end)` interval. When assigning a driver, the system
loads that driver's `ASSIGNED`/`COMPLETED` bookings and rejects the assignment if

```text
candidate.start < existing.end  AND  existing.start < candidate.end
```

Cancelled bookings are ignored. Back-to-back trips are allowed. The same check
runs when a customer edits an already-assigned booking. `TURNAROUND_MINUTES` in
`config.py` can add a gap between trips if required.
