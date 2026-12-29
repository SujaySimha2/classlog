from datetime import date

import pytest

from app.models import Holiday, Semester, Subject, Timetable
from conftest import MONDAYS, choose_semester, db, rec

def form(name="Fifth", start="01/01/2027", end="31/05/2027"):
    return {"name": name, "start_date": start, "end_date": end}

@pytest.mark.parametrize("start, end", [("01/01/2027", "31/05/2027"), ("01-01-2027", "31-05-2027")])
def test_create_accepts_slashes_and_dashes(user_client, start, end):
    assert user_client.post("/semesters/create", data=form(start=start, end=end)).location == "/semesters"
    assert Semester.query.filter_by(name="Fifth").one().end_date == date(2027, 5, 31)

@pytest.mark.parametrize("data, message", [
    (form(name="  "), b"name cannot be empty"),
    (form(start=""), b"Please enter a start date"),
    (form(end="31/02/2027"), b"Please enter a start date"),
    (form(start="01/06/2027"), b"before end date"),
    (form(end="01/01/2027"), b"before end date"),
])
def test_create_rejects_bad_input(user_client, data, message):
    assert message in user_client.post("/semesters/create", data=data).data
    assert Semester.query.count() == 1

def test_edit_form_can_be_saved_unchanged(user_client):
    page = user_client.get("/semesters/s1/edit").data
    assert b'value="01/12/2026"' in page and b'value="31/12/2026"' in page

def test_shortening_ignores_records_and_extending_restores_them(user_client):
    subject = db.session.get(Subject, "m")
    subject.date_times = [rec("2026-12-02"), rec(MONDAYS[0], "absent")]
    subject.attendance = 50
    db.session.commit()
    user_client.post("/semesters/s1/edit", data=form("S", "04/12/2026", "31/12/2026"))
    db.session.expire_all()
    assert (subject.attendance, len(subject.date_times)) == (0, 2)
    user_client.post("/semesters/s1/edit", data=form("S", "01/12/2026", "31/12/2026"))
    db.session.expire_all()
    assert subject.attendance == 50

def test_delete_removes_everything_inside(user_client, make):
    make.period()
    make.holiday(date(2026, 12, 25))
    user_client.post("/semesters/s1/delete")
    assert [m.query.count() for m in (Semester, Subject, Timetable, Holiday)] == [0, 0, 0, 0]

def test_change_selects_only_your_own(user_client, make):
    make.user(id="u2", email="other@example.com")
    make.semester(id="s2", uid="u2")
    assert user_client.get("/semesters/s2/change").status_code == 404
    assert user_client.get("/semesters/s1/change").location == "/"

def test_cannot_edit_or_delete_someone_elses(user_client, make):
    make.user(id="u2", email="other@example.com")
    make.semester(id="s2", uid="u2")
    user_client.post("/semesters/s2/edit", data=form())
    user_client.post("/semesters/s2/delete")
    assert db.session.get(Semester, "s2").name == "Semester s2"

@pytest.mark.parametrize("url", ["/", "/subjects", "/timetables", "/attendance/mark", "/attendance/history"])
def test_pages_ask_for_a_semester_first(user_client, url):
    choose_semester(user_client, "missing")
    assert user_client.get(url).location == "/semesters"
