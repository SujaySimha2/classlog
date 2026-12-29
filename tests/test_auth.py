from datetime import datetime, timedelta

import pytest

from app import db
from app.models import LoginThrottle, PendingSignup, User
from conftest import log_in

DETAILS = {"username": "New", "email": "new@example.com", "password": "secret123"}

def sign_up(client, **changes):
    return client.post("/auth/signup", data={**DETAILS, **changes})

def pending():
    db.session.expire_all()
    return PendingSignup.query.order_by(PendingSignup.created_at.desc()).first()

def wrong_code():
    return "000000" if pending().code != "000000" else "111111"

def age_emails(**delta):
    for row in PendingSignup.query.all():
        if row.sent_at:
            row.sent_at -= timedelta(**delta)
    db.session.commit()

def test_signup_stores_details_on_the_server(client, mail):
    response = sign_up(client)
    assert response.location == f"/auth/verify/{pending().id}"
    assert pending().password_hash != DETAILS["password"]
    assert User.query.count() == 0
    assert mail.call_count == 1

def test_cookie_holds_no_code_or_password(client):
    sign_up(client)
    with client.session_transaction() as session:
        values = [str(value) for value in session.values()]
    assert not any(pending().code in value or pending().password_hash in value for value in values)

@pytest.mark.parametrize("field", ["username", "email", "password"])
def test_signup_rejects_blank_fields(client, field):
    assert sign_up(client, **{field: ""}).status_code == 200
    assert PendingSignup.query.count() == 0

def test_signup_rejects_existing_email(client, make):
    make.user(email=DETAILS["email"])
    assert b"Email already exists" in sign_up(client).data

def test_failed_email_is_reported_and_leaves_no_code(client, mail):
    mail.side_effect = OSError("no network")
    response = client.post("/auth/signup", data=DETAILS, follow_redirects=True)
    assert b"Failed to send" in response.data
    assert pending().code is None

def test_correct_code_creates_account_and_logs_in(client):
    url = sign_up(client).location
    response = client.post(url, data={"code": pending().code})
    assert response.location == "/semesters"
    assert User.query.one().verified
    assert PendingSignup.query.count() == 0
    assert client.get("/semesters").status_code == 200

def test_wrong_code_is_rejected(client):
    url = sign_up(client).location
    assert b"match" in client.post(url, data={"code": wrong_code()}).data
    assert User.query.count() == 0

def test_non_ascii_code_does_not_crash(client):
    url = sign_up(client).location
    assert client.post(url, data={"code": "१२३४५६"}).status_code == 200

def test_five_wrong_guesses_lock_the_code(client):
    url = sign_up(client).location
    for _ in range(5):
        client.post(url, data={"code": wrong_code()})
    assert b"Too many wrong" in client.post(url, data={"code": pending().code}).data
    assert User.query.count() == 0

def test_resend_resets_the_guess_count(client):
    url = sign_up(client).location
    for _ in range(5):
        client.post(url, data={"code": wrong_code()})
    age_emails(seconds=61)
    client.post("/auth/resend-verification-code")
    client.post(url, data={"code": pending().code})
    assert User.query.count() == 1

def test_expired_code_is_rejected(client):
    url = sign_up(client).location
    age_emails(minutes=11)
    assert b"expired" in client.post(url, data={"code": pending().code}).data

def test_resend_waits_sixty_seconds(client, mail):
    sign_up(client)
    client.post("/auth/resend-verification-code")
    assert mail.call_count == 1

def test_email_cap_then_fifteen_minute_pause(client, mail):
    sign_up(client)
    for _ in range(8):
        age_emails(seconds=61)
        client.post("/auth/resend-verification-code")
    assert mail.call_count == 5
    sign_up(client)    # signing up again does not reset the cap
    assert mail.call_count == 5
    age_emails(minutes=16)
    client.post("/auth/resend-verification-code")
    assert mail.call_count == 6

def test_verify_needs_the_same_browser(app, client):
    url = sign_up(client).location
    assert app.test_client().get(url).location == "/auth/signup"
    assert client.get("/auth/verify/zzzzz").location == "/auth/signup"

def test_resend_without_signup_goes_to_signup(client):
    assert client.post("/auth/resend-verification-code").location == "/auth/signup"

def test_email_registered_in_the_meantime_is_not_logged_in(client, make):
    url = sign_up(client).location
    code = pending().code
    make.user(email=DETAILS["email"])
    assert client.post(url, data={"code": code}).location == "/auth/login"
    assert User.query.count() == 1

def test_old_abandoned_signups_are_removed(client):
    sign_up(client, email="old@example.com")
    pending().created_at = datetime.now() - timedelta(days=2)
    db.session.commit()
    sign_up(client)
    assert [row.email for row in PendingSignup.query.all()] == [DETAILS["email"]]

def test_login_and_logout(client, make):
    make.user()
    assert log_in(client).location == "/"
    client.get("/auth/logout")
    assert "/auth/login" in client.get("/semesters").location

@pytest.mark.parametrize("email, password, message", [
    ("student@example.com", "nope", b"Password is incorrect"),
    ("nobody@example.com", "nope", b"Email cannot be found"),
])
def test_login_failures(client, make, email, password, message):
    make.user()
    assert message in log_in(client, email, password).data

def test_every_tenth_wrong_password_causes_a_wait(client, make):
    make.user()
    for _round in range(2):
        for _ in range(10):
            log_in(client, password="nope")
        assert b"Too many wrong" in log_in(client).data
        row = db.session.get(LoginThrottle, "student@example.com")
        db.session.refresh(row)
        row.locked_until = datetime.now() - timedelta(seconds=1)
        db.session.commit()
    assert log_in(client).location == "/"
    assert LoginThrottle.query.count() == 0

def test_nine_wrong_passwords_do_not_lock(client, make):
    make.user()
    for _ in range(9):
        log_in(client, password="nope")
    assert log_in(client).location == "/"
