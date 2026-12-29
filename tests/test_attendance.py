import pytest

from app.models import Holiday, Subject
from conftest import MONDAYS, context_of, db, periods, rec, records_of

DAY = MONDAYS[0]

def mark(client, status="present", date=DAY, period="p1"):
    return client.post("/attendance/mark/period", data={"period_id": period, "date": date, "status": status})

def day_view(app, client, date=DAY):
    return context_of(app, client, f"/attendance/mark/{date}", "attendance_timetable.html")["periods"]

def save(client, **changes):
    data = {"mode": "add", "date": DAY, "subject": "m", "start_time": "14:00",
            "end_time": "15:00", "status": "present", **changes}
    return client.post("/attendance/save", data=data)

def skip(client, start="09:00", date=DAY, subject="m"):
    return client.post(f"/attendance/mark/skip?subject_id={subject}&date={date}&start_time={start}")

def unskip(client, start="09:00", date=DAY, subject="m"):
    return client.post(f"/attendance/mark/unskip?subject_id={subject}&date={date}&start_time={start}")

def percentage():
    db.session.expire_all()
    return db.session.get(Subject, "m").attendance

@pytest.fixture
def timetabled(user_client, make):
    make.period()
    return user_client

def test_day_view_shows_an_unmarked_period(app, timetabled):
    [period] = day_view(app, timetabled)
    assert (period["subject_name"], period["status"], period["extra"]) == ("Maths", None, False)

def test_marking_twice_keeps_one_record(timetabled):
    mark(timetabled)
    mark(timetabled, "absent")
    assert records_of() == [rec(DAY, "absent")]
    assert percentage() == 0

@pytest.mark.parametrize("data", [
    {"status": "late"}, {"date": "not-a-date"}, {"period": "missing"},
])
def test_bad_marks_are_ignored(timetabled, data):
    mark(timetabled, **data)
    assert records_of() == []

def test_mark_all(app, timetabled, make):
    make.period(id="p2", start=11, end=12)
    mark(timetabled, "absent")
    timetabled.post("/attendance/mark/all", data={
        "date": DAY, "status": "present", "period_ids": ["p2"],
        "record_targets": ["m|09:00|10:00"]})
    assert [r[4] for r in records_of()] == ["present", "present"]

def test_extra_class(app, timetabled):
    save(timetabled)
    assert [p["extra"] for p in day_view(app, timetabled)] == [False, True]

@pytest.mark.parametrize("changes", [
    {"date": "2027-01-04"}, {"date": ""}, {"start_time": "15:00"}, {"end_time": "nope"},
    {"status": "maybe"}, {"mode": "other"}, {"subject": "missing"},
])
def test_save_rejects_bad_input(timetabled, changes):
    save(timetabled, **changes)
    assert records_of() == []

def test_save_never_overwrites_another_record(timetabled):
    save(timetabled)
    save(timetabled, status="absent")
    assert records_of() == [rec(DAY, "present", "14:00", "15:00")]

def test_changing_time_leaves_no_ghost_slot(app, timetabled):
    mark(timetabled)
    save(timetabled, mode="edit", old_subject="m", old_start="09:00")
    assert sorted(r[4] for r in records_of()) == ["present", "skipped"]
    assert [p["status"] for p in day_view(app, timetabled)] == ["skipped", "present"]

def test_replacement_is_shown_on_the_slot(app, timetabled, make):
    make.subject(id="e", name="English")
    save(timetabled, subject="e", start_time="09:00", end_time="10:00")
    [period] = day_view(app, timetabled)
    assert (period["subject_name"], period["replaced_by"]) == ("English", "Maths")

def test_skipping_a_replacement_skips_the_original_slot(timetabled, make):
    make.subject(id="e", name="English")
    save(timetabled, subject="e", start_time="09:00", end_time="10:00")
    skip(timetabled, subject="e")
    assert records_of("e") == []
    assert records_of() == [rec(DAY, "skipped")]

def test_skip_and_undo(app, timetabled):
    mark(timetabled)
    skip(timetabled)
    assert records_of() == [rec(DAY, "skipped")]
    assert b"Show skipped (1)" in timetabled.get(f"/attendance/mark/{DAY}").data
    unskip(timetabled)
    assert records_of() == []
    assert day_view(app, timetabled)[0]["status"] is None

def test_undo_skip_cannot_remove_attendance(timetabled):
    mark(timetabled)
    unskip(timetabled)
    assert records_of() == [rec(DAY)]

def test_holiday_and_undo(app, timetabled):
    timetabled.post(f"/attendance/mark/holiday?date={DAY}")
    timetabled.post(f"/attendance/mark/holiday?date={DAY}")
    assert Holiday.query.count() == 1
    assert context_of(app, timetabled, f"/attendance/mark/{DAY}", "attendance_timetable.html")["is_holiday"]
    timetabled.post(f"/attendance/unmark/holiday?date={DAY}")
    assert Holiday.query.count() == 0

def test_invalid_date_in_address(timetabled):
    assert timetabled.get("/attendance/mark/yesterday").location == "/attendance/mark"

def test_history_edit_and_delete_hit_the_right_record(timetabled):
    mark(timetabled, date=MONDAYS[1])
    mark(timetabled, date=MONDAYS[0])
    timetabled.post(f"/attendance/m/edit?date={MONDAYS[1]}&start=09:00", data={
        "date": MONDAYS[1], "start_time": "09:00", "end_time": "10:00", "status": "absent"})
    assert {r[1]: r[4] for r in records_of()} == {MONDAYS[0]: "present", MONDAYS[1]: "absent"}
    timetabled.post(f"/attendance/m/delete?date={MONDAYS[0]}&start=09:00")
    assert [r[1] for r in records_of()] == [MONDAYS[1]]

def test_history_edit_cannot_collide(timetabled):
    mark(timetabled, date=MONDAYS[0])
    mark(timetabled, date=MONDAYS[1])
    timetabled.post(f"/attendance/m/edit?date={MONDAYS[1]}&start=09:00", data={
        "date": MONDAYS[0], "start_time": "09:00", "end_time": "10:00", "status": "absent"})
    assert [r[4] for r in records_of()] == ["present", "present"]

def test_skipped_rows_cannot_be_edited_or_deleted(timetabled):
    skip(timetabled)
    timetabled.post(f"/attendance/m/delete?date={DAY}&start=09:00")
    timetabled.post(f"/attendance/m/edit?date={DAY}&start=09:00", data={
        "date": DAY, "start_time": "09:00", "end_time": "10:00", "status": "present"})
    assert records_of() == [rec(DAY, "skipped")]

@pytest.mark.parametrize("extra, label", [(True, b"Moved to 14:00"), (False, b"Cancelled")])
def test_history_labels_moved_and_cancelled(timetabled, extra, label):
    skip(timetabled)
    if extra:
        save(timetabled)
    assert label in timetabled.get("/attendance/history").data

def test_history_labels_replaced(timetabled, make):
    make.subject(id="e", name="English")
    save(timetabled, subject="e", start_time="09:00", end_time="10:00")
    skip_marker = records_of() + [rec(DAY, "skipped")]
    db.session.get(Subject, "m").date_times = skip_marker
    db.session.commit()
    assert b"Replaced by English" in timetabled.get("/attendance/history").data
