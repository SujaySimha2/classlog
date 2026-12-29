import pytest

from app.models import Subject, Timetable
from conftest import db

def form(name="Physics", minimum="75", code="PH101"):
    return {"name": name, "min_attendance": minimum, "code": code}

@pytest.mark.parametrize("minimum", ["0", "75", "82.5", "100"])
def test_create(user_client, minimum):
    assert user_client.post("/subjects/create", data=form(minimum=minimum)).location == "/subjects"
    assert Subject.query.filter_by(name="Physics").one().min_attendance == float(minimum)

@pytest.mark.parametrize("data", [
    form(name=""), form(name="   "), form(minimum=""), form(minimum="abc"),
    form(minimum="-1"), form(minimum="101"), form(minimum="nan"), form(minimum="inf"),
])
def test_create_rejects_bad_input(user_client, data):
    assert user_client.post("/subjects/create", data=data).status_code == 200
    assert Subject.query.count() == 1

def test_edit(user_client):
    user_client.post("/subjects/m/edit", data=form("Algebra", "80"))
    db.session.expire_all()
    subject = db.session.get(Subject, "m")
    assert (subject.name, subject.min_attendance) == ("Algebra", 80)

def test_bad_edit_changes_nothing(user_client):
    user_client.post("/subjects/m/edit", data=form("", "80"))
    db.session.expire_all()
    assert db.session.get(Subject, "m").name == "Maths"

def test_delete_removes_its_periods(user_client, make):
    make.period()
    user_client.post("/subjects/m/delete")
    assert (Subject.query.count(), Timetable.query.count()) == (0, 0)

def test_cannot_touch_someone_elses_subject(user_client, make):
    make.user(id="u2", email="other@example.com")
    make.semester(id="s2", uid="u2")
    make.subject(id="x", uid="u2", sid="s2")
    user_client.post("/subjects/x/edit", data=form())
    user_client.post("/subjects/x/delete")
    assert db.session.get(Subject, "x").name == "Maths"
