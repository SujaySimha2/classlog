import pytest

from app import create_app, db
from app.models import Holiday
from conftest import SafeConfig

@pytest.mark.parametrize("url", [
    "/semesters", "/semesters/create", "/subjects", "/timetables",
    "/attendance/mark", "/attendance/history",
])
def test_pages_need_a_login(client, url):
    assert "/auth/login" in client.get(url).location

@pytest.mark.parametrize("url", [
    "/semesters/s1/delete", "/subjects/m/delete", "/timetables/p1/delete",
])
def test_changes_are_post_only(user_client, url):
    assert user_client.get(url).status_code == 405

def test_tests_never_touch_the_real_database(app):
    assert app.config["SQLALCHEMY_DATABASE_URI"] == "sqlite://"

def test_posts_without_a_csrf_token_are_refused():
    class WithCsrf(SafeConfig):
        WTF_CSRF_ENABLED = True
    app = create_app(WithCsrf)
    with app.app_context():
        db.create_all()
        response = app.test_client().post("/auth/login", data={"email": "a", "password": "b"})
        assert response.status_code == 302 and response.location == "/"

def test_malformed_bulk_mark_does_not_crash(user_client):
    response = user_client.post("/attendance/mark/all", data={
        "date": "2026-12-07", "status": "present", "record_targets": ["garbage"]})
    assert response.status_code == 302

def test_holiday_without_a_semester_does_not_crash(user_client):
    with user_client.session_transaction() as session:
        session.pop("current_semester_id")
    assert user_client.post("/attendance/mark/holiday?date=2026-12-07").status_code == 302

@pytest.mark.parametrize("action", ["skip", "unskip", "holiday"])
def test_opening_an_action_address_changes_nothing(user_client, action):
    # A GET here is read as the day view with a bad date
    response = user_client.get(f"/attendance/mark/{action}?date=2026-12-07")
    assert response.location == "/attendance/mark"
    assert Holiday.query.count() == 0

def test_visitors_see_the_landing_page(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"How many classes can you still miss?" in response.data
