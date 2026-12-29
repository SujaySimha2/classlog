"""
Shared fixtures. Every test gets a fresh in-memory database, and no email is ever sent.
The sample semester is December 2026, which starts on a Tuesday and has four Mondays.
"""
import datetime as dt
import smtplib
from contextlib import contextmanager
from unittest.mock import MagicMock

import pytest
from flask import template_rendered
from werkzeug.security import generate_password_hash

from app import create_app, db
from app.models import Holiday, Semester, Subject, Timetable, User
from config import TestConfig

class SafeConfig(TestConfig):
    """Set here as well as in config.py, so an old config.py can never expose real data."""
    TESTING = True
    SECRET_KEY = "test-secret-key"
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    WTF_CSRF_ENABLED = False

MONDAYS = ["2026-12-07", "2026-12-14", "2026-12-21", "2026-12-28"]

@pytest.fixture
def app():
    app = create_app(SafeConfig)
    with app.app_context():
        # Stop before creating or dropping anything if this is not the in-memory database
        if db.engine.url.database not in (None, "", ":memory:"):
            pytest.exit(f"Refusing to run tests against {db.engine.url.database}", returncode=1)
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()

@pytest.fixture(autouse=True)
def mail(monkeypatch):
    fake = MagicMock()
    monkeypatch.setattr(smtplib, "SMTP", fake)
    return fake

@pytest.fixture
def client(app):
    return app.test_client()

@pytest.fixture
def today(monkeypatch):
    """Call today(date) to control what the timetable routes treat as today."""
    def set_today(value):
        class FixedDate(dt.date):
            @classmethod
            def today(cls):
                return value
        monkeypatch.setattr("app.timetables.date", FixedDate)
    set_today(dt.date(2026, 12, 1))
    return set_today

class Factory:
    def user(self, id="u1", email="student@example.com", password="secret123"):
        user = User(id=id, username="Student", email=email, verified=True,
                    password_hash=generate_password_hash(password))
        db.session.add(user)
        db.session.commit()
        return user

    def semester(self, id="s1", uid="u1", start=dt.date(2026, 12, 1), end=dt.date(2026, 12, 31)):
        semester = Semester(id=id, uid=uid, name="Semester " + id, start_date=start, end_date=end)
        db.session.add(semester)
        db.session.commit()
        return semester

    def subject(self, id="m", uid="u1", sid="s1", name="Maths", minimum=75, records=None):
        subject = Subject(id=id, uid=uid, sid=sid, name=name, code=id.upper(),
                          min_attendance=minimum, date_times=records or [])
        db.session.add(subject)
        db.session.commit()
        return subject

    def period(self, id="p1", suid="m", day="Monday", start=9, end=10, sid="s1", uid="u1",
               first=None, last=None):
        period = Timetable(id=id, uid=uid, sid=sid, suid=suid, day=day,
                           start_time=dt.time(start), end_time=dt.time(end),
                           effective_from=first, effective_to=last)
        db.session.add(period)
        db.session.commit()
        return period

    def holiday(self, date, id="h1", sid="s1", uid="u1"):
        db.session.add(Holiday(id=id, uid=uid, sid=sid, date=date))
        db.session.commit()

@pytest.fixture
def make(app):
    return Factory()

def log_in(client, email="student@example.com", password="secret123"):
    return client.post("/auth/login", data={"email": email, "password": password})

def choose_semester(client, semester_id="s1"):
    with client.session_transaction() as session:
        session["current_semester_id"] = semester_id

@pytest.fixture
def user_client(client, make):
    """A logged-in user with one semester and one subject, Maths."""
    make.user()
    make.semester()
    make.subject()
    log_in(client)
    choose_semester(client)
    return client

@contextmanager
def rendered(app):
    """Collects the variables each template was rendered with."""
    seen = []
    def record(sender, template, context, **extra):
        seen.append((template.name, context))
    template_rendered.connect(record, app)
    try:
        yield seen
    finally:
        template_rendered.disconnect(record, app)

def context_of(app, client, url, template):
    with rendered(app) as seen:
        response = client.get(url)
    assert response.status_code == 200
    return next(context for name, context in seen if name == template)

def records_of(subject_id="m"):
    db.session.expire_all()
    return db.session.get(Subject, subject_id).date_times

def periods():
    db.session.expire_all()
    return Timetable.query.order_by(Timetable.start_time, Timetable.id).all()

def rec(date, status="present", start="09:00", end="10:00", subject="m"):
    return [subject, date, start, end, status]
