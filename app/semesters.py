from flask import Blueprint, render_template, redirect, url_for, flash, request, session, abort
from flask_login import login_required
#---------------------------------------------------------
from .attendance import save_records
from .exts import db
from .models import Semester, Subject, Timetable, Holiday
from .forms import SemesterForm
#---------------------------------------------------------
from random import choices
from string import ascii_uppercase, ascii_lowercase, digits
import datetime

semesters_bp = Blueprint("semesters", __name__)

def read_semester_form():
    """(name, start, end, error message) from the submitted create or edit form."""
    name = request.form.get("name", "").strip()
    try:
        start = datetime.datetime.strptime(request.form.get("start_date", "").replace("/", "-"), "%d-%m-%Y").date()
        end = datetime.datetime.strptime(request.form.get("end_date", "").replace("/", "-"), "%d-%m-%Y").date()
    except ValueError:
        return name, None, None, "Please enter a start date and an end date."
    if not name:
        return name, start, end, "Semester name cannot be empty."
    if start >= end:
        return name, start, end, "Start date must be before end date."
    return name, start, end, None

@semesters_bp.route("/semesters/create", methods=["GET", "POST"])
@login_required
def create_semester():
    session["_flashes"] = []
    chars = ascii_uppercase + ascii_lowercase + digits
    #if session.get("current_user_id") is not None:
    if request.method == "POST":
        name, start_date, end_date, error = read_semester_form()

        uid = session.get("current_user_id")
        id = "".join(choices(chars, k=5))
            
        if error:
            flash(error, category="error")
        else:
            semester = Semester(id=id, uid=uid, name=name, start_date=start_date, end_date=end_date) #pyright:ignore
            db.session.add(semester)
            db.session.commit()
            return redirect(url_for("semesters.list_semesters"))
    return render_template("create_semester.html", form=SemesterForm())
    #else:
     #   flash("You need to be logged in to create a semester.")
      #  return redirect(url_for("auth.login"))

@semesters_bp.route("/semesters", methods=["GET"])
@login_required
def list_semesters():
    uid = session.get("current_user_id")
    semesters = Semester.query.filter_by(uid=uid).all()
    return render_template("semesters.html", semesters=semesters)

@semesters_bp.route("/semesters/<semester_id>/change", methods=["GET"])
@login_required
def semester_change(semester_id):
    uid = session.get("current_user_id")
    semester = Semester.query.filter_by(id=semester_id, uid=uid).first()
    if semester:
        session["current_semester_id"] = semester.id
    else:
        abort(404)
    return redirect(url_for("index.index_page"))

@semesters_bp.route("/semesters/<semester_id>/delete", methods=["POST"])
@login_required
def delete_semester(semester_id):
    uid = session.get("current_user_id")
    semester = Semester.query.filter_by(id=semester_id, uid=uid).first()
    if semester:
        # Children first: timetable rows point at subjects, everything points at the semester
        Timetable.query.filter_by(sid=semester.id).delete()
        Holiday.query.filter_by(sid=semester.id).delete()
        Subject.query.filter_by(sid=semester.id).delete()
        db.session.delete(semester)
        db.session.commit()
        if session.get("current_semester_id") == semester_id:
            session.pop("current_semester_id")
        flash("Semester deleted successfully.", category="success")
    else:
        flash("Semester not found or you do not have permission to delete it.", category="error")
    return redirect(url_for("semesters.list_semesters"))

@semesters_bp.route("/semesters/<semester_id>/edit", methods=["GET", "POST"])
@login_required
def edit_semester(semester_id):
    uid = session.get("current_user_id")
    semester = Semester.query.filter_by(id=semester_id, uid=uid).first()
    if semester and semester.uid == uid:
        form = SemesterForm()
        form.name.default = semester.name
        form.start_date.default = semester.start_date
        form.end_date.default = semester.end_date
        form.process()
        if request.method == "POST":
            name, start_date, end_date, error = read_semester_form()

            if error:
                flash(error, category="error")
                return redirect(url_for("semesters.edit_semester", semester_id=semester_id))
            else:
                semester.name = name
                semester.start_date = start_date
                semester.end_date = end_date
                # The percentages depend on which records fall inside the dates
                for subject in semester.subjects:
                    save_records(subject, subject.date_times or [])
                db.session.commit()
                flash("Semester updated successfully.", category="success")
                return redirect(url_for("semesters.list_semesters"))
        return render_template("edit_semester.html", form=form, semester=semester)
    else:
        flash("Semester not found or you do not have permission to edit it.", category="error")
        return redirect(url_for("semesters.list_semesters"))
