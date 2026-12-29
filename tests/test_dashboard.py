from datetime import date

import pytest

from conftest import MONDAYS, context_of, db, rec
from app.models import Subject

def summary(app, client):
    context = context_of(app, client, "/", "index.html")
    return (context["total_counts"][0], context["classes_can_skip"][0], context["classes_to_recover"][0])

def record(*entries):
    db.session.get(Subject, "m").date_times = list(entries)
    db.session.commit()

def test_counts_every_matching_weekday(app, user_client, make):
    make.period()
    assert summary(app, user_client) == (4, 1, 0)

def test_five_week_months_count_five(app, user_client, make):
    make.period(day="Tuesday")
    assert summary(app, user_client)[0] == 5

def test_several_periods_add_up(app, user_client, make):
    make.period()
    make.period(id="p2", day="Tuesday")
    make.period(id="p3", start=11, end=12)
    assert summary(app, user_client)[0] == 13

def test_holidays_are_not_counted(app, user_client, make):
    make.period()
    make.holiday(date(2026, 12, 7))
    assert summary(app, user_client)[0] == 3

def test_skipped_classes_are_not_counted(app, user_client, make):
    make.period()
    record(rec(MONDAYS[0], "skipped"))
    assert summary(app, user_client)[0] == 3

def test_marked_classes_are_not_counted_twice(app, user_client, make):
    make.period()
    record(rec(MONDAYS[0]))
    assert summary(app, user_client)[0] == 4

def test_extra_classes_add_to_the_total(app, user_client, make):
    make.period()
    record(rec(MONDAYS[0], start="14:00", end="15:00"))
    assert summary(app, user_client)[0] == 5

def test_replaced_slot_counts_once(app, user_client, make):
    make.period()
    make.subject(id="e", name="English", records=[rec(MONDAYS[0], subject="e")])
    assert summary(app, user_client)[0] == 3

def test_versions_only_count_their_own_dates(app, user_client, make):
    make.period(last=date(2026, 12, 15))
    make.period(id="p2", start=11, end=12, first=date(2026, 12, 16))
    assert summary(app, user_client)[0] == 4

def test_attend_more_to_recover(app, user_client, make):
    for i, day in enumerate(["Monday", "Tuesday", "Wednesday"]):
        make.period(id=f"p{i}", day=day)
    record(*[rec(f"2026-12-0{n}", "present" if n < 4 else "absent") for n in range(1, 6)])
    assert summary(app, user_client)[1:] == (-1, 3)

def test_too_late_to_recover(app, user_client, make):
    make.period()
    record(rec(MONDAYS[0], "absent"), rec(MONDAYS[1], "absent"))
    assert summary(app, user_client)[1:] == (-1, -1)

@pytest.mark.parametrize("minimum, can_skip", [(0, 4), (50, 2), (75, 1), (100, 0)])
def test_minimum_changes_what_can_be_skipped(app, user_client, make, minimum, can_skip):
    make.period()
    db.session.get(Subject, "m").min_attendance = minimum
    db.session.commit()
    assert summary(app, user_client)[1] == can_skip

def test_no_classes_at_all(app, user_client):
    assert summary(app, user_client) == (0, 0, 0)

def test_records_outside_the_semester_are_ignored(app, user_client):
    record(rec("2026-11-02"), rec("2027-01-04", "absent"))
    assert summary(app, user_client)[0] == 0
