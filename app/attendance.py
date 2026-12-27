from flask import Blueprint, render_template, redirect, url_for, session, request, flash
from flask_login import login_required
from sqlalchemy.orm.attributes import flag_modified
#---------------------------------------------------------
from .exts import db
from .models import Subject, Semester, Timetable, Holiday
from .forms import AttendanceForm
#---------------------------------------------------------
import datetime
from random import choices
from string import ascii_uppercase, ascii_lowercase, digits

attendance_bp = Blueprint("attendance", __name__)

chars = ascii_uppercase + ascii_lowercase + digits

def parse_date(value):
    """The date for a "YYYY-MM-DD" string, or None if it is missing or malformed."""
    try:
        day = datetime.datetime.strptime(value or "", "%Y-%m-%d").date()
    except ValueError:
        return None
    return day if day.isoformat() == value else None

def find_record(records, date, start):
    """Index of the live (not skipped) record at this date and start time, or None."""
    for i, record in enumerate(records):
        if record[1] == date and record[2] == start and record[4] != "skipped":
            return i
    return None

def put_record(records, new_record):
    """New list holding exactly one record for new_record's date and start time."""
    slot = (new_record[1], new_record[2])
    result, placed = [], False
    for record in records:
        if (record[1], record[2]) != slot:
            result.append(record)
        elif not placed:
            result.append(new_record)
            placed = True
    if not placed:
        result.append(new_record)
    return result

def remove_record(records, date, start):
    return [record for record in records if (record[1], record[2]) != (date, start)]

def save_records(subject, records):
    """Stores the list and recalculates the percentage. The caller commits."""
    present = sum(1 for record in records if record[4] == "present")
    held = sum(1 for record in records if record[4] in ("present", "absent"))
    subject.date_times = records
    subject.attendance = (present / held) * 100 if held else 0
    flag_modified(subject, "date_times")

def timetable_rows_at(semester_id, date, start):
    """Timetable rows on this date's weekday that begin at this start time."""
    day = datetime.datetime.strptime(date, "%Y-%m-%d").strftime("%A")
    return [row for row in Timetable.query.filter_by(sid=semester_id, day=day).all()
            if row.start_time.strftime("%H:%M") == start]

@attendance_bp.route("/attendance/mark/manual", methods=["GET", "POST"])
@login_required
def mark_attendance_manual():
    semester_id = session.get("current_semester_id")
    if Semester.query.filter_by(id=semester_id).first().uid == session.get("current_user_id"): #pyright:ignore
        subject_names = [i.name for i in Subject.query.filter_by(sid=semester_id).all()]
        subject_codes = [i.id for i in Subject.query.filter_by(sid=semester_id).all()]
        subjects = list(zip(subject_codes, subject_names))
        form = AttendanceForm()
        form.subject.choices = subjects
        if request.method == "POST":
            subject_code = request.form.get("subject")
            date_str = request.form.get("date")
            start_time_str = request.form.get("start_time")
            end_time_str = request.form.get("end_time")
            status = request.form.get("status")

            if not subject_code:
                flash("Please select a subject.", category="error")
                return redirect(url_for("attendance.mark_attendance_manual"))
            elif not date_str:
                flash("Please select a date.", category="error")
                return redirect(url_for("attendance.mark_attendance_manual"))
            elif not start_time_str:
                flash("Please select a start time.", category="error")
                return redirect(url_for("attendance.mark_attendance_manual"))
            elif not end_time_str:
                flash("Please select an end time.", category="error")
                return redirect(url_for("attendance.mark_attendance_manual"))
            elif datetime.datetime.strptime(start_time_str, "%H:%M") >= datetime.datetime.strptime(end_time_str, "%H:%M"):
                flash("Start time must be before end time.", category="error")
                return redirect(url_for("attendance.mark_attendance_manual"))
            elif datetime.datetime.strptime(date_str, "%Y-%m-%d").date() < Semester.query.filter_by(id=semester_id).first().start_date or datetime.datetime.strptime(date_str, "%Y-%m-%d").date() > Semester.query.filter_by(id=semester_id).first().end_date: #pyright:ignore
                flash("Date must be within the semester duration.", category="error")
                return redirect(url_for("attendance.mark_attendance_manual"))

            subject = Subject.query.filter_by(id=subject_code, sid=semester_id).first()
            if subject:
                attendance_list = list(subject.date_times)
                attendance_list.append([subject_code, date_str, start_time_str, end_time_str, status])
                subject.date_times = attendance_list

                present_count = sum(1 for record in attendance_list if record[4] == "present")
                total_count = len(attendance_list)
                subject.attendance = float((present_count / total_count) * 100) if total_count > 0 else 0

                db.session.add(subject)
                db.session.commit()
                flash("Attendance updated successfully.", category="success")
                return redirect(url_for("attendance.mark_attendance_manual"))
            else:
                flash("Subject not found.", category="error")
                return redirect(url_for("attendance.mark_attendance_manual"))
        return render_template("attendance.html", form=form)
    else:
        flash("Please select a valid semester to mark attendance.", category="warning")
        return redirect(url_for("semesters.list_semesters"))

@attendance_bp.route("/attendance/mark", methods=["GET", "POST"])
@attendance_bp.route("/attendance/mark/<date>", methods=["GET", "POST"])
@login_required
def mark_attendance(date=None):
    semester_id = session.get("current_semester_id")
    semester = Semester.query.filter_by(id=semester_id).first()
    if not semester or semester.uid != session.get("current_user_id"):
        flash("Please select a valid semester to mark attendance.", category="warning")
        return redirect(url_for("semesters.list_semesters"))
    # "Today" is worked out on every request, not once when the server starts
    date = parse_date(date) if date else datetime.date.today()
    if not date:
        flash("Invalid date.", category="error")
        return redirect(url_for("attendance.mark_attendance"))
    is_holiday = False
    if Holiday.query.filter_by(sid=semester_id, date=date).first():
        is_holiday = True
    periods = []
    user_subjects = Subject.query.filter_by(sid=semester_id).all()
    subjects_by_id = {subject.id: subject for subject in user_subjects}
    date_str = date.strftime("%Y-%m-%d")
    day_records = [(subject, record) for subject in user_subjects
                   for record in (subject.date_times or []) if record[1] == date_str]
    rows = [row for row in Timetable.query.filter_by(sid=semester_id, day=date.strftime("%A")).all()
            if row.suid in subjects_by_id]
    claimed = set()    # positions in day_records already shown on a card
    matches = {}       # timetable row id -> (owner subject, record)

    def claim(row, same_subject):
        start = row.start_time.strftime("%H:%M")
        for i, (owner, record) in enumerate(day_records):
            if (i not in claimed and record[2] == start and record[4] != "skipped"
                    and (owner.id == row.suid) == same_subject):
                claimed.add(i)
                matches[row.id] = (owner, record)
                return

    # Pass 1: each row's own record. Pass 2: another subject's record (a replacement).
    for same_subject in (True, False):
        for row in rows:
            if row.id not in matches:
                claim(row, same_subject)

    for row in rows:
        planned = subjects_by_id[row.suid]
        start = row.start_time.strftime("%H:%M")
        end = row.end_time.strftime("%H:%M")
        owner, status, replaced_by = planned, None, None
        if row.id in matches:
            owner, record = matches[row.id]
            start, end, status = record[2], record[3], record[4]
            if owner.id != planned.id:
                replaced_by = planned.name    # the subject that was replaced
        # Pass 3: no live record, so check for the row's own "not held" marker
        elif any(o.id == row.suid and r[2] == start and r[4] == "skipped" for o, r in day_records):
            status = "skipped"
        periods.append({"id": row.id, "subject_id": owner.id, "subject_name": owner.name,
                        "start_time": start, "end_time": end, "status": status,
                        "replaced_by": replaced_by, "extra": False})

    # Live records that no row claimed are extra classes
    for i, (owner, record) in enumerate(day_records):
        if i not in claimed and record[4] != "skipped":
            periods.append({"id": None, "subject_id": owner.id, "subject_name": owner.name,
                            "start_time": record[2], "end_time": record[3], "status": record[4],
                            "replaced_by": None, "extra": True})
    form = AttendanceForm()
    form.subject.choices = [(subject.id, subject.name) for subject in user_subjects]
    return render_template("attendance_timetable.html", display_date=date, prev_date=(date - datetime.timedelta(days=1)), next_date=(date + datetime.timedelta(days=1)), is_holiday=is_holiday, periods=sorted(periods, key=lambda x: x["start_time"]), selected_date=date.strftime("%Y-%m-%d"), form=form)

@attendance_bp.route("/attendance/save", methods=["POST"])
@login_required
def save_record():
    semester_id = session.get("current_semester_id")
    mode = request.form.get("mode")
    date = request.form.get("date", "")
    start_time = request.form.get("start_time", "")
    end_time = request.form.get("end_time", "")
    status = request.form.get("status")

    def back(message, category="error"):
        flash(message, category=category)
        return redirect(url_for("attendance.mark_attendance", date=date or None))

    semester = Semester.query.filter_by(id=semester_id).first()
    subject = Subject.query.filter_by(id=request.form.get("subject"), sid=semester_id).first()
    if not semester or not subject or subject.user.id != session.get("current_user_id"):
        return back("Subject not found or you do not have permission to mark attendance.")

    try:
        day = datetime.datetime.strptime(date, "%Y-%m-%d").date()
        start = datetime.datetime.strptime(start_time, "%H:%M")
        end = datetime.datetime.strptime(end_time, "%H:%M")
    except ValueError:
        date = ""
        return back("Please enter a valid date, start time and end time.")
    if not semester.start_date <= day <= semester.end_date:
        return back("Date must be within the semester duration.")
    if start >= end:
        return back("Start time must be before end time.")
    if status not in ("present", "absent") or mode not in ("add", "edit"):
        return back("Invalid attendance request.")

    old_subject, old_start = None, None
    if mode == "edit":
        old_subject = Subject.query.filter_by(id=request.form.get("old_subject"), sid=semester_id).first()
        old_start = request.form.get("old_start")
        if not old_subject or not old_start:
            return back("The record being edited was not found.")

    new_record = [subject.id, date, start_time, end_time, status]
    moved = mode == "add" or (old_subject.id, old_start) != (subject.id, start_time)

    # Never silently overwrite a different class that is already recorded there
    if moved:
        records = subject.date_times or []
        index = find_record(records, date, start_time)
        if index is not None and records[index] != new_record:
            return back("Attendance record already exists for this time.")

    # Work on one copy of each involved subject's list, so old and new can be the same subject
    lists = {subject.id: list(subject.date_times or [])}
    involved = {subject.id: subject}
    if old_subject:
        involved[old_subject.id] = old_subject
        lists.setdefault(old_subject.id, list(old_subject.date_times or []))
        lists[old_subject.id] = remove_record(lists[old_subject.id], date, old_start)

    lists[subject.id] = put_record(lists[subject.id], new_record)

    # If the class left a timetable slot, keep that slot from reappearing as unmarked
    if old_subject and moved:
        for row in timetable_rows_at(semester_id, date, old_start):
            if row.suid == old_subject.id:
                marker = [old_subject.id, date, old_start, row.end_time.strftime("%H:%M"), "skipped"]
                lists[old_subject.id] = put_record(lists[old_subject.id], marker)

    for subject_id, involved_subject in involved.items():
        save_records(involved_subject, lists[subject_id])
    db.session.commit()
    return back("Attendance updated successfully.", "success")

@attendance_bp.route("/attendance/mark/period", methods=["POST"])
@login_required
def mark_period():
    semester_id = session.get("current_semester_id")
    date = request.form.get("date")
    status = request.form.get("status")
    period = Timetable.query.filter_by(id=request.form.get("period_id"), sid=semester_id).first()
    subject = Subject.query.filter_by(id=period.suid, sid=semester_id).first() if period else None

    if (subject and subject.user.id == session.get("current_user_id")
            and parse_date(date) and status in ("present", "absent")):
        record = [subject.id, date, period.start_time.strftime("%H:%M"),
                  period.end_time.strftime("%H:%M"), status]
        save_records(subject, put_record(subject.date_times or [], record))
        db.session.commit()
        flash("Attendance updated successfully.", category="success")
    else:
        flash("Subject or period not found or you do not have permission to mark attendance.", category="error")
    return redirect(url_for("attendance.mark_attendance", date=date if parse_date(date) else None))

@attendance_bp.route("/attendance/mark/all", methods=["POST"])
@login_required
def mark_all():
    semester_id = session.get("current_semester_id")
    date = request.form.get("date")
    status = request.form.get("status")
    if not parse_date(date) or status not in ("present", "absent"):
        flash("Invalid attendance request.", category="error")
        return redirect(url_for("attendance.mark_attendance"))

    subjects = {subject.id: subject for subject in Subject.query.filter_by(sid=semester_id).all()
                if subject.user.id == session.get("current_user_id")}
    lists = {}    # subject id -> working copy, only for subjects that change

    # Unmarked timetable periods: add them
    for period_id in request.form.getlist("period_ids"):
        period = Timetable.query.filter_by(id=period_id, sid=semester_id).first()
        if period and period.suid in subjects:
            records = lists.get(period.suid, list(subjects[period.suid].date_times or []))
            record = [period.suid, date, period.start_time.strftime("%H:%M"),
                      period.end_time.strftime("%H:%M"), status]
            lists[period.suid] = put_record(records, record)

    # Already recorded classes: only change their status
    for target in request.form.getlist("record_targets"):
        subject_id, start_time, _ = target.split("|")
        if subject_id in subjects:
            records = lists.get(subject_id, list(subjects[subject_id].date_times or []))
            index = find_record(records, date, start_time)
            if index is not None:
                lists[subject_id] = put_record(records, records[index][:4] + [status])

    for subject_id, records in lists.items():
        save_records(subjects[subject_id], records)
    db.session.commit()
    flash("Attendance updated successfully.", category="success")
    return redirect(url_for("attendance.mark_attendance", date=date))

@attendance_bp.route("/attendance/mark/skip", methods=["GET", "POST"])
@login_required
def skip_period():
    semester_id = session.get("current_semester_id")
    date = request.args.get("date")
    start_time = request.args.get("start_time")
    subject = Subject.query.filter_by(id=request.args.get("subject_id"), sid=semester_id).first()

    if not (subject and subject.user.id == session.get("current_user_id") and parse_date(date) and start_time):
        flash("Subject not found or you do not have permission to mark attendance.", category="error")
        return redirect(url_for("attendance.mark_attendance", date=date if parse_date(date) else None))

    save_records(subject, remove_record(subject.date_times or [], date, start_time))

    # Mark the timetable slot itself as not held. For a replacement card this is
    # the replaced subject, not the one whose record was just removed.
    for row in timetable_rows_at(semester_id, date, start_time):
        owner = Subject.query.filter_by(id=row.suid, sid=semester_id).first()
        if owner and find_record(owner.date_times or [], date, start_time) is None:
            marker = [owner.id, date, start_time, row.end_time.strftime("%H:%M"), "skipped"]
            save_records(owner, put_record(owner.date_times or [], marker))

    db.session.commit()
    flash("Attendance updated successfully.", category="success")
    return redirect(url_for("attendance.mark_attendance", date=date if parse_date(date) else None))

@attendance_bp.route("/attendance/mark/holiday", methods=["GET", "POST"])
@login_required
def mark_holiday():
    date = request.args.get("date")
    semester_id = session.get("current_semester_id")
    date = parse_date(date)
    if not date:
        flash("Invalid date.", category="error")
        return redirect(url_for("attendance.mark_attendance"))
    if not Holiday.query.filter_by(sid=semester_id, date=date).first():
        id = "".join(choices(chars, k=5))
        uid = session.get("current_user_id")
        holiday = Holiday(id=id, uid=uid, sid=semester_id, date=date) #pyright:ignore
        db.session.add(holiday)
        db.session.commit()
        flash("Holiday marked successfully.", category="success")
    else:
        flash("Holiday already marked for this date.", category="warning")
    return redirect(url_for("attendance.mark_attendance", date=date.strftime("%Y-%m-%d")))

@attendance_bp.route("/attendance/unmark/holiday", methods=["GET", "POST"])
@login_required
def unmark_holiday():
    date = request.args.get("date")
    semester_id = session.get("current_semester_id")
    date = parse_date(date)
    if not date:
        flash("Invalid date.", category="error")
        return redirect(url_for("attendance.mark_attendance"))
    holiday = Holiday.query.filter_by(sid=semester_id, date=date).first()
    if holiday:
        db.session.delete(holiday)
        db.session.commit()
        flash("Holiday unmarked successfully.", category="success")
    else:
        flash("No holiday found for this date.", category="warning")
    return redirect(url_for("attendance.mark_attendance", date=date.strftime("%Y-%m-%d")))

@attendance_bp.route("/attendance/history", methods=["GET", "POST"])
@login_required
def attendance_history():
    semester_id = session.get("current_semester_id")
    semester = Semester.query.filter_by(id=semester_id).first()
    if not semester or semester.uid != session.get("current_user_id"):
        flash("Please select a valid semester to view attendance history.", category="warning")
        return redirect(url_for("semesters.list_semesters"))

    subjects = Subject.query.filter_by(sid=semester_id).all()
    # Which subject held a class in each slot: {(date, start): subject name}
    held_by = {(record[1], record[2]): subject.name for subject in subjects
               for record in (subject.date_times or []) if record[4] != "skipped"}

    records_by_subject = {}
    for subject in subjects:
        # Sorted, converted copies: the stored records are never touched
        records_by_subject[subject.id] = [
            [record[0],
             datetime.datetime.strptime(record[1], "%Y-%m-%d").date(),
             datetime.datetime.strptime(record[2], "%H:%M").time(),
             datetime.datetime.strptime(record[3], "%H:%M").time(),
             record[4],
             held_by.get((record[1], record[2])) if record[4] == "skipped" else None]
            for record in sorted(subject.date_times or [], key=lambda r: (r[1], r[2]))
        ]
    return render_template("history.html", subjects=subjects, records_by_subject=records_by_subject,
                           form=AttendanceForm())

def record_at(records, date, start):
    """The record stored at this date and start time, whatever its status, or None."""
    return next((r for r in records if r[1] == date and r[2] == start), None)

@attendance_bp.route("/attendance/<subject_id>/delete", methods=["GET", "POST"])
@login_required
def delete_attendance(subject_id):
    semester_id = session.get("current_semester_id")
    subject = Subject.query.filter_by(id=subject_id, sid=semester_id).first()
    date = request.args.get("date")
    start = request.args.get("start")

    if not subject or subject.user.id != session.get("current_user_id"):
        flash("Subject not found or you do not have permission to delete attendance records.", category="error")
    elif not (record := record_at(subject.date_times or [], date, start)):
        flash("That record no longer exists.", category="warning")
    elif record[4] == "skipped":
        flash("A class that was not held cannot be deleted.", category="warning")
    else:
        save_records(subject, remove_record(subject.date_times, date, start))
        db.session.commit()
        flash("Attendance record deleted successfully.", category="success")
    return redirect(url_for("attendance.attendance_history"))

@attendance_bp.route("/attendance/<subject_id>/edit", methods=["POST"])
@login_required
def edit_attendance(subject_id):
    semester_id = session.get("current_semester_id")
    subject = Subject.query.filter_by(id=subject_id, sid=semester_id).first()
    old_date = request.args.get("date")
    old_start = request.args.get("start")

    if not subject or subject.user.id != session.get("current_user_id"):
        flash("Subject not found or you do not have permission to edit attendance records.", category="error")
        return redirect(url_for("attendance.attendance_history"))
    record = record_at(subject.date_times or [], old_date, old_start)
    if not record:
        flash("That record no longer exists.", category="warning")
        return redirect(url_for("attendance.attendance_history"))
    if record[4] == "skipped":
        flash("A class that was not held cannot be edited.", category="warning")
        return redirect(url_for("attendance.attendance_history"))

    date_str = request.form.get("date", "")
    start_time_str = request.form.get("start_time", "")
    end_time_str = request.form.get("end_time", "")
    status = request.form.get("status")

    def retry(message):
        flash(message, category="error")
        return redirect(url_for("attendance.attendance_history"))

    try:
        day = datetime.datetime.strptime(date_str, "%Y-%m-%d").date()
        start = datetime.datetime.strptime(start_time_str, "%H:%M")
        end = datetime.datetime.strptime(end_time_str, "%H:%M")
    except ValueError:
        return retry("Please enter a valid date, start time and end time.")
    semester = Semester.query.filter_by(id=semester_id).first()
    if start >= end:
        return retry("Start time must be before end time.")
    if not semester.start_date <= day <= semester.end_date:
        return retry("Date must be within the semester duration.")
    if status not in ("present", "absent"):
        return retry("Invalid status.")

    moved = (date_str, start_time_str) != (old_date, old_start)
    if moved and find_record(subject.date_times, date_str, start_time_str) is not None:
        return retry("Attendance record already exists for this time.")

    new_record = [subject.id, date_str, start_time_str, end_time_str, status]
    records = remove_record(subject.date_times, old_date, old_start)
    save_records(subject, put_record(records, new_record))
    db.session.commit()
    flash("Attendance updated successfully.", category="success")
    return redirect(url_for("attendance.attendance_history"))
