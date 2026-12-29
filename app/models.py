from datetime import datetime
from flask_login import UserMixin
from .exts import db, login_manager

class User(db.Model, UserMixin):
    __tablename__ = 'users'
    id = db.Column(db.String(5), primary_key=True)
    username = db.Column(db.String(80), unique=False, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    verified = db.Column(db.Boolean, default=False)
    semesters = db.relationship('Semester', backref='user', lazy=True)
    subjects = db.relationship('Subject', backref='user', lazy=True)

class PendingSignup(db.Model):
    __tablename__ = 'pending_signups'
    id = db.Column(db.String(5), primary_key=True)
    username = db.Column(db.String(80), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    code = db.Column(db.String(6), nullable=True)
    sent_at = db.Column(db.DateTime, nullable=True)
    attempts = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    send_count = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now)

class LoginThrottle(db.Model):
    __tablename__ = 'login_throttles'
    email = db.Column(db.String(120), primary_key=True)
    failures = db.Column(db.Integer, nullable=False, default=0)
    locked_until = db.Column(db.DateTime, nullable=True)

class Semester(db.Model):
    __tablename__ = 'semesters'
    id = db.Column(db.String(5), primary_key=True)
    uid = db.Column(db.String(5), db.ForeignKey('users.id'), nullable=False)
    name = db.Column(db.String(80), nullable=False)
    subjects = db.relationship('Subject', backref='semester', lazy=True)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)

class Subject(db.Model):
    __tablename__ = 'subjects'
    id = db.Column(db.String(5), primary_key=True)
    uid = db.Column(db.String(5), db.ForeignKey('users.id'), nullable=False)
    sid = db.Column(db.String(5), db.ForeignKey('semesters.id'), nullable=False)
    name = db.Column(db.String(80), nullable=False)
    code = db.Column(db.String(20), nullable=True)
    date_times = db.Column(db.JSON, nullable=True, default=[])
    attendance = db.Column(db.Float, nullable=False, default=0)
    min_attendance = db.Column(db.Float, nullable=False, default=100.00)

class Timetable(db.Model):
    __tablename__ = 'timetables'
    id = db.Column(db.String(5), primary_key=True)
    uid = db.Column(db.String(5), db.ForeignKey('users.id'), nullable=False)
    sid = db.Column(db.String(5), db.ForeignKey('semesters.id'), nullable=False)
    day = db.Column(db.String(10), nullable=False)
    suid = db.Column(db.String(5), db.ForeignKey('subjects.id'), nullable=False)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    effective_from = db.Column(db.Date, nullable=True)
    effective_to = db.Column(db.Date, nullable=True)

    def active_on(self, date):
        return ((self.effective_from is None or date >= self.effective_from)
                and (self.effective_to is None or date <= self.effective_to))

class Holiday(db.Model):
    __tablename__ = 'holidays'
    id = db.Column(db.String(5), primary_key=True)
    uid = db.Column(db.String(5), db.ForeignKey('users.id'), nullable=False)
    sid = db.Column(db.String(5), db.ForeignKey('semesters.id'), nullable=False)
    date = db.Column(db.Date, nullable=False)

@login_manager.user_loader
def load_user(uid):
    return User.query.get(str(uid))
