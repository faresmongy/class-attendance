# Class Attendance

A small Django app for a teacher who needs to keep track of attendance across their courses.
Each teacher signs in, opens one of their courses, and records who showed up to each class session.
The course page shows a running attendance rate per student.

Built as a portfolio-sized project: one app, five models, class-based views, a formset, and a
permission rule that stops a teacher from opening someone else's course.

## Screenshots

Both are real captures of the app running locally, signed in as the demo teacher.

![Course page: enrolled students with attendance rates, and the session list](docs/screenshots/course-page.png)

*Course page: each enrolled student with a running attendance rate, and every class session with a link to take attendance. The students shown are sample data created by `seed_demo`, not real people.*

![Attendance form: every enrolled student with a Present/Absent dropdown](docs/screenshots/attendance-form.png)

*Attendance form: everyone starts present, so the teacher only changes the exceptions. Also sample data.*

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
records alone. For the Django admin (http://127.0.0.1:8000/admin/), create your own account
with `python manage.py createsuperuser`.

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

SQLite needs nothing set, which is why local runs work out of the box. PostgreSQL is the
documented production option: set `DB_ENGINE=postgres` and the `DB_*` variables, and install
the driver from `requirements.txt` (`psycopg`).

A production run is gunicorn plus the collected static files, which WhiteNoise serves from the
same process:

```bash
export DJANGO_SECRET_KEY="$(python -c 'from django.core.management.utils import get_random_secret_key as k; print(k())')"
export DJANGO_DEBUG=0 DJANGO_ALLOWED_HOSTS=your-host.example
export DB_ENGINE=postgres DB_NAME=... DB_USER=... DB_PASSWORD=... DB_HOST=...
python manage.py migrate
python manage.py collectstatic --noinput
gunicorn config.wsgi:application --bind 0.0.0.0:8000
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

## Tests

```bash
python manage.py test
```

23 tests, all passing on SQLite and on PostgreSQL 16. They cover:

- **Marking attendance** with present, absent and late, and that late counts as attended in
  the attendance rate while excused sessions are left out of it.
- **One record per student per session**: the unique constraint refuses a second record for
  the same student and session.
- **Permissions**: another teacher gets a 403 on a course they do not teach, on its sessions
  and on saving attendance; the course list only shows your own courses; a missing course is
  a 404.
- **Tampered ids**: submitting another teacher's attendance record, a record id that does not
  exist, the same row twice, extra rows in the formset, or another course's session through your
  own course URL is refused with a message, and nothing outside the session is written. These
  are the tests that catch the permission bugs a manual click-through misses.
- **Session form**: a future date, a date that already has a session, and a blank topic are
  rejected.

`.github/workflows/ci.yml` runs the linter (`ruff check .`) and the tests on every push to
`main` and every pull request, once on SQLite and once against a PostgreSQL service.

## API

There is no API. The app is server-rendered Django templates with a formset; it has no REST
or JSON endpoints, so there is nothing to document here.

## What is inside

```
config/                  project settings and root URLs
tracker/
  models.py              Course, Student, Enrollment, ClassSession, AttendanceRecord
  views.py               course list/detail, session create, attendance formset
  forms.py               ClassSessionForm, AttendanceFormSet (record-membership checks)
  mixins.py              CourseAccessMixin (teacher-only access)
  admin.py               course admin with inline enrollments
  tests.py               23 tests
  management/commands/seed_demo.py
  templates/             base layout, login, course pages
  static/tracker/        one stylesheet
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
- **Attendance rate.** Present and late both count as attended; excused sessions are left out of
  the total, so an approved absence does not lower the percentage.
- **Admin.** The admin is used for the slow-changing data: courses, enrollments and students,
  with enrollments edited inline on the course page. Day-to-day attendance happens in the app.

## Deliberately out of scope

- No student accounts. Students never log in; the app is a teacher's tool.
- No email or notifications, no Excel/CSV export, no charts.
- No REST API, no Celery, no custom user model.
- No multi-term or timetable handling: a session is just a date and a topic.
- One deployment shape: gunicorn behind WhiteNoise in Docker. No Kubernetes manifests, no
  Terraform.

## Licence

MIT; see [LICENSE](LICENSE).

## Contact

Fares Mongy · [fmongy9@gmail.com](mailto:fmongy9@gmail.com) · [LinkedIn](https://www.linkedin.com/in/fares-mongy-1ba705391)
