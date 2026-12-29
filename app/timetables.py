from flask import Blueprint, flash, redirect, render_template, request, abort, session, url_for
from flask_login import login_required
#---------------------------------------------------------
from .exts import db
from .models import Timetable, Subject, Semester
from .forms import TimetableForm
#---------------------------------------------------------
from random import choices
from string import ascii_uppercase, ascii_lowercase, digits
from datetime import date, datetime, timedelta

timetables_bp = Blueprint("timetables", __name__)

def parse_time(value):
    try:
        return datetime.strptime(value or "", "%H:%M").time()
    except ValueError:
        return None

def records_before(semester_id, date):
    """True if any attendance in the semester is recorded before this date."""
    day = date.strftime("%Y-%m-%d")
    return any(record[1] < day
               for subject in Subject.query.filter_by(sid=semester_id).all()
               for record in subject.date_times or [])

def marked_dates(row):
    """The dates on which this version of a period already has a record."""
    subject = Subject.query.filter_by(id=row.suid, sid=row.sid).first()
    start = row.start_time.strftime("%H:%M")
    dates = [datetime.strptime(record[1], "%Y-%m-%d").date()
             for record in (subject.date_times or [] if subject else []) if record[2] == start]
    return [day for day in dates if day.strftime("%A") == row.day and row.active_on(day)]

def period_error(semester_id, subject_id, day, start_time, end_time, first=None, last=None, period_id=None):
    """A message describing what is wrong with the period, or None if it is fine."""
    weekdays = [value for value, _ in TimetableForm.weekday.kwargs["choices"]]
    if not Subject.query.filter_by(id=subject_id, sid=semester_id).first():
        return "Please select a subject."
    if day not in weekdays:
        return "Please select a day of the week."
    if not start_time or not end_time:
        return "Please enter a start time and an end time."
    if start_time >= end_time:
        return "Start time must be before end time."

    names = {subject.id: subject.name for subject in Subject.query.filter_by(sid=semester_id).all()}
    for row in Timetable.query.filter_by(sid=semester_id, day=day).order_by(Timetable.start_time).all():
        # The period being edited cannot clash with itself; periods that only touch are fine
        if row.id == period_id or row.suid not in names:
            continue
        # Versions that never apply on the same date cannot clash
        if ((first and row.effective_to and row.effective_to < first)
                or (last and row.effective_from and row.effective_from > last)):
            continue
        if row.start_time < end_time and row.end_time > start_time:
            return (f"This clashes with {names[row.suid]} on {day}, "
                    f"{row.start_time.strftime('%H:%M')} to {row.end_time.strftime('%H:%M')}.")
    return None

@timetables_bp.route("/timetables", methods=["GET", "POST"])
@login_required
def manage_timetables():
    semester_id = session.get("current_semester_id")
    if getattr(Semester.query.filter_by(id=semester_id).first(), "uid", None) == session.get("current_user_id"):
        names = {i.id: i.name for i in Subject.query.filter_by(sid=semester_id).all()}
        # Versions that ended, or end today, are history
        rows = [row for row in Timetable.query.filter_by(sid=semester_id).order_by(Timetable.start_time).all()
                if row.effective_to is None or row.effective_to > date.today()]
        # Rows whose subject no longer exists are left out
        timetable_by_day = [
            (day, [(names[row.suid], row) for row in rows if row.day == day and row.suid in names])
            for day in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
        ]
        form = TimetableForm()
        form.subject.choices = list(names.items())
        return render_template("view_timetable.html", timetable_by_day=timetable_by_day, form=form)
    else:
        flash("Please select a valid semester to manage timetable entries.", category="warning")
        return redirect(url_for("semesters.list_semesters"))

@timetables_bp.route("/timetables/add", methods=["POST"])
@login_required
def create_timetable():
    semester_id = session.get("current_semester_id")
    if getattr(Semester.query.filter_by(id=semester_id).first(), "uid", None) == session.get("current_user_id"):
        session["_flashes"] = []
        chars = ascii_uppercase + ascii_lowercase + digits

        if request.method == "POST":
            semester_id = session.get("current_semester_id")
            subject_id = request.form.get("subject")
            day_of_week = request.form.get("weekday")
            start_time_str = request.form.get("start_time")
            end_time_str = request.form.get("end_time")
            uid = session.get("current_user_id")
            id = "".join(choices(chars, k=5))
            start_time, end_time = parse_time(start_time_str), parse_time(end_time_str)

            # While setting up, a new period covers the whole semester
            first = date.today() if records_before(semester_id, date.today()) else None

            error = period_error(semester_id, subject_id, day_of_week, start_time, end_time, first)
            if error:
                flash(error, category="error")
            else:
                timetable_entry = Timetable(id=id, uid=uid, sid=semester_id, suid=subject_id, day=day_of_week, start_time=start_time, end_time=end_time, effective_from=first) #pyright:ignore
                db.session.add(timetable_entry)
                db.session.commit()
        return redirect(url_for("timetables.manage_timetables"))
    else:
        flash("Please select a valid semester to add timetable entries.", category="warning")
        return redirect(url_for("semesters.list_semesters"))

@timetables_bp.route("/timetables/<period_id>/edit", methods=["GET", "POST"])
@login_required
def edit_period(period_id):
    semester_id = session.get("current_semester_id")
    if getattr(Semester.query.filter_by(id=semester_id).first(), "uid", None) == session.get("current_user_id"):
        period = Timetable.query.filter_by(id=period_id, sid=semester_id).first()
        if not period or (period.effective_to and period.effective_to <= date.today()):
            flash("Period not found.", category="error")
            return redirect(url_for("timetables.manage_timetables"))

        if request.method == "POST":
            subject_id = request.form.get("subject")
            day_of_week = request.form.get("weekday")
            start_time = parse_time(request.form.get("start_time"))
            end_time = parse_time(request.form.get("end_time"))

            today = date.today()
            marked = marked_dates(period)
            # A class already marked today keeps the old version for today
            first = today + timedelta(days=1) if today in marked else today
            # Once any attendance exists, past weeks are history and stay as they were
            in_use = records_before(semester_id, today) or today in marked
            new_version = (in_use
                           and (period.effective_from is None or period.effective_from < first))
            new_from = first if new_version else period.effective_from

            error = period_error(semester_id, subject_id, day_of_week, start_time, end_time,
                                 new_from, period.effective_to, period.id)
            unchanged = (subject_id, day_of_week, start_time, end_time) == (
                period.suid, period.day, period.start_time, period.end_time)

            if error:
                flash(error, category="error")
            elif not unchanged:
                if new_version:
                    replacement = Timetable(
                        id="".join(choices(ascii_uppercase + ascii_lowercase + digits, k=5)),
                        uid=period.uid, sid=period.sid, suid=subject_id, day=day_of_week,
                        start_time=start_time, end_time=end_time,
                        effective_from=first, effective_to=period.effective_to) #pyright:ignore
                    db.session.add(replacement)
                    period.effective_to = first - timedelta(days=1)
                else:
                    period.suid, period.day = subject_id, day_of_week
                    period.start_time, period.end_time = start_time, end_time
                db.session.commit()
                flash("Period updated successfully.", category="success")

        return redirect(url_for("timetables.manage_timetables"))
    else:
        flash("Please select a valid semester to edit timetable entries.", category="warning")
        return redirect(url_for("semesters.list_semesters"))

@timetables_bp.route("/timetables/<period_id>/delete", methods=["POST"])
@login_required
def delete_period(period_id):
    semester_id = session.get("current_semester_id")
    if getattr(Semester.query.filter_by(id=semester_id).first(), "uid", None) == session.get("current_user_id"):
        period = Timetable.query.filter_by(id=period_id, sid=semester_id).first()
        if period:
            today = date.today()
            marked = marked_dates(period)
            last = today if today in marked else today - timedelta(days=1)
            in_use = marked or records_before(semester_id, today)

            # Ending a period keeps its past classes counted; an unused one is removed
            if in_use and (period.effective_from is None or period.effective_from <= last):
                period.effective_to = min(last, period.effective_to or last)
            else:
                db.session.delete(period)
            db.session.commit()
            flash("Period deleted successfully.", category="success")
        else:
            flash("Period not found or you do not have permission to delete it.", category="error")
        return redirect(url_for("timetables.manage_timetables"))
    else:
        flash("Please select a valid semester to delete timetable entries.", category="warning")
        return redirect(url_for("semesters.list_semesters"))
