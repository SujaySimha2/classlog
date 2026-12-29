<p align="center">
  <img src="screenshots/icon_full.png" alt="ClassLog">
</p>

<h1 align="center">ClassLog</h1>

<p align="center">
  Know exactly how many classes you can miss, before you miss them.
</p>

![The landing page, with a sample register of classes](screenshots/landing.png)

Your college gave you an attendance rule, usually one number like 75%. What it never tells you is what that means on a particular Tuesday morning. Can you skip this one? How many can you afford to lose this semester? And if you're already under the line, what does getting back look like?

ClassLog answers those questions. Enter your semester and weekly timetable once, tap each class as present or absent, and it does the arithmetic for every subject.

## What it does

**A straight answer per subject.** Each subject shows your current percentage, how many more classes you can skip, or how many you need to attend in a row to recover. If the minimum is out of reach, it says so.

**Marking that takes seconds.** Open a day and its classes are already listed, and a Today button brings you back from wherever you have wandered. Mark them one at a time or all at once. Anything that didn't go to plan has a place: a lecturer swap, a cancelled class, an extra session, a holiday. A skipped class can be brought back with one tap.

**A timetable that knows the date.** When a timetable changes, the new version applies from today, and past weeks keep the timetable they had. If today's class is already marked, the change starts tomorrow. Until you've marked anything in a semester, edits apply to every week, which is what you want while setting up.

**A history you can fix.** Every recorded class, grouped by subject, with edit and delete for the day you pressed the wrong button.

**Semesters that behave.** Shorten a semester and the classes outside its dates stop counting, without being deleted. Extend it again and they come back.

## A tour

### Marking a day

![Marking attendance for a day](screenshots/mark-attendance.png)

### Your timetable

![Weekly timetable](screenshots/timetable.png)

<details>
<summary>Editing a period</summary>

![Editing a period](screenshots/edit-period.png)

</details>

### History

![Attendance history](screenshots/history.png)

### On a phone

<p>
  <img src="screenshots/mobile-dashboard.png" alt="Dashboard on a phone" width="300">
  <img src="screenshots/mobile-mark-attendance.png" alt="Marking attendance on a phone" width="300">
</p>

<details>
<summary>Semesters and subjects</summary>

![Semesters](screenshots/semesters.png)
![Create a semester](screenshots/create-semester.png)
![Edit a semester](screenshots/edit-semester.png)
![Subjects](screenshots/subjects.png)
![Create a subject](screenshots/create-subject.png)
![Edit a subject](screenshots/edit-subject.png)

</details>

<details>
<summary>Signing up and logging in</summary>

![Sign up](screenshots/signup.png)
![Email verification](screenshots/verification.png)
![Log in](screenshots/login.png)

</details>

## Running it yourself

You'll need Python 3 and an email account that can send over SMTP. Gmail works with an [app password](https://support.google.com/accounts/answer/185833).

```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

Create a `.env` file in the project root:

```
SECRET_KEY=a-long-random-string
MAIL_USERNAME=you@gmail.com
MAIL_PASSWORD=your-app-password
GOOGLE_CLIENT_ID=your-client-id
GOOGLE_CLIENT_SECRET=your-client-secret
```

The two Google values are only needed for "Continue with Google". To get them, open the [Google Cloud console](https://console.cloud.google.com/), set up the OAuth consent screen, and create an OAuth client ID of type "Web application". Add `http://127.0.0.1:5000/auth/google/callback` as an authorised redirect URI, plus the matching address of your live site if you have one.

Then set up the database and start the app. Run these from the project root, since the database is created in the folder you run them from.

```bash
flask --app run db init           # only if there is no migrations folder
flask --app run db migrate
flask --app run db upgrade
python run.py
```

Open http://127.0.0.1:5000. Visitors who aren't logged in see the landing page, and everyone else goes straight to their dashboard.

`run.py` uses the development configuration, with debugging on. Switch to `ProductionConfig` before putting it anywhere public.

## Security and limits

Verification codes and pending sign-ups are kept on the server, not in the browser cookie. Codes are generated with `secrets`, expire after 10 minutes, and lock after 5 wrong guesses. Resending waits 60 seconds, and an address can receive 5 codes per 15 minutes before it has to wait. Logging in locks for 15 minutes after every 10 wrong passwords. A correct code signs you in straight away. You can also continue with Google, which only accepts addresses Google has verified, and signs you into an existing account with the same email.

CSRF protection is on for every form. State-changing actions are POST requests only.

These limits are per account and per email address. Nothing yet stops one visitor from trying many different addresses, so a per-IP limit is the next thing to add before this is public.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The suite covers sign-up and its limits, login, Google sign-in, semesters, subjects, marking, skipping, holidays, timetable changes, the dashboard's arithmetic and access rules. It runs against an in-memory database and refuses to start against a file, so your `db.sqlite` is never touched. No real email is sent.

To regenerate the screenshots with sample data:

```bash
pip install playwright
playwright install chromium
python scripts/take_screenshots.py
```

## Under the hood

Flask, SQLAlchemy and Jinja2, rendered on the server. Plain CSS, set in Instrument Serif and Josefin Sans. JavaScript only where the interface needs it, and never for backend logic.

```
app/
  auth.py          sign-up, verification, login
  semesters.py     semesters
  subjects.py      subjects
  timetables.py    weekly periods and their versions
  attendance.py    marking, skipping, holidays, history
  main.py          landing page and dashboard arithmetic
  templates/       Jinja pages
  static/          styles and logo
tests/             pytest suite
scripts/           screenshot generator
```

## Known gaps

- Sign-up and login have no per-IP limit yet.
- Sessions last 31 days, Flask's default. `PERMANENT_SESSION_LIFETIME` isn't set in `config.py`, so the longer session length in the code has no effect.
- Deleting a period that already has history hides it from the timetable and keeps a row for past dates. This is intentional, and the rows are small.
- Records from before a timetable change keep their old subject, by design.

## What's next

- [ ] 
- [ ] Profile page
- [ ] Calendar month view
- [ ] Export history to CSV or PDF
