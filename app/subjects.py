from flask import Blueprint, render_template, redirect, url_for, session, flash, request, abort
from flask_login import login_required
#---------------------------------------------------------
from .exts import db
from .models import Subject, Semester, Timetable
from .forms import SubjectForm
#---------------------------------------------------------
from random import choices
from string import ascii_uppercase, ascii_lowercase, digits

subjects_bp = Blueprint("subjects", __name__)

@subjects_bp.route("/subjects/create", methods=["GET", "POST"])
@login_required
def create_subject():
    semester_id = session.get("current_semester_id")
    if Semester.query.filter_by(id=semester_id).first().uid == session.get("current_user_id"): #pyright:ignore
        session["_flashes"] = []
        chars = ascii_uppercase + ascii_lowercase + digits
        semester = Semester.query.filter_by(id=semester_id).first() #pyright:ignore
        if request.method == "POST":
            semester_id = session.get("current_semester_id")
            name = request.form.get("name")
            code = request.form.get("code")
            min_attendance = request.form.get("min_attendance")
            uid = session.get("current_user_id")
            id = "".join(choices(chars, k=5))

            if name == "":
                flash("Subject name cannot be empty.", category="error")
            else:
                subject = Subject(id=id, uid=uid, sid=semester_id, name=name, code=code, min_attendance=min_attendance) #pyright:ignore
                db.session.add(subject)
                db.session.commit()
                return redirect(url_for("subjects.manage_subjects"))
        return render_template("create_subject.html", form=SubjectForm(), semester=semester)
    else:
        flash("Please select a valid semester to add subjects.", category="warning")
        return redirect(url_for("semesters.list_semesters"))

@subjects_bp.route("/subjects", methods=["GET"])
@login_required
def manage_subjects():
    semester_id = session.get("current_semester_id")
    if Semester.query.filter_by(id=semester_id).first().uid == session.get("current_user_id"): #pyright:ignore
        subjects = Subject.query.filter_by(sid=semester_id).all()
        return render_template("subjects.html", subjects=subjects)
    else:
        flash("Please select a valid semester to manage subjects.", category="warning")
        return redirect(url_for("semesters.list_semesters"))

@subjects_bp.route("/subjects/<subject_id>/delete", methods=["GET", "POST"])
@login_required
def delete_subject(subject_id):
    semester_id = session.get("current_semester_id")
    subject = Subject.query.filter_by(id=subject_id, sid=semester_id).first()
    if subject and subject.user.id == session.get("current_user_id"): #pyright:ignore
        db.session.delete(subject)
        db.session.commit()
        timetable_entries = db.session.query(Timetable).filter_by(suid=subject_id).all()
        for entry in timetable_entries:
            db.session.delete(entry)
        db.session.commit()
        flash("Subject deleted successfully.", category="success")
        return redirect(url_for("subjects.manage_subjects"))
    else:
        flash("Subject not found or you do not have permission to delete it.", category="error")
        return redirect(url_for("subjects.manage_subjects"))

@subjects_bp.route("/subjects/<subject_id>/edit", methods=["GET", "POST"])
@login_required
def edit_subject(subject_id):
    semester_id = session.get("current_semester_id")
    subject = Subject.query.filter_by(id=subject_id, sid=semester_id).first()
    if subject and subject.user.id == session.get("current_user_id"): #pyright:ignore
        form = SubjectForm()
        form.name.default = subject.name
        form.code.default = subject.code
        form.min_attendance.default = subject.min_attendance
        form.process()
        if request.method == "POST":
            subject.name = request.form.get("name")
            subject.code = request.form.get("code")
            subject.min_attendance = request.form.get("min_attendance")
            db.session.add(subject)
            db.session.commit()
            flash("Subject updated successfully.", category="success")
            return redirect(url_for("subjects.manage_subjects"))
        return render_template("edit_subject.html", form=form, subject=subject)
    else:
        flash("Subject not found or you do not have permission to edit it.", category="error")
        return redirect(url_for("subjects.manage_subjects"))
