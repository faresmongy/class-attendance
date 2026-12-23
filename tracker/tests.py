"""Tests for the attendance app.

Run them with `python manage.py test`.
"""

from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import AttendanceRecord, ClassSession, Course, Enrollment, Student


class BaseSetup(TestCase):
    """Two teachers, one course each, three students in the first course."""

    def setUp(self):
        self.teacher = User.objects.create_user("teacher", password="pw-for-tests")
        self.other_teacher = User.objects.create_user("other", password="pw-for-tests")
        self.course = Course.objects.create(code="CS101", name="Intro to CS", teacher=self.teacher)
        self.other_course = Course.objects.create(
            code="CS202", name="Data Structures", teacher=self.other_teacher
        )

        self.ali = Student.objects.create(full_name="Ali Hassan", email="ali@example.com")
        self.mona = Student.objects.create(full_name="Mona Adel", email="mona@example.com")
        self.hoda = Student.objects.create(full_name="Hoda Samir", email="hoda@example.com")
        self.ali_enrollment = Enrollment.objects.create(course=self.course, student=self.ali)
        self.mona_enrollment = Enrollment.objects.create(course=self.course, student=self.mona)
        self.hoda_enrollment = Enrollment.objects.create(course=self.course, student=self.hoda)

        self.session = ClassSession.objects.create(
            course=self.course,
            date=timezone.localdate() - timedelta(days=1),
            topic="Variables",
        )
        for enrollment in self.course.enrollments.all():
            AttendanceRecord.objects.create(session=self.session, enrollment=enrollment)

        # A second teacher's course, with its own session and record.
        self.other_student = Student.objects.create(full_name="Sara Nabil", email="sara@example.com")
        self.other_enrollment = Enrollment.objects.create(
            course=self.other_course, student=self.other_student
        )
        self.other_session = ClassSession.objects.create(
            course=self.other_course,
            date=timezone.localdate() - timedelta(days=1),
            topic="Stacks",
        )
        self.other_record = AttendanceRecord.objects.create(
            session=self.other_session, enrollment=self.other_enrollment
        )

    def attendance_payload(self, session, statuses=None, total_forms=None):
        """Build the POST body the attendance page sends.

        `statuses` maps an AttendanceRecord pk to the status to submit for it.
        """
        statuses = statuses or {}
        records = list(session.records.all())
        count = len(records) if total_forms is None else total_forms
        data = {
            "records-TOTAL_FORMS": str(count),
            "records-INITIAL_FORMS": str(len(records)),
            "records-MIN_NUM_FORMS": "0",
            "records-MAX_NUM_FORMS": "1000",
        }
        for index, record in enumerate(records):
            data[f"records-{index}-id"] = str(record.pk)
            data[f"records-{index}-status"] = statuses.get(record.pk, "present")
        return data

    def status_of(self, record):
        record.refresh_from_db()
        return record.status


class AttendanceMarkingTests(BaseSetup):
    def test_teacher_can_mark_present_absent_and_late(self):
        self.client.force_login(self.teacher)
        payload = self.attendance_payload(
            self.session,
            {
                self.ali_enrollment.attendance_records.get().pk: "absent",
                self.mona_enrollment.attendance_records.get().pk: "late",
                self.hoda_enrollment.attendance_records.get().pk: "present",
            },
        )

        response = self.client.post(
            reverse("tracker:session_detail", args=[self.course.pk, self.session.pk]), payload
        )

        self.assertRedirects(
            response, reverse("tracker:session_detail", args=[self.course.pk, self.session.pk])
        )
        self.assertEqual(self.ali_enrollment.attendance_records.get().status, "absent")
        self.assertEqual(self.mona_enrollment.attendance_records.get().status, "late")
        self.assertEqual(self.hoda_enrollment.attendance_records.get().status, "present")

    def test_late_counts_as_attended(self):
        # Everyone is present in setUp; make Ali late and add one absent session.
        self.ali_enrollment.attendance_records.filter(session=self.session).update(status="late")
        earlier = ClassSession.objects.create(
            course=self.course, date=timezone.localdate() - timedelta(days=2), topic="Loops"
        )
        AttendanceRecord.objects.create(session=earlier, enrollment=self.ali_enrollment, status="absent")

        self.client.force_login(self.teacher)
        response = self.client.get(reverse("tracker:course_detail", args=[self.course.pk]))

        row = next(row for row in response.context["rows"] if row["student"] == self.ali)
        self.assertEqual(row["counted"], 2)
        self.assertEqual(row["attended"], 1)
        self.assertEqual(row["rate"], 50)

    def test_attendance_rate_skips_excused_sessions(self):
        earlier = ClassSession.objects.create(
            course=self.course, date=timezone.localdate() - timedelta(days=2), topic="Loops"
        )
        AttendanceRecord.objects.create(session=earlier, enrollment=self.ali_enrollment, status="present")
        excused = ClassSession.objects.create(
            course=self.course, date=timezone.localdate() - timedelta(days=3), topic="Functions"
        )
        AttendanceRecord.objects.create(session=excused, enrollment=self.ali_enrollment, status="excused")

        self.client.force_login(self.teacher)
        response = self.client.get(reverse("tracker:course_detail", args=[self.course.pk]))

        row = next(row for row in response.context["rows"] if row["student"] == self.ali)
        self.assertEqual(row["counted"], 2)
        self.assertEqual(row["rate"], 100)

    def test_a_student_cannot_be_recorded_twice_in_the_same_session(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                AttendanceRecord.objects.create(
                    session=self.session, enrollment=self.ali_enrollment, status="absent"
                )
        self.assertEqual(
            AttendanceRecord.objects.filter(session=self.session, enrollment=self.ali_enrollment).count(), 1
        )

    def test_a_record_for_a_student_in_another_course_is_rejected(self):
        record = AttendanceRecord(session=self.session, enrollment=self.other_enrollment)
        with self.assertRaises(ValidationError):
            record.full_clean()

    def test_unknown_status_is_rejected(self):
        self.client.force_login(self.teacher)
        record = self.ali_enrollment.attendance_records.get()
        payload = self.attendance_payload(self.session, {record.pk: "teleported"})

        response = self.client.post(
            reverse("tracker:session_detail", args=[self.course.pk, self.session.pk]), payload
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Select a valid choice")
        self.assertEqual(self.status_of(record), "present")


class AccessTests(BaseSetup):
    def test_anonymous_user_is_sent_to_login(self):
        response = self.client.get(reverse("tracker:course_list"))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('tracker:course_list')}")

    def test_course_list_only_shows_own_courses(self):
        self.client.force_login(self.teacher)
        response = self.client.get(reverse("tracker:course_list"))
        self.assertContains(response, "CS101")
        self.assertNotContains(response, "CS202")

    def test_other_teacher_cannot_open_the_course(self):
        self.client.force_login(self.other_teacher)
        response = self.client.get(reverse("tracker:course_detail", args=[self.course.pk]))
        self.assertEqual(response.status_code, 403)

    def test_other_teacher_cannot_open_a_session(self):
        self.client.force_login(self.other_teacher)
        response = self.client.get(
            reverse("tracker:session_detail", args=[self.course.pk, self.session.pk])
        )
        self.assertEqual(response.status_code, 403)

    def test_other_teacher_cannot_add_a_session(self):
        self.client.force_login(self.other_teacher)
        response = self.client.get(reverse("tracker:session_create", args=[self.course.pk]))
        self.assertEqual(response.status_code, 403)

        response = self.client.post(
            reverse("tracker:session_create", args=[self.course.pk]),
            {"date": timezone.localdate(), "topic": "Sneaky"},
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(self.course.sessions.filter(topic="Sneaky").exists())

    def test_other_teacher_cannot_save_attendance(self):
        self.client.force_login(self.other_teacher)
        payload = self.attendance_payload(self.session, {self.ali_enrollment.attendance_records.get().pk: "absent"})

        response = self.client.post(
            reverse("tracker:session_detail", args=[self.course.pk, self.session.pk]), payload
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.ali_enrollment.attendance_records.get().status, "present")

    def test_missing_course_is_a_404(self):
        self.client.force_login(self.teacher)
        response = self.client.get(reverse("tracker:course_detail", args=[self.course.pk + 999]))
        self.assertEqual(response.status_code, 404)


class IdTamperingTests(BaseSetup):
    """A teacher changing an id in the request must not reach another teacher's data."""

    def test_cannot_submit_attendance_for_another_teachers_record(self):
        self.client.force_login(self.teacher)
        own_record = self.ali_enrollment.attendance_records.get()
        payload = self.attendance_payload(self.session, {own_record.pk: "absent"})
        # Swap the first record id for one that belongs to the other teacher's session.
        payload["records-0-id"] = str(self.other_record.pk)
        payload["records-0-status"] = "absent"

        response = self.client.post(
            reverse("tracker:session_detail", args=[self.course.pk, self.session.pk]), payload
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "is not part of this session")
        self.assertEqual(self.status_of(self.other_record), "present")
        self.assertEqual(
            AttendanceRecord.objects.filter(session=self.session).count(),
            self.course.enrollments.count(),
        )

    def test_a_record_id_that_does_not_exist_is_refused(self):
        self.client.force_login(self.teacher)
        payload = self.attendance_payload(self.session, {self.ali_enrollment.attendance_records.get().pk: "absent"})
        payload["records-0-id"] = "999999"

        response = self.client.post(
            reverse("tracker:session_detail", args=[self.course.pk, self.session.pk]), payload
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "is not part of this session")

    def test_the_same_record_submitted_twice_is_refused(self):
        self.client.force_login(self.teacher)
        records = list(self.session.records.all())
        payload = self.attendance_payload(self.session, {records[0].pk: "absent"})
        payload["records-1-id"] = str(records[0].pk)

        response = self.client.post(
            reverse("tracker:session_detail", args=[self.course.pk, self.session.pk]), payload
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "submitted twice")
        self.assertEqual(self.status_of(records[0]), "present")

    def test_extra_forms_cannot_create_records(self):
        self.client.force_login(self.teacher)
        records = list(self.session.records.all())
        payload = self.attendance_payload(self.session, total_forms=len(records) + 1)
        payload[f"records-{len(records)}-status"] = "absent"

        response = self.client.post(
            reverse("tracker:session_detail", args=[self.course.pk, self.session.pk]), payload
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "is not part of this session")
        self.assertEqual(AttendanceRecord.objects.filter(session=self.session).count(), len(records))

    def test_cannot_open_another_courses_session_through_own_course(self):
        self.client.force_login(self.teacher)
        response = self.client.get(
            reverse("tracker:session_detail", args=[self.course.pk, self.other_session.pk])
        )
        self.assertEqual(response.status_code, 404)

    def test_cannot_post_attendance_to_another_courses_session(self):
        self.client.force_login(self.teacher)
        payload = self.attendance_payload(self.other_session, {self.other_record.pk: "absent"})

        response = self.client.post(
            reverse("tracker:session_detail", args=[self.course.pk, self.other_session.pk]), payload
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.status_of(self.other_record), "present")


class AttendanceRateTests(BaseSetup):
    """The per-student percentage on the course page."""

    def rate_for(self, student):
        self.client.force_login(self.teacher)
        response = self.client.get(reverse("tracker:course_detail", args=[self.course.pk]))
        return next(row for row in response.context["rows"] if row["student"] == student)

    def test_rate_is_none_when_nothing_has_been_counted(self):
        # A course with no sessions at all has no percentage to show.
        fresh = Course.objects.create(code="CS303", name="Networks", teacher=self.teacher)
        newcomer = Student.objects.create(full_name="Nada Fouad", email="nada@example.com")
        Enrollment.objects.create(course=fresh, student=newcomer)

        self.client.force_login(self.teacher)
        response = self.client.get(reverse("tracker:course_detail", args=[fresh.pk]))

        row = next(row for row in response.context["rows"] if row["student"] == newcomer)
        self.assertEqual(row["counted"], 0)
        self.assertIsNone(row["rate"])

    def test_rate_rounds_to_a_whole_percent(self):
        # setUp marks Ali present for one session; two more give two out of three.
        for days, status in ((2, "present"), (3, "absent")):
            session = ClassSession.objects.create(
                course=self.course,
                date=timezone.localdate() - timedelta(days=days),
                topic=f"Topic {days}",
            )
            AttendanceRecord.objects.create(session=session, enrollment=self.ali_enrollment, status=status)

        row = self.rate_for(self.ali)
        self.assertEqual(row["counted"], 3)
        self.assertEqual(row["attended"], 2)
        self.assertEqual(row["rate"], 67)

    def test_one_students_absences_do_not_change_another_students_rate(self):
        session = ClassSession.objects.create(
            course=self.course, date=timezone.localdate() - timedelta(days=2), topic="Pointers"
        )
        AttendanceRecord.objects.create(session=session, enrollment=self.ali_enrollment, status="absent")
        AttendanceRecord.objects.create(session=session, enrollment=self.mona_enrollment, status="present")

        self.assertEqual(self.rate_for(self.ali)["rate"], 50)
        self.assertEqual(self.rate_for(self.mona)["rate"], 100)


class TransactionTests(BaseSetup):
    """A write that fails part way through must leave nothing behind."""

    def test_a_failure_while_building_the_roster_rolls_back_the_session(self):
        self.client.force_login(self.teacher)
        today = timezone.localdate()

        with mock.patch("tracker.views.mark_everyone_present", side_effect=RuntimeError("insert failed")):
            with self.assertRaises(RuntimeError):
                self.client.post(
                    reverse("tracker:session_create", args=[self.course.pk]),
                    {"date": today, "topic": "Half written"},
                )

        self.assertFalse(self.course.sessions.filter(topic="Half written").exists())

    def test_a_failure_on_a_later_row_rolls_back_the_whole_submission(self):
        self.client.force_login(self.teacher)
        records = list(self.session.records.order_by("pk"))
        payload = self.attendance_payload(self.session, {record.pk: "absent" for record in records})
        real_save = AttendanceRecord.save
        saved = []

        def save_until_the_second_row(record, *args, **kwargs):
            saved.append(record.pk)
            if len(saved) == 2:
                raise RuntimeError("the database went away")
            return real_save(record, *args, **kwargs)

        with mock.patch.object(AttendanceRecord, "save", save_until_the_second_row):
            with self.assertRaises(RuntimeError):
                self.client.post(
                    reverse("tracker:session_detail", args=[self.course.pk, self.session.pk]), payload
                )

        # The first row really was written before the failure, and the rollback
        # took it back out again.
        self.assertGreaterEqual(len(saved), 2)
        self.assertEqual(self.session.records.filter(status="absent").count(), 0)
        self.assertEqual(self.session.records.filter(status="present").count(), len(records))


class SessionFormTests(BaseSetup):
    def test_future_session_is_rejected(self):
        self.client.force_login(self.teacher)
        response = self.client.post(
            reverse("tracker:session_create", args=[self.course.pk]),
            {"date": timezone.localdate() + timedelta(days=1), "topic": "Next week"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFormError(response.context["form"], "date", "This class has not happened yet.")

    def test_today_is_accepted(self):
        self.client.force_login(self.teacher)
        response = self.client.post(
            reverse("tracker:session_create", args=[self.course.pk]),
            {"date": timezone.localdate(), "topic": "Today's class"},
        )
        self.assertRedirects(
            response,
            reverse(
                "tracker:session_detail",
                args=[self.course.pk, self.course.sessions.get(topic="Today's class").pk],
            ),
        )

    def test_another_course_can_hold_a_session_on_the_same_date(self):
        shared_day = timezone.localdate() - timedelta(days=6)
        ClassSession.objects.create(course=self.course, date=shared_day, topic="My class that day")

        self.client.force_login(self.other_teacher)
        response = self.client.post(
            reverse("tracker:session_create", args=[self.other_course.pk]),
            {"date": shared_day, "topic": "Same day, other course"},
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            self.other_course.sessions.filter(date=shared_day, topic="Same day, other course").exists()
        )

    def test_duplicate_date_is_rejected(self):
        self.client.force_login(self.teacher)
        response = self.client.post(
            reverse("tracker:session_create", args=[self.course.pk]),
            {"date": self.session.date, "topic": "Again"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFormError(response.context["form"], "date", "A session already exists for this date.")

    def test_blank_topic_is_rejected(self):
        self.client.force_login(self.teacher)
        response = self.client.post(
            reverse("tracker:session_create", args=[self.course.pk]),
            {"date": timezone.localdate(), "topic": "   "},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.course.sessions.filter(date=timezone.localdate()).exists())

    def test_new_session_creates_a_record_for_every_student(self):
        self.client.force_login(self.teacher)
        self.client.post(
            reverse("tracker:session_create", args=[self.course.pk]),
            {"date": timezone.localdate(), "topic": "Today"},
        )
        new_session = self.course.sessions.get(topic="Today")
        self.assertEqual(new_session.records.count(), self.course.enrollments.count())
