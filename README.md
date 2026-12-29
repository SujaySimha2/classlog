<p align="center">
  <img src="screenshots/icon_full.png" alt="ClassLog">
</p>

<h1 align="center">ClassLog</h1>

<p align="center">
  Know exactly how many classes you can miss, before you miss them.
</p>

![The dashboard, showing attendance for four subjects](screenshots/dashboard.png)

Every college has an attendance rule, and it is usually a single number: 75%, 85%, whatever yours insists on. What it never tells you is what that means on a particular Tuesday morning. Can you sleep in? How many of these can you afford to lose? And if you are already below the line, is there a way back?

ClassLog answers those questions. Set up your semester and weekly timetable once, mark each class with a single tap, and let it do the arithmetic.

## What you get

**A straight answer per subject.** Each card shows your current percentage and tells you how many more classes you can skip, or how many you need to attend in a row to recover. If the minimum is out of reach, it says so rather than letting you hope.

The rings are coloured by how much room you have: green when you are more than five points clear, white when you are close, amber just below the line and red well below it.

**Marking that takes seconds.** Open a day and your classes are already there. Mark them one by one or all at once.

**Room for how college really works.** Another lecturer takes the slot, an extra class appears out of nowhere, a period gets moved or cancelled, the whole day turns out to be a holiday. Each of these has its place, and a skipped class can be brought back if you change your mind.

**A timetable that remembers.** When your timetable changes mid-semester, the new one applies from today and past weeks stay as they happened. Fixing a typo instead? Tick "Correct past weeks too".

**A history you can fix.** Every recorded class, grouped by subject, with edit and delete for the day you pressed Absent by mistake.

## A tour

### Marking a day

![Marking attendance for a day](screenshots/mark-attendance.png)

### Timetable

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

You will need Python 3 and an email account that can send over SMTP. Gmail works with an [app password](https://support.google.com/accounts/answer/185833).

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
```

Set up the database and start the app. Run these from the project root, because the database is created in the folder you run them from.

```bash
flask --app run db init           # only if there is no migrations folder
flask --app run db migrate
flask --app run db upgrade
python run.py
```

Then open http://127.0.0.1:5000.

`run.py` uses the development configuration, with debugging on. Switch to `ProductionConfig` before putting it anywhere public.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The suite covers sign-up and its limits, login, semesters, subjects, marking, skipping, holidays, timetable changes, the dashboard's arithmetic and access rules. It runs against an in-memory database and never sends real email.

To regenerate the screenshots with sample data:

```bash
pip install playwright
playwright install chromium
python scripts/take_screenshots.py
```

## Under the hood

Flask, SQLAlchemy and Jinja2, rendered on the server. Plain CSS, set in Instrument Serif and Josefin Sans. JavaScript only where the interface needs it.

```
app/
  auth.py          sign-up, verification, login
  semesters.py     semesters
  subjects.py      subjects
  timetables.py    weekly periods and their versions
  attendance.py    marking, skipping, holidays, history
  main.py          dashboard arithmetic
  templates/       Jinja pages
  static/          styles and logo
tests/             pytest suite
scripts/           screenshot generator
```

## What's next

- [ ] Profile page
- [ ] Sign in with OAuth
- [ ] Calendar month view
- [ ] Export history to CSV or PDF
- [ ] 
