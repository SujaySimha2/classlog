from datetime import date, timedelta

import pytest

from conftest import MONDAYS, context_of, db, periods, rec, records_of
from app.models import Subject

def send(client, url, start="09:00", end="10:00", day="Monday", subject="m", **extra):
    return client.post(url, data={"subject": subject, "weekday": day, "start_time": start,
                                  "end_time": end, **extra})

def add(client, **kwargs):
    return send(client, "/timetables/add", **kwargs)

def edit(client, id="p1", **kwargs):
    return send(client, f"/timetables/{id}/edit", **kwargs)

def versions():
    return [(p.start_time.hour, p.effective_from, p.effective_to) for p in periods()]

def record(*dates):
    db.session.get(Subject, "m").date_times = [rec(d) for d in dates]
    db.session.commit()

@pytest.fixture
def running(user_client, make, today):
    """Mid-semester: a Monday period, marked on the 7th. Today is Wednesday the 16th."""
    make.period()
    record(MONDAYS[0])
    today(date(2026, 12, 16))
    return user_client

def test_new_period_during_setup_covers_whole_semester(user_client, today):
    add(user_client)
    assert versions() == [(9, None, None)]

def test_new_period_mid_semester_starts_today(running):
    add(running, day="Tuesday")
    [tuesday] = [p for p in periods() if p.day == "Tuesday"]
    assert tuesday.effective_from == date(2026, 12, 16)

@pytest.mark.parametrize("bad", [
    {"start": "10:00", "end": "09:00"}, {"start": "09:00", "end": "09:00"}, {"start": ""},
    {"end": "25:00"}, {"day": "Funday"}, {"subject": "missing"},
])
def test_add_rejects_bad_input(user_client, today, bad):
    add(user_client, **bad)
    assert periods() == []

@pytest.mark.parametrize("start, end, allowed", [
    ("09:00", "10:00", False), ("08:30", "09:30", False), ("09:15", "09:45", False),
    ("08:00", "11:00", False), ("10:00", "11:00", True), ("08:00", "09:00", True),
])
def test_overlaps(user_client, make, today, start, end, allowed):
    make.period()
    add(user_client, start=start, end=end)
    assert len(periods()) == (2 if allowed else 1)

def test_same_time_on_another_day_is_fine(user_client, make, today):
    make.period()
    add(user_client, day="Friday")
    assert len(periods()) == 2

def test_ended_versions_do_not_clash(user_client, make, today):
    make.period(last=date(2026, 12, 1))
    record("2026-12-01")
    today(date(2026, 12, 2))
    add(user_client)
    assert len(periods()) == 2

def test_change_keeps_the_past_and_starts_today(running):
    edit(running, start="11:00", end="12:00")
    assert versions() == [(9, None, date(2026, 12, 15)), (11, date(2026, 12, 16), None)]

def test_change_after_marking_today_starts_tomorrow(running, today):
    today(date(2026, 12, 14))
    record(MONDAYS[0], MONDAYS[1])
    edit(running, start="11:00", end="12:00")
    assert versions() == [(9, None, date(2026, 12, 14)), (11, date(2026, 12, 15), None)]

def test_edit_during_setup_is_in_place(user_client, make, today):
    make.period()
    edit(user_client, start="11:00", end="12:00")
    assert versions() == [(11, None, None)]

def test_second_edit_the_same_day_makes_no_new_version(running):
    edit(running, start="11:00", end="12:00")
    edit(running, id=periods()[-1].id, start="14:00", end="15:00")
    assert len(periods()) == 2

def test_unchanged_save_does_nothing(running):
    edit(running)
    assert versions() == [(9, None, None)]

def test_edit_rejects_overlap(running, make):
    make.period(id="p2", start=11, end=12)
    edit(running, start="11:30", end="12:30")
    assert len(periods()) == 2 and periods()[0].start_time.hour == 9

def test_a_change_never_touches_records(running):
    edit(running, start="11:00", end="12:00")
    assert records_of() == [rec(MONDAYS[0])]

def test_past_is_kept_even_if_this_period_was_never_marked(running, make):
    make.period(id="p2", day="Friday")
    edit(running, id="p2", day="Friday", start="11:00", end="12:00")
    assert [p.effective_from for p in periods() if p.day == "Friday"] == [None, date(2026, 12, 16)]

def test_delete_ends_a_period_that_has_history(running):
    running.post("/timetables/p1/delete")
    assert versions() == [(9, None, date(2026, 12, 15))]

def test_delete_removes_an_unused_period(user_client, make, today):
    make.period()
    user_client.post("/timetables/p1/delete")
    assert periods() == []

def test_delete_the_day_it_was_added(running):
    add(running, day="Tuesday")
    [tuesday] = [p for p in periods() if p.day == "Tuesday"]
    running.post(f"/timetables/{tuesday.id}/delete")
    assert len(periods()) == 1

def test_day_view_uses_the_version_for_that_date(app, running):
    edit(running, start="11:00", end="12:00")
    def starts(day):
        context = context_of(app, running, f"/attendance/mark/{day}", "attendance_timetable.html")
        return [p["start_time"] for p in context["periods"]]
    assert starts(MONDAYS[0]) == ["09:00"]
    assert starts(MONDAYS[1]) == ["09:00"]
    assert starts(MONDAYS[2]) == ["11:00"]

def test_page_lists_only_current_versions(app, running):
    running.post("/timetables/p1/delete")
    context = context_of(app, running, "/timetables", "view_timetable.html")
    assert not any(rows for _, rows in context["timetable_by_day"])

def test_cannot_edit_an_ended_version(running):
    running.post("/timetables/p1/delete")
    edit(running, start="11:00", end="12:00")
    assert versions() == [(9, None, date(2026, 12, 15))]
