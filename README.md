# Class Attendance

A small Django app for a teacher who needs to keep track of attendance across their courses.
Each teacher signs in, opens one of their courses, and records who showed up to each class session.
The course page shows a running attendance rate per student.

Built as a portfolio-sized project: one app, five models, class-based views, a formset, a
permission rule that stops a teacher from opening someone else's course, and tests for the
permission bugs that rule exists to prevent.

## Screenshots

Real captures of the app running locally, signed in as the demo teacher, against a throwaway
database. Every name in them is a placeholder (`Test Student One`, `Sample Course`); there is no
real student data in this repository.

![Course list: the signed-in teacher's two courses](docs/screenshots/course-list.png)

*Course list. Only courses where you are the teacher appear here.*

![Course page: enrolled students with attendance rates, and the session list](docs/screenshots/course-page.png)

*Course page: each enrolled student with a running attendance rate, and every class session with a
link to take attendance.*

![Attendance page: every enrolled student with a status dropdown](docs/screenshots/attendance-form.png)

*Attendance page: everyone starts present, so the teacher only changes the exceptions. Late and
excused are in the same list.*

## Data model

![Entity-relationship diagram of the five models](docs/er-diagram.png)

Five models in `tracker/models.py`, and one diagram source in `docs/schema.dot` (regenerate the
image with `dot -Tpng docs/schema.dot -o docs/er-diagram.png`).

- **Course** belongs to one teacher (`User` via `teacher_id`) and carries a unique `code`.
  A teacher has many courses; a course has exactly one teacher.
- **Student** is a person on the roster: a name and a unique email. Students are not user accounts
  and never sign in.
- **Enrollment** is the join between a `Course` and a `Student`, with a unique constraint on
  `(course, student)` so the same student cannot be enrolled in the same course twice. Attendance
  points at the enrollment, not at the student directly, which is what keeps a student's history
  per course.
- **ClassSession** is one meeting of a course: a date and a topic, unique on `(course, date)` so a
  course cannot have two sessions on the same day. A different course may hold a session on the
  same date.
- **AttendanceRecord** is one row per student per session: a `session` foreign key, an `enrollment`
  foreign key, and a `status` of present, absent, late or excused. It is unique on
  `(session, enrollment)`, so a student cannot be recorded twice for one session, and its
  `clean()` refuses a record whose enrollment belongs to a different course than the session.

The percentage on the course page is computed per student from those rows: present and late count
as attended, excused rows are dropped from the denominator, and a student with nothing counted
shows `-` instead of a number. There is no course-wide percentage and no per-session percentage.

## Who can see what

The app has one role: a teacher, which is a normal Django user. There is no separate admin role in
the app itself, and no student login.

- **Course list** (`CourseListView`) queries `Course.objects.filter(teacher=request.user)`, so the
  list only ever contains your own courses. There is no "all courses" page.
- **Every course page** goes through `CourseAccessMixin`. It loads the course named in the URL and,
  for a signed-in user who is not that course's teacher, raises `PermissionDenied` (HTTP 403). An
  anonymous visitor is redirected to the login page first.
- **Sessions belong to a course.** The session URL is `/courses/<course>/sessions/<session>/`, and
  the view looks the session up with `course=self.get_course()`. A session id that belongs to
  another course, including another teacher's, is a 404, not a 403: the app does not confirm that
  the session exists.
- **Attendance is scoped to the session too.** The formset's queryset is that session's own
  records, and the formset validates every submitted row against that queryset, so a hand-edited
  record id cannot write into another session or another teacher's data.
- **Adding a session** takes the course from the URL, never from the form, so a teacher cannot
  create a session on someone else's course.
- **The Django admin is separate.** It is staff-only and shows every course to a superuser. That is
  the admin's job, and it is not the teacher-facing surface.

The tests under `IdTamperingTests` and `AccessTests` are the executable version of this section:
another teacher gets a 403 on the course, its sessions and its attendance, and edited ids are
refused.

## Run it locally

Python 3.12 (3.10 and newer work) and SQLite, which comes with Python:

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Then open http://127.0.0.1:8000/ and log in with **teacher / demo1234**.

`seed_demo` is safe to run more than once: it fills in what is missing and leaves existing
records alone. Its students are invented names from the command's own list, not real people. For
the Django admin (http://127.0.0.1:8000/admin/), create your own account with
`python manage.py createsuperuser`.

## Configuration

Settings come from environment variables, with local-development fallbacks in
`config/settings.py`. `.env.example` lists them with comments; Django does not read a `.env`
file on its own, so export the variables or load the file with python-dotenv.

| Variable | Default | What it does |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | a throwaway dev key | Set a real random value anywhere but your laptop |
| `DJANGO_DEBUG` | `1` | `0` in production |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated hostnames the site answers on |
| `DB_ENGINE` | `sqlite` | `postgres` for PostgreSQL |
| `DB_NAME` | `class_attendance` | PostgreSQL database name |
| `DB_USER` | `class_attendance` | PostgreSQL user |
| `DB_PASSWORD` | empty | PostgreSQL password |
| `DB_HOST` | `localhost` | PostgreSQL host |
| `DB_PORT` | `5432` | PostgreSQL port |
| `DB_CONN_MAX_AGE` | `0` | Seconds to reuse a database connection |
| `SQLITE_PATH` | `db.sqlite3` in the project | SQLite file when `DB_ENGINE` is sqlite |
| `DJANGO_SECURE_SSL_REDIRECT` | `0` | `1` when serving over HTTPS behind a proxy |
| `DJANGO_SECURE_HSTS_SECONDS` | `31536000` | HSTS lifetime, used when the redirect is on |

SQLite needs nothing set, which is why local runs work out of the box. PostgreSQL is the
documented production option: set `DB_ENGINE=postgres` and the `DB_*` variables, and install the
driver from `requirements.txt` (`psycopg`).

## Production requirements and hardening

What the app needs to run in production:

- **Python 3.12** with `requirements.txt` installed: Django, gunicorn, psycopg, WhiteNoise.
- **PostgreSQL** 14 or newer (tested on 16.2), with a dedicated database and user.
- **An HTTPS-terminating proxy** (nginx, Caddy, a load balancer) in front of gunicorn, since
  gunicorn speaks plain HTTP.
- **A process supervisor** (systemd, a container platform) so gunicorn restarts if it dies.

The settings that matter, and where they come from:

| Setting | How to set it |
| --- | --- |
| `DEBUG` off | `DJANGO_DEBUG=0`. With DEBUG on, Django serves tracebacks and settings to the browser. |
| Real secret key | `DJANGO_SECRET_KEY` from a generated value, never the fallback. Rotating it logs everyone out. |
| Allowed hosts | `DJANGO_ALLOWED_HOSTS=your-domain.example`, no wildcard. |
| HTTPS enforcement | `DJANGO_SECURE_SSL_REDIRECT=1` turns on the SSL redirect, trusts `X-Forwarded-Proto` from the proxy, marks the session and CSRF cookies `Secure`, and sends HSTS for a year (`DJANGO_SECURE_HSTS_SECONDS`). Only switch it on once the proxy really sets that header, or the app will redirect forever. |
| Database credentials | `DB_*` variables from your host's secret store, not from a file in the repository. |
| Migrations | `python manage.py migrate` on deploy, before the new process takes traffic. |
| Static files | `python manage.py collectstatic` once per deploy; WhiteNoise serves them from the app process. |

`python manage.py check --deploy` with `DJANGO_DEBUG=0`, a generated secret key, a real
`DJANGO_ALLOWED_HOSTS` and `DJANGO_SECURE_SSL_REDIRECT=1` reports no issues. Without the HTTPS
switch it reports four warnings (HSTS, the SSL redirect, and the two cookie flags), which is why
the switch exists.

Backups are the part the app cannot do for you:

- **Database:** a nightly `pg_dump -Fc class_attendance > class_attendance-$(date +%F).dump` (or the
  managed provider's own snapshot) kept off the database host, plus a restore you have actually
  tried. With the compose setup the data lives in the `postgres_data` volume, so a volume snapshot
  covers it, and `docker compose down -v` deletes it.
- **Nothing else holds state.** Uploads, sessions and static files can all be rebuilt; the database
  is the only thing worth backing up.

A production run looks like this:

```bash
export DJANGO_SECRET_KEY="$(python -c 'from django.core.management.utils import get_random_secret_key as k; print(k())')"
export DJANGO_DEBUG=0 DJANGO_ALLOWED_HOSTS=your-host.example DJANGO_SECURE_SSL_REDIRECT=1
export DB_ENGINE=postgres DB_NAME=... DB_USER=... DB_PASSWORD=... DB_HOST=...
python manage.py migrate
python manage.py collectstatic --noinput
gunicorn config.wsgi:application --bind 127.0.0.1:8000 --workers 3
```

## Run it with Docker

The image runs migrations, collects the static files and serves the app with gunicorn.
`docker-compose.yml` brings up that image next to a PostgreSQL 16 container:

```bash
docker compose up --build
docker compose exec web python manage.py seed_demo   # optional demo data
```

The app is then on http://127.0.0.1:8000/. Override any value with a `.env` file next to
`docker-compose.yml` or with shell variables; the compose file defaults to `DJANGO_DEBUG=0`
and a development-only secret key, so set `DJANGO_SECRET_KEY` before putting it anywhere real.
The database is kept in the `postgres_data` volume; `docker compose down -v` deletes it.

## Technical decisions

- **Django with class-based views and one permission mixin.** The rule that a teacher only reaches their own courses lives in one place instead of being repeated in every view.
- **A formset for the attendance roster.** The teacher marks a whole session and saves it in one POST, which matches how a register is actually taken.
- **Settings read from the environment, SQLite by default.** The app runs locally with no setup, and the same code runs against PostgreSQL in Docker and in CI.
- **Tests run on both SQLite and PostgreSQL in CI**, because the two disagree on constraints and a bug that only shows on one is still a bug.

## Problems hit and how they were fixed

- Attendance rows could be posted for a student who was not enrolled in that session. The view now refuses a row that is not part of the session.
- The database settings were hard-coded, so the Docker image and CI could not point the app at PostgreSQL. They are now read from the environment.
- CI only ran the tests on SQLite, which hid the PostgreSQL differences. It now runs both.

## Tests

```bash
python manage.py test
```

30 tests, all passing on SQLite and on PostgreSQL 16. They cover:

- **Marking attendance** with present, absent and late, and that an unknown status is refused.
- **The attendance percentage**: present and late count as attended, excused sessions are dropped
  from the denominator, a student with nothing counted gets no percentage, the figure rounds to a
  whole percent, and one student's absences do not move another student's rate.
- **One record per student per session**: the unique constraint refuses a second record.
- **Permissions**: another teacher gets a 403 on a course they do not teach, on its sessions and on
  saving attendance; the course list only shows your own courses; a missing course is a 404.
- **Tampered ids**: submitting another teacher's attendance record, a record id that does not
  exist, the same row twice, extra rows in the formset, or another course's session through your
  own course URL is refused with a message, and nothing outside the session is written.
- **Session dates**: today is accepted, a future date is refused, a second session on a date that
  already has one is refused, and another course may hold a session on that same date.
- **Atomic writes**: creating a session and its roster is one transaction, and saving a register is
  one transaction, so a failure on a later row rolls back the rows before it instead of leaving a
  half-written register behind. Both rollbacks are tested by forcing a failure mid-write.

`.github/workflows/ci.yml` runs the linter (`ruff check .`) and the tests on every push to
`main` and every pull request, once on SQLite and once against a PostgreSQL service.

## API

There is no API. The app is server-rendered Django templates with a formset; it has no REST or
JSON endpoints, no tokens and no versioned interface, so there is nothing to document here.

## Not supported

Said plainly, so nobody has to read the code to find out:

- **No REST or GraphQL API**, and no JSON endpoints. Everything is a server-rendered page.
- **No Celery, no background workers, no task queue, no scheduled jobs.** Every request does its
  work inline; there is nothing to run alongside gunicorn except the database.
- **No student accounts.** Students never log in and cannot see their own attendance.
- **No export.** No CSV, no Excel, no PDF reports.
- **No charts or analytics** beyond the per-student percentage on the course page.
- **No email or notifications**, and no password-reset email flow configured.
- **No multi-term or timetable handling.** A session is a date and a topic; there are no terms,
  semesters, rooms or time slots.
- **No multi-tenancy.** One database, one set of teachers, no organisation or department layer.
- **No custom user model.** Teachers are Django's default `User`.

## What is inside

```
config/                  project settings and root URLs
tracker/
  models.py              Course, Student, Enrollment, ClassSession, AttendanceRecord
  views.py               course list/detail, session create, attendance formset
  forms.py               ClassSessionForm, AttendanceFormSet (record-membership checks)
  mixins.py              CourseAccessMixin (teacher-only access)
  admin.py               course admin with inline enrollments
  tests.py               30 tests
  management/commands/seed_demo.py
  templates/             base layout, login, course pages
  static/tracker/        one stylesheet
docs/
  schema.dot             the ER diagram source
  er-diagram.png         rendered with graphviz
  screenshots/           the three screenshots above
Dockerfile               gunicorn image, migrations and collectstatic on start
docker-compose.yml       the app plus PostgreSQL 16
.env.example             every environment variable, with comments
.github/workflows/ci.yml lint and tests on push and pull request
```

How the pieces fit:

- **Models.** A `Course` belongs to a `User` (the teacher). Students join a course through an
  `Enrollment`, which is a plain through-model with a unique constraint. A `ClassSession` is one
  class meeting; `AttendanceRecord` links a session to an enrollment with a status of
  present, absent, late or excused. The unique constraints stop the same student being enrolled
  twice or marked twice for the same session, and `AttendanceRecord.clean()` refuses a record
  whose student is not in that course.
- **Views.** `CourseListView` only shows courses where `teacher == request.user`. The three
  course pages go through `CourseAccessMixin`, which loads the course from the URL and returns
  403 for any other signed-in teacher. Sessions are looked up inside the course from the URL, so
  another course's session is a 404. Attendance is edited with a model formset, so the whole
  roster is saved in one POST.
- **Validation.** Both forms check what arrives, not just what the page rendered.
  `ClassSessionForm` rejects a future date, a second session on a date that already has one, and
  a blank topic. `AttendanceFormSet` checks every submitted row against the session's own
  records, so a hand-edited record id cannot touch another session, extra rows cannot create
  records, and a student cannot be submitted twice.
- **Adding a session.** A new session is created with every enrolled student marked present,
  because that is how attendance is usually taken: the teacher changes the exceptions.
- **Admin.** The admin is used for the slow-changing data: courses, enrollments and students,
  with enrollments edited inline on the course page. Day-to-day attendance happens in the app.

## Licence

MIT; see [LICENSE](LICENSE).

## Contact

Fares Mongy · [fmongy9@gmail.com](mailto:fmongy9@gmail.com) · [LinkedIn](https://www.linkedin.com/in/fares-mongy-1ba705391)
