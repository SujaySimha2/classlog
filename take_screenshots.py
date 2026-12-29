"""
Fills a throwaway database with sample data and captures every page into screenshots/.
Your own db.sqlite is never touched and no email is sent.

    pip install playwright
    playwright install chromium
    python scripts/take_screenshots.py
"""
import datetime as dt
import smtplib
import sys
import tempfile
import threading
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright
from werkzeug.security import generate_password_hash
from werkzeug.serving import make_server

from app import create_app, db
from app.attendance import save_records
from app.models import Semester, Subject, Timetable, User
from config import TestConfig

OUT = ROOT / "screenshots"
BASE = "http://127.0.0.1:5055"
EMAIL, PASSWORD = "asha@example.com", "screenshots123"

# A recent weekday, so the day view has classes on it
TODAY = dt.date.today()
while TODAY.weekday() > 4:
    TODAY -= dt.timedelta(days=1)

class ScreenshotConfig(TestConfig):
    SQLALCHEMY_DATABASE_URI = f"sqlite:///{tempfile.mkdtemp()}/shots.sqlite"

def seed():
    start, end = TODAY - dt.timedelta(weeks=7), TODAY + dt.timedelta(weeks=9)
    db.session.add(User(id="u1", username="Asha", email=EMAIL, verified=True,
                        password_hash=generate_password_hash(PASSWORD)))
    db.session.add(Semester(id="s1", uid="u1", name="Fifth Semester", start_date=start, end_date=end))

    # id, name, code, minimum, hour, weekdays, how often a class is missed (every nth)
    subjects = [
        ("os", "Operating Systems", "CS501", 75, 9, (0, 2, 4), 9),
        ("cn", "Computer Networks", "CS502", 75, 10, (0, 1, 3), 4),
        ("ml", "Machine Learning", "CS503", 85, 11, (1, 2, 4), 6),
        ("se", "Software Engineering", "CS504", 75, 14, (0, 3, 4), 3),
    ]
    number = 0
    for sid, name, code, minimum, hour, days, miss_every in subjects:
        subject = Subject(id=sid, uid="u1", sid="s1", name=name, code=code, min_attendance=minimum)
        records, held = [], 0
        day = start
        while day < TODAY:
            if day.weekday() in days:
                held += 1
                status = "absent" if held % miss_every == 0 else "present"
                records.append([sid, day.isoformat(), f"{hour:02}:00", f"{hour:02}:55", status])
            day += dt.timedelta(days=1)
        if TODAY.weekday() in days and sid == "os":
            records.append([sid, TODAY.isoformat(), "09:00", "09:55", "present"])
        if TODAY.weekday() in days and sid == "cn":
            records.append([sid, TODAY.isoformat(), "10:00", "10:55", "skipped"])
        db.session.add(subject)
        db.session.flush()
        subject.semester = db.session.get(Semester, "s1")
        save_records(subject, records)
        for weekday in days:
            number += 1
            db.session.add(Timetable(id=f"p{number}", uid="u1", sid="s1", suid=sid,
                                     day=dt.date(2024, 1, 1 + weekday).strftime("%A"),
                                     start_time=dt.time(hour), end_time=dt.time(hour, 55)))
    db.session.commit()

def capture(page, name, path=None, full=True):
    if path:
        page.goto(BASE + path)
    page.evaluate("document.fonts.ready")
    page.wait_for_timeout(1200)    # lets the dashboard rings finish drawing
    page.screenshot(path=OUT / f"{name}.png", full_page=full)
    print("saved", name)

def run(prepare=lambda context: None, **launch):
    smtplib.SMTP = MagicMock()
    app = create_app(ScreenshotConfig)
    with app.app_context():
        db.create_all()
        seed()
    server = make_server("127.0.0.1", 5055, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    OUT.mkdir(exist_ok=True)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(**launch)

        def new_page(width, height):
            context = browser.new_context(viewport={"width": width, "height": height},
                                          device_scale_factor=2)
            prepare(context)
            return context.new_page()

        page = new_page(1280, 800)
        capture(page, "landing", "/")
        capture(page, "signup", "/auth/signup")
        capture(page, "login", "/auth/login")
        page.goto(BASE + "/auth/signup")
        page.fill("#username", "Ravi")
        page.fill("#email", "ravi@example.com")
        page.fill("#password", "screenshots123")
        page.press("#password", "Enter")
        page.wait_for_url("**/auth/verify/**")
        capture(page, "verification")

        def log_in(page):
            page.goto(BASE + "/auth/login")
            page.fill("#email", EMAIL)
            page.fill("#password", PASSWORD)
            page.press("#password", "Enter")
            page.wait_for_load_state()
            page.goto(BASE + "/semesters/s1/change")

        page = new_page(1280, 800)
        log_in(page)
        capture(page, "dashboard", "/")
        capture(page, "semesters", "/semesters")
        capture(page, "create-semester", "/semesters/create")
        capture(page, "edit-semester", "/semesters/s1/edit")
        capture(page, "subjects", "/subjects")
        capture(page, "create-subject", "/subjects/create")
        capture(page, "edit-subject", "/subjects/os/edit")

        page.goto(BASE + f"/attendance/mark/{TODAY}")
        if page.locator(".skipped-classes summary").count():
            page.click(".skipped-classes summary")
        capture(page, "mark-attendance")

        page.goto(BASE + "/timetables")
        capture(page, "timetable")
        page.locator(".edit-period > summary .period-item-subject").first.click()
        capture(page, "edit-period", full=False)

        capture(page, "history", "/attendance/history", full=False)

        phone = new_page(390, 844)
        log_in(phone)
        capture(phone, "mobile-dashboard", "/", full=False)
        capture(phone, "mobile-mark-attendance", f"/attendance/mark/{TODAY}", full=False)

        browser.close()
    server.shutdown()

if __name__ == "__main__":
    run()
