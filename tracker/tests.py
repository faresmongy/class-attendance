from datetime import timedelta

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import AttendanceRecord, ClassSession, Course, Enrollment, Student


class BaseSetup(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user("teacher", password="pw-for-tests")
        self.other_teacher = User.objects.create_user("other", password="pw-for-tests")
        self.course = Course.objects.create(code="CS101", name="Intro to CS", teacher=self.teacher)
        self.other_course = Course.objects.create(code="CS202", name="Data Structures", teacher=self.other_teacher)

        self.ali = Student.objects.create(full_name="Ali Hassan", email="ali@example.com")
        self.mona = Student.objects.create(full_name="Mona Adel", email="mona@example.com")
        self.ali_enrollment = Enrollment.objects.create(course=self.course, student=self.ali)
        Enrollment.objects.create(course=self.course, student=self.mona)

        self.session = ClassSession.objects.create(
            course=self.course,
            date=timezone.localdate() - timedelta(days=1),
            topic="Variables",
        )
        for enrollment in self.course.enrollments.all():
            AttendanceRecord.objects.create(session=self.session, enrollment=enrollment)


class AccessTests(BaseSetup):
    def test_anonymous_user_is_sent_to_login(self):
        response = self.client.get(reverse("tracker:course_list"))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('tracker:course_list')}")

    def test_other_teacher_cannot_open_the_course(self):
        self.client.force_login(self.other_teacher)
        response = self.client.get(reverse("tracker:course_detail", args=[self.course.pk]))
        self.assertEqual(response.status_code, 403)

    def test_other_teacher_cannot_save_attendance(self):
        self.client.force_login(self.other_teacher)
        response = self.client.post(reverse("tracker:session_detail", args=[self.course.pk, self.session.pk]))
        self.assertEqual(response.status_code, 403)

    def test_course_list_only_shows_own_courses(self):
        self.client.force_login(self.teacher)
        response = self.client.get(reverse("tracker:course_list"))
        self.assertContains(response, "CS101")
        self.assertNotContains(response, "CS202")


class AttendanceTests(BaseSetup):
    def test_teacher_can_mark_attendance(self):
        self.client.force_login(self.teacher)
        records = list(self.session.records.order_by("pk"))
        data = {
            "records-TOTAL_FORMS": str(len(records)),
            "records-INITIAL_FORMS": str(len(records)),
            "records-MIN_NUM_FORMS": "0",
            "records-MAX_NUM_FORMS": "1000",
        }
        for index, record in enumerate(records):
            data[f"records-{index}-id"] = str(record.pk)
            data[f"records-{index}-status"] = "absent" if record.enrollment == self.ali_enrollment else "present"

        response = self.client.post(
            reverse("tracker:session_detail", args=[self.course.pk, self.session.pk]), data
        )

        self.assertRedirects(response, reverse("tracker:session_detail", args=[self.course.pk, self.session.pk]))
        self.assertEqual(self.ali_enrollment.attendance_records.get().status, AttendanceRecord.Status.ABSENT)

    def test_attendance_rate_skips_excused_sessions(self):
        # setUp already marked everyone present for yesterday's session.
        loops = ClassSession.objects.create(
            course=self.course, date=timezone.localdate() - timedelta(days=2), topic="Loops"
        )
        AttendanceRecord.objects.create(session=loops, enrollment=self.ali_enrollment, status="present")
        extra = ClassSession.objects.create(
            course=self.course, date=timezone.localdate() - timedelta(days=3), topic="Functions"
        )
        AttendanceRecord.objects.create(session=extra, enrollment=self.ali_enrollment, status="excused")

        self.client.force_login(self.teacher)
        response = self.client.get(reverse("tracker:course_detail", args=[self.course.pk]))
        ali_row = next(row for row in response.context["rows"] if row["student"] == self.ali)
        self.assertEqual(ali_row["counted"], 2)
        self.assertEqual(ali_row["rate"], 100)

    def test_record_for_another_course_is_rejected(self):
        foreign = Enrollment.objects.create(course=self.other_course, student=self.mona)
        record = AttendanceRecord(session=self.session, enrollment=foreign)
        with self.assertRaises(ValidationError):
            record.full_clean()


class SessionFormTests(BaseSetup):
    def test_future_session_is_rejected(self):
        self.client.force_login(self.teacher)
        response = self.client.post(
            reverse("tracker:session_create", args=[self.course.pk]),
            {"date": timezone.localdate() + timedelta(days=1), "topic": "Next week"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFormError(response.context["form"], "date", "This class has not happened yet.")

    def test_duplicate_date_is_rejected(self):
        self.client.force_login(self.teacher)
        response = self.client.post(
            reverse("tracker:session_create", args=[self.course.pk]),
            {"date": self.session.date, "topic": "Again"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFormError(response.context["form"], "date", "A session already exists for this date.")

    def test_new_session_creates_a_record_for_every_student(self):
        self.client.force_login(self.teacher)
        self.client.post(
            reverse("tracker:session_create", args=[self.course.pk]),
            {"date": timezone.localdate(), "topic": "Today"},
        )
        new_session = self.course.sessions.get(topic="Today")
        self.assertEqual(new_session.records.count(), self.course.enrollments.count())
