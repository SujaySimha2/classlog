import datetime as dt
from unittest.mock import MagicMock

import pytest
from flask import redirect

from app.exts import oauth
from app.models import User

INFO = {"email": "gina@example.com", "email_verified": True, "name": "Gina"}

@pytest.fixture
def google(app, monkeypatch):
    app.config.update(GOOGLE_CLIENT_ID="id", GOOGLE_CLIENT_SECRET="secret")
    fake = MagicMock()
    fake.authorize_redirect.side_effect = lambda url: redirect("https://google.test/?back=" + url)
    fake.authorize_access_token.return_value = {"userinfo": INFO}
    monkeypatch.setattr(oauth, "google", fake, raising=False)
    return fake

def test_start_goes_to_google(client, google):
    assert "/auth/google/callback" in client.get("/auth/google").location

def test_start_without_keys(app, client):
    app.config.update(GOOGLE_CLIENT_ID=None)
    assert client.get("/auth/google").location == "/auth/login"

def test_new_user_is_created_and_logged_in(client, google):
    assert client.get("/auth/google/callback").location == "/semesters"
    assert User.query.one().username == "Gina"
    assert client.get("/semesters").status_code == 200

def test_existing_account_is_reused(client, google, make):
    make.user(email="Gina@example.com")
    client.get("/auth/google/callback")
    assert User.query.count() == 1

@pytest.mark.parametrize("info", [None, {}, {**INFO, "email_verified": False}])
def test_unusable_replies_are_refused(client, google, info):
    google.authorize_access_token.return_value = {"userinfo": info}
    assert client.get("/auth/google/callback").location == "/auth/login"
    assert User.query.count() == 0

def test_cancelled_sign_in(client, google):
    google.authorize_access_token.side_effect = Exception("access_denied")
    assert client.get("/auth/google/callback").location == "/auth/login"

@pytest.mark.parametrize("url", ["/", "/auth/login", "/auth/signup"])
def test_button_is_shown(client, url):
    assert b'href="/auth/google"' in client.get(url).data

def test_day_view_has_a_today_link(user_client):
    page = user_client.get("/attendance/mark/2026-12-07").data
    assert b'date-nav-today" href="/attendance/mark"' in page
    today = dt.date.today()
    assert f"{today.day} {today:%B %Y}".encode() in user_client.get("/attendance/mark").data
