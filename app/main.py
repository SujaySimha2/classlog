from flask import Blueprint, render_template, redirect, url_for, flash, request, session, abort
from flask_login import login_required
#---------------------------------------------------------
from .attendance import counted_records
from .exts import db
from .models import Semester, Subject, Timetable, Holiday
#---------------------------------------------------------
import math
import datetime
import calendar

index = Blueprint('index', __name__)

def count_weekdays(start_date: datetime.date, end_date: datetime.date) -> dict[str, int]:
  # Ensure start_date is before or equal to end_date
  if start_date > end_date:
    start_date, end_date = end_date, start_date

  # Total days inclusive (+1 includes both start and end dates)
  total_days = (end_date - start_date).days + 1
  full_weeks, extra_days = divmod(total_days, 7)

  # Initialize every day with the count of full weeks
  day_counts = {day: full_weeks for day in calendar.day_name}

  # Add 1 for each of the remaining days
  start_weekday = start_date.weekday()  # Monday is 0, Sunday is 6
  for i in range(extra_days):
    day_index = (start_weekday + i) % 7
    day_name = calendar.day_name[day_index]
    day_counts[day_name] += 1

  return day_counts

@index.route('/')
@login_required
def index_page():
    semester_id = session.get("current_semester_id")
    semester = Semester.query.filter_by(id=semester_id).first()
    if not semester or semester.uid != session.get("current_user_id"):
        flash("Please select a valid semester to view subjects.", category="warning")
        return redirect(url_for("semesters.list_semesters"))

    subjects = Subject.query.filter_by(sid=semester_id).all()

    # Holiday dates as "YYYY-MM-DD" strings, to match the stored records
    holiday_dates = {holiday.date.strftime("%Y-%m-%d") for holiday in Holiday.query.filter_by(sid=semester_id).all()}

    # Every record of every subject, grouped by date: {"2026-12-15": [(start, end), ...]}
    # Skipped records are included on purpose, because they still cover their slot
    records_by_date = {}
    for subject in subjects:
        for record in subject.date_times or []:
            records_by_date.setdefault(record[1], []).append((record[2], record[3]))

    # Timetable slots grouped by weekday: {"Monday": [(subject_id, start, end), ...]}
    slots_by_day = {}
    for row in Timetable.query.filter_by(sid=semester_id).all():
        slots_by_day.setdefault(row.day, []).append(
            (row.suid, row.start_time.strftime("%H:%M"), row.end_time.strftime("%H:%M"))
        )

    # Count every scheduled slot in the semester that no record covers yet,
    # including past days the user may simply have forgotten to mark
    pending = dict.fromkeys([subject.id for subject in subjects], 0)
    current_date = semester.start_date
    while current_date <= semester.end_date:
        date_str = current_date.strftime("%Y-%m-%d")
        if date_str not in holiday_dates:
            day_records = records_by_date.get(date_str, [])
            for subject_id, start, end in slots_by_day.get(current_date.strftime("%A"), []):
                covered = any(rec_start < end and rec_end > start for rec_start, rec_end in day_records)
                if not covered and subject_id in pending:
                    pending[subject_id] += 1
        current_date += datetime.timedelta(days=1)

    total_counts = []
    classes_can_skip = []
    classes_to_recover = []
    for subject in subjects:
        records = counted_records(subject)
        present = sum(1 for record in records if record[4] == "present")
        absent = sum(1 for record in records if record[4] == "absent")
        remaining = pending.get(subject.id, 0)
        total = present + absent + remaining
        required = math.ceil(round(total * subject.min_attendance / 100, 6))
        can_skip = total - required - absent

        total_counts.append(total)
        if total == 0:
            classes_can_skip.append(0)
            classes_to_recover.append(0)
        elif can_skip >= 0:
            minimum = subject.min_attendance
            shortfall = minimum * (present + absent) - 100 * present
            if round(shortfall, 6) > 0:
                # Below the minimum now: classes to attend in a row to get back to it
                classes_can_skip.append(-1)
                classes_to_recover.append(math.ceil(round(shortfall / (100 - minimum), 6)))
            else:
                classes_can_skip.append(can_skip)
                classes_to_recover.append(0)
        else:
            # The minimum can't be reached even by attending every remaining class
            classes_can_skip.append(-1)
            classes_to_recover.append(-1)

    return render_template(
        'index.html',
        subjects=subjects,
        total_counts=total_counts,
        classes_can_skip=classes_can_skip,
        classes_to_recover=classes_to_recover,
        current_semester=semester
    )
