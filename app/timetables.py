from flask import Blueprint, flash, redirect, render_template, request, abort, session, url_for
from flask_login import login_required
#---------------------------------------------------------
from .exts import db
from .models import Timetable, Subject, Semester
from .forms import TimetableForm
from .attendance import save_records
#---------------------------------------------------------
from random import choices
from string import ascii_uppercase, ascii_lowercase, digits
from datetime import datetime

timetables_bp = Blueprint("timetables", __name__)

def parse_time(value):
    try:
        return datetime.strptime(value or "", "%H:%M").time()
    except ValueError:
        return None

def move_records(period, old_start, old_end):
    """
    Keeps recorded classes attached to a period whose times changed.
    Returns how many records moved. The caller commits.
    """
    new_start = period.start_time.strftime("%H:%M")
    new_end = period.end_time.strftime("%H:%M")
    subject = Subject.query.filter_by(id=period.suid, sid=period.sid).first()
    # Another period of this subject still starts at the old time: its records stay
    shared = any(row.id != period.id and row.start_time.strftime("%H:%M") == old_start
                 for row in Timetable.query.filter_by(sid=period.sid, suid=period.suid, day=period.day).all())
    if not subject or shared or (old_start, old_end) == (new_start, new_end):
        return 0

    records = [list(record) for record in (subject.date_times or [])]
    taken = {(record[1], record[2]) for record in records}
    moved = 0
    for record in records:
        if record[2] != old_start or datetime.strptime(record[1], "%Y-%m-%d").strftime("%A") != period.day:
            continue
        # Never stack two records on one slot
        if new_start != old_start and (record[1], new_start) in taken:
            continue
        # An end time that was changed for one particular day is kept, if it still makes sense
        if record[3] == old_end or record[3] <= new_start:
            record[3] = new_end
        record[2] = new_start
        moved += 1

    if moved:
        save_records(subject, records)
    return moved

def period_error(semester_id, subject_id, day, start_time, end_time, period_id=None):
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
        rows = Timetable.query.filter_by(sid=semester_id).order_by(Timetable.start_time).all()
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

            error = period_error(semester_id, subject_id, day_of_week, start_time, end_time)
            if error:
                flash(error, category="error")
            else:
                timetable_entry = Timetable(id=id, uid=uid, sid=semester_id, suid=subject_id, day=day_of_week, start_time=start_time, end_time=end_time) #pyright:ignore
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
        if not period:
            flash("Period not found.", category="error")
            return redirect(url_for("timetables.manage_timetables"))

        if request.method == "POST":
            subject_id = request.form.get("subject")
            day_of_week = request.form.get("weekday")
            start_time_str = request.form.get("start_time")
            end_time_str = request.form.get("end_time")

            start_time, end_time = parse_time(start_time_str), parse_time(end_time_str)
            error = period_error(semester_id, subject_id, day_of_week, start_time, end_time, period.id)
            if error:
                flash(error, category="error")
            else:
                old_subject_id, old_day = period.suid, period.day
                old_start = period.start_time.strftime("%H:%M")
                old_end = period.end_time.strftime("%H:%M")

                period.suid = subject_id
                period.day = day_of_week
                period.start_time = start_time
                period.end_time = end_time
                # Records only follow a change of time, not of subject or weekday
                moved = 0
                if (period.suid, period.day) == (old_subject_id, old_day):
                    moved = move_records(period, old_start, old_end)
                db.session.commit()
                message = "Period updated successfully."
                if moved:
                    message += f" Recorded classes moved with it: {moved}."
                flash(message, category="success")
                return redirect(url_for("timetables.manage_timetables"))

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
            db.session.delete(period)
            db.session.commit()
            flash("Period deleted successfully.", category="success")
        else:
            flash("Period not found or you do not have permission to delete it.", category="error")
        return redirect(url_for("timetables.manage_timetables"))
    else:
        flash("Please select a valid semester to delete timetable entries.", category="warning")
        return redirect(url_for("semesters.list_semesters"))
