from flask import Blueprint, flash, redirect, render_template, request, abort, session, url_for
from flask_login import login_required
#---------------------------------------------------------
from .exts import db
from .models import Timetable, Subject, Semester
from .forms import TimetableForm
#---------------------------------------------------------
from random import choices
from string import ascii_uppercase, ascii_lowercase, digits
from datetime import datetime

timetables_bp = Blueprint("timetables", __name__)

@timetables_bp.route("/timetables", methods=["GET", "POST"])
@login_required
def manage_timetables():
    semester_id = session.get("current_semester_id")
    if Semester.query.filter_by(id=semester_id).first().uid == session.get("current_user_id"): #pyright:ignore
        timetable_by_day = [
                ("Monday", sorted([(Subject.query.filter_by(id=i.suid).first().name, i) for i in Timetable.query.filter_by(sid=semester_id, day="Monday").all()], key=lambda x: x[1].start_time)), #pyright:ignore
            ("Tuesday", sorted([(Subject.query.filter_by(id=i.suid).first().name, i) for i in Timetable.query.filter_by(sid=semester_id, day="Tuesday").all()], key=lambda x: x[1].start_time)), #pyright:ignore
            ("Wednesday", sorted([(Subject.query.filter_by(id=i.suid).first().name, i) for i in Timetable.query.filter_by(sid=semester_id, day="Wednesday").all()], key=lambda x: x[1].start_time)), #pyright:ignore
            ("Thursday", sorted([(Subject.query.filter_by(id=i.suid).first().name, i) for i in Timetable.query.filter_by(sid=semester_id, day="Thursday").all()], key=lambda x: x[1].start_time)), #pyright:ignore
            ("Friday", sorted([(Subject.query.filter_by(id=i.suid).first().name, i) for i in Timetable.query.filter_by(sid=semester_id, day="Friday").all()], key=lambda x: x[1].start_time)), #pyright:ignore
            ("Saturday", sorted([(Subject.query.filter_by(id=i.suid).first().name, i) for i in Timetable.query.filter_by(sid=semester_id, day="Saturday").all()], key=lambda x: x[1].start_time)), #pyright:ignore
            ("Sunday", sorted([(Subject.query.filter_by(id=i.suid).first().name, i) for i in Timetable.query.filter_by(sid=semester_id, day="Sunday").all()], key=lambda x: x[1].start_time)) #pyright:ignore
        ]
        print(timetable_by_day)
        form = TimetableForm()
        subject_id = [i.id for i in Subject.query.filter_by(sid=semester_id).all()]
        subject_names = [i.name for i in Subject.query.filter_by(sid=semester_id).all()]
        subjects = list(zip(subject_id, subject_names))
        form.subject.choices = subjects
        return render_template("view_timetable.html", timetable_by_day=timetable_by_day, form=form)
    else:
        flash("Please select a valid semester to manage timetable entries.", category="warning")
        return redirect(url_for("semesters.list_semesters"))

@timetables_bp.route("/timetables/add", methods=["POST"])
@login_required
def create_timetable():
    semester_id = session.get("current_semester_id")
    if Semester.query.filter_by(id=semester_id).first().uid == session.get("current_user_id"): #pyright:ignore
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
            start_time = datetime.strptime(start_time_str, "%H:%M").time() if start_time_str else None
            end_time = datetime.strptime(end_time_str, "%H:%M").time() if end_time_str else None

            if not subject_id or not day_of_week or not start_time or not end_time:
                flash("All fields are required.", category="error")
            if start_time >= end_time: #pyright:ignore
                flash("Start time must be before end time.", category="error")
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
    if Semester.query.filter_by(id=semester_id).first().uid == session.get("current_user_id"): #pyright:ignore
        period = Timetable.query.filter_by(id=period_id, sid=semester_id).first()
        if not period:
            flash("Period not found.", category="error")
            return redirect(url_for("timetables.manage_timetables"))

        if request.method == "POST":
            subject_id = request.form.get("subject")
            day_of_week = request.form.get("weekday")
            start_time_str = request.form.get("start_time")
            end_time_str = request.form.get("end_time")
            print(f"Received data: subject_id={subject_id}, day_of_week={day_of_week}, start_time={start_time_str}, end_time={end_time_str}")

            if not subject_id or not day_of_week or not start_time_str or not end_time_str:
                flash("All fields are required.", category="error")
            else:
                period.suid = subject_id
                period.day = day_of_week
                period.start_time = datetime.strptime(start_time_str, "%H:%M").time() #pyright:ignore
                period.end_time = datetime.strptime(end_time_str, "%H:%M").time() #pyright:ignore
                db.session.commit()
                flash("Period updated successfully.", category="success")
                return redirect(url_for("timetables.manage_timetables"))

        return redirect(url_for("timetables.manage_timetables"))
    else:
        flash("Please select a valid semester to edit timetable entries.", category="warning")
        return redirect(url_for("semesters.list_semesters"))

@timetables_bp.route("/timetables/<period_id>/delete", methods=["GET", "POST"])
@login_required
def delete_period(period_id):
    semester_id = session.get("current_semester_id")
    if Semester.query.filter_by(id=semester_id).first().uid == session.get("current_user_id"): #pyright:ignore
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
