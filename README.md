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

## Run it

```bash
python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo && python manage.py runserver
```

Then open http://127.0.0.1:8000/ and log in with **teacher / demo1234**.

`seed_demo` is safe to run more than once: it fills in what is missing and leaves existing
records alone. For the Django admin (http://127.0.0.1:8000/admin/), create your own account
with `python manage.py createsuperuser`.

## Tests

```bash
python manage.py test
```

The tests cover the permission rule (another teacher gets a 403 on someone else's course),
saving attendance through the formset, the attendance-rate calculation, and the two date
checks on the session form.

## What is inside

```
config/                  project settings and root URLs
tracker/
  models.py              Course, Student, Enrollment, ClassSession, AttendanceRecord
  views.py               course list/detail, session create, attendance formset
  forms.py               ClassSessionForm with date validation
  mixins.py              CourseAccessMixin (teacher-only access)
  admin.py               course admin with inline enrollments
  tests.py               10 tests
  management/commands/seed_demo.py
  templates/             base layout, login, course pages
  static/tracker/        one stylesheet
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
  403 for any other signed-in teacher. Attendance is edited with a model formset, so the whole
  roster is saved in one POST.
- **Adding a session.** A new session is created with every enrolled student marked present,
  because that is how attendance is usually taken: the teacher changes the exceptions. The form
  rejects a date in the future and a second session on a date that already has one.
- **Attendance rate.** Present and late both count as attended; excused sessions are left out of
  the total, so an approved absence does not lower the percentage.
- **Admin.** The admin is used for the slow-changing data: courses, enrollments and students,
  with enrollments edited inline on the course page. Day-to-day attendance happens in the app.

## Deliberately out of scope

- No student accounts. Students never log in; the app is a teacher's tool.
- No email or notifications, no Excel/CSV export, no charts.
- No REST API, no Celery, no Docker, no custom user model.
- No multi-term or timetable handling: a session is just a date and a topic.
- SQLite only, and settings read `DJANGO_SECRET_KEY` / `DJANGO_DEBUG` / `DJANGO_ALLOWED_HOSTS`
  from the environment with local-development fallbacks.

## Licence

MIT; see [LICENSE](LICENSE).

## Contact

Fares Mongy · [fmongy9@gmail.com](mailto:fmongy9@gmail.com) · [LinkedIn](https://www.linkedin.com/in/fares-mongy-1ba705391)
