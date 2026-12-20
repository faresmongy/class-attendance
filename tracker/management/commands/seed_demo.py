import random
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from tracker.models import AttendanceRecord, ClassSession, Course, Enrollment, Student

STUDENTS = [
    ("Nour El-Sayed", "nour.elsayed@example.com"),
    ("Omar Khaled", "omar.khaled@example.com"),
    ("Salma Fathy", "salma.fathy@example.com"),
    ("Youssef Amin", "youssef.amin@example.com"),
    ("Mariam Adel", "mariam.adel@example.com"),
    ("Hassan Tarek", "hassan.tarek@example.com"),
    ("Dina Mahmoud", "dina.mahmoud@example.com"),
    ("Kareem Sobhy", "kareem.sobhy@example.com"),
    ("Aya Mostafa", "aya.mostafa@example.com"),
    ("Tamer Wagih", "tamer.wagih@example.com"),
]

COURSES = [
    {
        "code": "CS201",
        "name": "Database Systems",
        "description": "Relational modelling, SQL and transactions. Two sessions a week, lab-based.",
        "weekdays": (6, 1),  # Sunday and Tuesday
        "topics": [
            "Relational model",
            "SQL basics",
            "Joins and subqueries",
            "Normalisation",
            "Indexes",
            "Transactions",
            "Views and permissions",
            "Revision",
        ],
        "students": [0, 1, 2, 3, 4, 5, 6, 7],
    },
    {
        "code": "CS204",
        "name": "Web Development with Django",
        "description": "Building small web applications with Django: views, models, forms and auth.",
        "weekdays": (0, 2),  # Monday and Wednesday
        "topics": [
            "HTTP and URLs",
            "Views and templates",
            "Models and migrations",
            "Forms and validation",
            "Authentication and permissions",
            "Testing",
            "Static files and layout",
            "Project work",
        ],
        "students": [2, 3, 5, 6, 8, 9],
    },
]

# How often each student turns up, so the demo data is not all the same number.
RELIABILITY = [0.95, 0.88, 0.86, 0.78, 0.83, 0.9, 0.66, 0.58, 0.8, 0.7]


def random_status(reliability):
    roll = random.random()
    if roll < reliability:
        return "present"
    if roll < reliability + 0.05:
        return "late"
    if roll < reliability + 0.09:
        return "excused"
    return "absent"


def session_dates(weekdays, weeks):
    today = timezone.localdate()
    dates = []
    for weekday in weekdays:
        latest = today - timedelta(days=(today.weekday() - weekday) % 7)
        dates.extend(latest - timedelta(weeks=week) for week in range(weeks))
    return sorted(dates)


class Command(BaseCommand):
    help = "Create a demo teacher, two courses and eight weeks of attendance."

    @transaction.atomic
    def handle(self, *args, **options):
        random.seed(11)

        teacher, created = User.objects.get_or_create(
            username="teacher",
            defaults={"first_name": "Fares", "last_name": "Mongy", "email": "teacher@example.com"},
        )
        if created:
            teacher.set_password("demo1234")
            teacher.save()

        students = []
        for full_name, email in STUDENTS:
            student, _ = Student.objects.get_or_create(email=email, defaults={"full_name": full_name})
            students.append(student)

        for spec in COURSES:
            course, _ = Course.objects.get_or_create(
                code=spec["code"],
                defaults={"name": spec["name"], "teacher": teacher, "description": spec["description"]},
            )
            for index in spec["students"]:
                Enrollment.objects.get_or_create(course=course, student=students[index])

            dates = session_dates(spec["weekdays"], weeks=8)
            for position, date in enumerate(dates):
                session, _ = ClassSession.objects.get_or_create(
                    course=course,
                    date=date,
                    defaults={"topic": spec["topics"][position % len(spec["topics"])]},
                )
                for enrollment in course.enrollments.select_related("student"):
                    AttendanceRecord.objects.get_or_create(
                        session=session,
                        enrollment=enrollment,
                        defaults={"status": random_status(RELIABILITY[students.index(enrollment.student)])},
                    )

        self.stdout.write(self.style.SUCCESS("Demo data ready."))
        self.stdout.write("  teacher account: teacher / demo1234")
        self.stdout.write("  admin account:   create one with `python manage.py createsuperuser`")
