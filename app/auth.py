from flask import Blueprint, flash, redirect, render_template, request
from flask import session, url_for
from flask_login import login_user, logout_user, login_required
from werkzeug.security import check_password_hash, generate_password_hash
from sqlalchemy import case, or_
from sqlalchemy.dialects.sqlite import insert
# -----------------------------------------------------------------------
from datetime import timedelta, datetime
from secrets import choice, compare_digest
from string import ascii_uppercase, ascii_lowercase, digits
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
# ---------------------------------------------------------
from .exts import db
from .forms import SignUpForm, LoginForm, VerifyForm
from .models import User, PendingSignup, LoginThrottle
from config import Config

auth = Blueprint("auth", __name__)

CODE_LIFETIME = timedelta(minutes=10)
MAX_ATTEMPTS = 5                        # wrong guesses allowed per code
RESEND_WAIT = timedelta(seconds=60)     # gap between two emails to one address
MAX_SENDS = 5                           # emails per address before a pause
SEND_WINDOW = timedelta(minutes=15)     # length of that pause
LOGIN_TRIES = 10                        # wrong passwords before a wait
LOGIN_WAIT = timedelta(minutes=15)

def new_user_id():
    chars = ascii_uppercase + ascii_lowercase + digits
    while True:
        new_id = "".join(choice(chars) for _ in range(5))
        if not db.session.get(User, new_id) and not db.session.get(PendingSignup, new_id):
            return new_id

def current_pending():
    pending_id = session.get("pending_signup_id")
    return db.session.get(PendingSignup, pending_id) if pending_id else None

def send_block_reason(email):
    # Counted across every pending signup for the address, so signing up again does not reset it
    rows = PendingSignup.query.filter(
        PendingSignup.email == email,
        PendingSignup.sent_at > datetime.now() - SEND_WINDOW,
    ).all()
    if sum(row.send_count for row in rows) >= MAX_SENDS:
        return "Too many codes were sent to this email. Try again in 15 minutes."
    if any(row.sent_at and datetime.now() - row.sent_at < RESEND_WAIT for row in rows):
        return "Please wait a minute before asking for another code."
    return None

def send_code(pending):
    reason = send_block_reason(pending.email)
    if reason:
        flash(reason, category="warning")
        return

    code = "".join(choice(digits) for _ in range(6))
    msg = MIMEMultipart()
    msg["From"] = Config.MAIL_USERNAME #pyright:ignore
    msg["To"] = pending.email
    msg["Subject"] = "Welcome to ClassLog!"
    msg.attach(MIMEText(render_template("verification_email.html", code=code), "html"))

    try:
        with smtplib.SMTP(Config.MAIL_SERVER, Config.MAIL_PORT) as server:
            server.starttls()
            server.login(Config.MAIL_USERNAME, Config.MAIL_PASSWORD) #pyright:ignore
            server.sendmail(Config.MAIL_USERNAME, pending.email, msg.as_string()) #pyright:ignore
    except Exception as e:
        flash("Failed to send verification email. Please try again later.", category="error")
        print(f"Error sending email: {e}")
        return

    if pending.sent_at is None or datetime.now() - pending.sent_at >= SEND_WINDOW:
        pending.send_count = 0
    pending.code = code
    pending.sent_at = datetime.now()
    pending.attempts = 0
    pending.send_count += 1
    db.session.commit()

def use_attempt(pending_id):
    # A single UPDATE, so parallel requests cannot get extra guesses
    used = PendingSignup.query.filter(
        PendingSignup.id == pending_id,
        PendingSignup.attempts < MAX_ATTEMPTS,
    ).update({PendingSignup.attempts: PendingSignup.attempts + 1})
    db.session.commit()
    return used == 1

def use_login_try(email):
    # Returns False while the address is locked, otherwise counts this try
    db.session.execute(insert(LoginThrottle).values(email=email, failures=0).on_conflict_do_nothing())
    now = datetime.now()
    used = LoginThrottle.query.filter(
        LoginThrottle.email == email,
        or_(LoginThrottle.locked_until.is_(None), LoginThrottle.locked_until <= now),
    ).update({
        LoginThrottle.failures: LoginThrottle.failures + 1,
        # Every 10th try starts a wait; a correct password clears the row again
        LoginThrottle.locked_until: case(
            ((LoginThrottle.failures + 1) % LOGIN_TRIES == 0, now + LOGIN_WAIT),
            else_=None,
        ),
    }, synchronize_session=False)
    db.session.commit()
    return used == 1

@auth.route("/auth/signup", methods=["GET", "POST"])
def signup():
    session["_flashes"] = []
    if session.get("current_user_id") is not None:
        return redirect("/")

    form = SignUpForm()
    if form.validate_on_submit():
        if User.query.filter_by(email=form.email.data).first() is not None:
            flash("Email already exists!", category="error")
        else:
            # Clear out signups that were abandoned over a day ago
            PendingSignup.query.filter(PendingSignup.created_at < datetime.now() - timedelta(days=1)).delete()
            pending = PendingSignup(
                id=new_user_id(),
                username=form.username.data,
                email=form.email.data,
                password_hash=generate_password_hash(form.password.data), # pyright: ignore
            ) # pyright: ignore
            db.session.add(pending)
            db.session.commit()
            session["pending_signup_id"] = pending.id
            send_code(pending)
            return redirect(url_for("auth.verify", current_user_id=pending.id))

    return render_template("signup.html", form=form)

@auth.route("/auth/login", methods=["GET", "POST"])
def login():
    session.permanent = True
    session.permanent_session_lifetime = timedelta(days=365) # pyright: ignore
    if session.get("current_user_id") is None:
        if request.method == "POST":
            email = request.form.get("email", "")
            password = request.form.get("password", "")
            if not use_login_try(email):
                flash("Too many wrong attempts. Try again in 15 minutes.", category="error")
                return render_template("login.html", form=LoginForm())

            user = User.query.filter_by(email=email).first()

            if user is not None and check_password_hash(user.password_hash, password):
                LoginThrottle.query.filter_by(email=email).delete()
                db.session.commit()
                login_user(user)
                session["current_user_id"] = user.id
                return redirect(url_for("index.index_page"))

            elif user is None:
                flash("Email cannot be found!", category="error")
            else:
                flash("Password is incorrect!", category="error")
        return render_template("login.html", form=LoginForm())
    else:
        return redirect("/")

@auth.route("/auth/verify/<current_user_id>", methods=["GET", "POST"])
def verify(current_user_id):
    pending = current_pending()
    if pending is None or pending.id != current_user_id:
        flash("Please sign up again.", category="warning")
        return redirect(url_for("auth.signup"))

    form = VerifyForm()
    if form.validate_on_submit():
        if pending.code is None or datetime.now() - pending.sent_at > CODE_LIFETIME:
            flash("That code has expired. Use Resend to get a new one.", category="error")
        elif not use_attempt(pending.id):
            flash("Too many wrong attempts. Use Resend to get a new code.", category="error")
        elif not compare_digest(form.code.data.encode(), pending.code.encode()): # pyright: ignore
            flash("Codes don't match!", category="error")
        else:
            already_registered = User.query.filter_by(email=pending.email).first() is not None
            user = User(id=pending.id, username=pending.username, email=pending.email,
                        password_hash=pending.password_hash, verified=True) # pyright: ignore
            PendingSignup.query.filter_by(email=pending.email).delete()
            if not already_registered:
                db.session.add(user)
            db.session.commit()
            session.pop("pending_signup_id", None)

            if already_registered:
                return redirect(url_for("auth.login"))

            session.permanent = True
            login_user(user)
            session["current_user_id"] = user.id
            session.pop("current_semester_id", None)
            return redirect(url_for("semesters.list_semesters"))

    return render_template("verification.html", email=pending.email, form=form, current_user_id=current_user_id)

@auth.route("/auth/resend-verification-code", methods=["POST"])
def resend_code():
    pending = current_pending()
    if pending is None:
        return redirect(url_for("auth.signup"))
    send_code(pending)
    return redirect(url_for("auth.verify", current_user_id=pending.id))

@auth.route("/auth/logout")
@login_required
def logout():
    logout_user()
    session.pop("current_user_id", None)
    return redirect(url_for("auth.login"))
